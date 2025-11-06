from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import sqlite3
import pathlib
import json
from db_config import db, get_connection

BASE_DIR = pathlib.Path(__file__).parent
DB_PATH = BASE_DIR / "lostfound.db"

app = FastAPI()
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

# --- Database helpers ---

def get_conn():
    # Use file DB so data persists; change to ':memory:' for pure in-memory
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

conn = get_conn()

def init_db():
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS lost_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_name TEXT NOT NULL,
            description TEXT,
            date_lost TEXT,
            contact_info TEXT,
            is_found INTEGER DEFAULT 0
        );
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS found_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_name TEXT NOT NULL,
            description TEXT,
            date_found TEXT,
            contact_info TEXT,
            is_returned INTEGER DEFAULT 0
        );
        """
    )
    # In case table exists without is_returned (older schema), try to add it
    try:
        cur.execute("ALTER TABLE found_items ADD COLUMN is_returned INTEGER DEFAULT 0")
    except Exception:
        pass
    conn.commit()

init_db()

# --- Utility to convert rows to dicts ---

def rows_to_list(rows):
    return [dict(r) for r in rows]

# --- Routes ---

@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = BASE_DIR / "templates" / "index.html"
    return HTMLResponse(content=html_path.read_text(encoding="utf-8"))

@app.get("/api/items/lost")
async def get_lost_items(conn=Depends(get_connection)):
    result = await db.read(conn, "SELECT id, item_name, description, date_lost, contact_info, is_found FROM lost_items ORDER BY id DESC")
    return JSONResponse(content=result)

@app.get("/api/items/found")
async def get_found_items(conn=Depends(get_connection)):
    result = await db.read(conn, "SELECT id, item_name, description, date_found, contact_info, is_returned FROM found_items ORDER BY id DESC")
    return JSONResponse(content=result)

@app.post("/api/lost")
async def add_lost_item(request: Request, conn=Depends(get_connection)):
    data = await request.json()
    required = ["item_name", "description", "date_lost", "contact_info"]
    for k in required:
        if k not in data:
            raise HTTPException(status_code=400, detail=f"Missing {k}")
    sql = """
        INSERT INTO lost_items (item_name, description, date_lost, contact_info)
        VALUES (:item_name, :description, :date_lost, :contact_info)
    """
    values = {
        "item_name": data["item_name"].strip(),
        "description": data["description"].strip(),
        "date_lost": data["date_lost"].strip(),
        "contact_info": data["contact_info"].strip(),
    }
    await db.insert(conn, sql, values)
    return JSONResponse(content={"ok": True})

@app.post("/api/found")
async def add_found_item(request: Request, conn=Depends(get_connection)):
    data = await request.json()
    required = ["item_name", "description", "date_found", "contact_info"]
    for k in required:
        if k not in data:
            raise HTTPException(status_code=400, detail=f"Missing {k}")

    item_name = data["item_name"].strip()
    description = data["description"].strip()

    # Try to find a matching not-yet-found lost item
    match = None
    sql_match_exact = """
        SELECT * FROM lost_items
        WHERE is_found = 0 AND LOWER(item_name) = LOWER(:item_name)
        LIMIT 1
    """
    rows = await db.read(conn, sql_match_exact, {"item_name": item_name})
    match = rows[0] if rows else None

    if not match:
        sql_match_like = """
            SELECT * FROM lost_items
            WHERE is_found = 0
              AND (LOWER(description) LIKE LOWER(:like_param)
                   OR LOWER(:item_name) LIKE LOWER(description))
            LIMIT 1
        """
        like_param = f"%{item_name}%"
        rows = await db.read(conn, sql_match_like, {"like_param": like_param, "item_name": item_name})
        match = rows[0] if rows else None

    # Insert into found_items table always
    insert_found_sql = """
        INSERT INTO found_items (item_name, description, date_found, contact_info)
        VALUES (:item_name, :description, :date_found, :contact_info)
    """
    await db.insert(conn, insert_found_sql, {
        "item_name": item_name,
        "description": description,
        "date_found": data["date_found"].strip(),
        "contact_info": data["contact_info"].strip(),
    })

    # Get the last inserted id for SQLite via a separate query
    last_id_row = await db.read(conn, "SELECT last_insert_rowid() AS id", None)
    found_id = last_id_row[0]["id"] if last_id_row else None

    if match:
        # Mark the lost item as found
        update_sql = "UPDATE lost_items SET is_found = 1 WHERE id = :id"
        await db.update(conn, update_sql, {"id": match["id"]})
        return JSONResponse(content={"ok": True, "found_id": found_id, "matched_lost_id": match["id"]})

    return JSONResponse(content={"ok": True, "found_id": found_id, "matched_lost_id": None})

# Optional endpoint to mark a lost item as found manually
@app.post("/api/lost/{lost_id}/mark_found")
async def mark_lost_found(lost_id: int, request: Request, conn=Depends(get_connection)):
    rows = await db.read(conn, "SELECT id FROM lost_items WHERE id = :id", {"id": lost_id})
    if not rows:
        raise HTTPException(status_code=404, detail="Lost item not found")
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    is_found = body.get("is_found", True)
    if is_found:
        # If marking as found, delete the row as requested
        await db.delete(conn, "DELETE FROM lost_items WHERE id = :id", {"id": lost_id})
        return JSONResponse(content={"ok": True, "deleted": True, "id": lost_id})
    else:
        # If unmarking, just set flag back to 0
        await db.update(conn, "UPDATE lost_items SET is_found = 0 WHERE id = :id", {"id": lost_id})
        return JSONResponse(content={"ok": True, "id": lost_id, "is_found": False})

# Mark a found item as returned or not
@app.post("/api/found/{found_id}/mark_returned")
async def mark_found_returned(found_id: int, request: Request, conn=Depends(get_connection)):
    rows = await db.read(conn, "SELECT id FROM found_items WHERE id = :id", {"id": found_id})
    if not rows:
        raise HTTPException(status_code=404, detail="Found item not found")
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    is_returned = body.get("is_returned", True)
    if is_returned:
        # If marking as returned, delete the row as requested
        await db.delete(conn, "DELETE FROM found_items WHERE id = :id", {"id": found_id})
        return JSONResponse(content={"ok": True, "deleted": True, "id": found_id})
    else:
        # If unmarking, set flag back to 0
        await db.update(conn, "UPDATE found_items SET is_returned = 0 WHERE id = :id", {"id": found_id})
        return JSONResponse(content={"ok": True, "id": found_id, "is_returned": False})

# Simple health endpoint
@app.get("/api/health")
async def health():
    return {"status": "ok"}