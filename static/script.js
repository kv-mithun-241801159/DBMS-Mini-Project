async function postJSON(url, data) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

function showNotification(msg, ok=true) {
  alert(msg);
}

// Lost form
const lostForm = document.getElementById('lost-form');
lostForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const fd = new FormData(lostForm);
  const payload = {
    item_name: fd.get('item_name'),
    description: fd.get('description'),
    date_lost: fd.get('date_lost'),
    contact_info: fd.get('contact_info')
  };
  try {
    const json = await postJSON('/api/lost', payload);
    showNotification('Lost item reported');
    lostForm.reset();
    loadLost();
  } catch (err) {
    showNotification('Error reporting lost item');
    console.error(err);
  }
});

// Found form
const foundForm = document.getElementById('found-form');
foundForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const fd = new FormData(foundForm);
  const payload = {
    item_name: fd.get('item_name'),
    description: fd.get('description'),
    date_found: fd.get('date_found'),
    contact_info: fd.get('contact_info')
  };
  try {
    const json = await postJSON('/api/found', payload);
    if (json.matched_lost_id) {
      showNotification('Found item recorded — matched lost item id: ' + json.matched_lost_id);
    } else {
      showNotification('Found item recorded (no matching lost item)');
    }
    foundForm.reset();
    loadFound();
    loadLost();
  } catch (err) {
    showNotification('Error reporting found item');
    console.error(err);
  }
});

// Load lists
const listsDiv = document.getElementById('lists');
const btnLost = document.getElementById('btn-show-lost');
const btnFound = document.getElementById('btn-show-found');

async function loadLost() {
  const res = await fetch('/api/items/lost');
  const items = await res.json();
  renderList(items, 'lost');
}

async function loadFound() {
  const res = await fetch('/api/items/found');
  const items = await res.json();
  renderList(items, 'found');
}

function renderList(items, type) {
  if (!items.length) {
    listsDiv.innerHTML = `<p>No ${type} items yet.</p>`;
    return;
  }
  let html = '<table class="table">';
  if (type === 'lost') {
    html += '<tr><th>ID</th><th>Item</th><th>Description</th><th>Date Lost</th><th>Contact</th><th>Found?</th><th>Action</th></tr>';
  } else {
    html += '<tr><th>ID</th><th>Item</th><th>Description</th><th>Date Found</th><th>Contact</th><th>Returned?</th><th>Action</th></tr>';
  }
  for (const it of items) {
    html += '<tr>';
    html += `<td>${it.id}</td>`;
    html += `<td>${escapeHtml(it.item_name)}</td>`;
    html += `<td>${escapeHtml(it.description)}</td>`;
    html += `<td>${type==='lost'?escapeHtml(it.date_lost||''):escapeHtml(it.date_found||'')}</td>`;
    html += `<td>${escapeHtml(it.contact_info||'')}</td>`;
    if (type === 'lost') {
      html += `<td>${it.is_found ? 'Yes' : 'No'}</td>`;
      html += `<td><button class="btn-toggle-lost" data-id="${it.id}" data-next="${it.is_found ? '0' : '1'}">${it.is_found ? 'Mark Not Found' : 'Mark Found'}</button></td>`;
    } else {
      html += `<td>${it.is_returned ? 'Yes' : 'No'}</td>`;
      html += `<td><button class="btn-toggle-found" data-id="${it.id}" data-next="${it.is_returned ? '0' : '1'}">${it.is_returned ? 'Mark Not Returned' : 'Mark Returned'}</button></td>`;
    }
    html += '</tr>';
  }
  html += '</table>';
  listsDiv.innerHTML = html;

  // Wire button events
  if (type === 'lost') {
    document.querySelectorAll('.btn-toggle-lost').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const next = btn.getAttribute('data-next') === '1';
        try {
          await postJSON(`/api/lost/${id}/mark_found`, { is_found: next });
          showNotification(`Lost item ${id} marked ${next ? 'Found' : 'Not Found'}`);
          loadLost();
        } catch (e) {
          showNotification('Error updating lost item', false);
          console.error(e);
        }
      });
    });
  } else {
    document.querySelectorAll('.btn-toggle-found').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const next = btn.getAttribute('data-next') === '1';
        try {
          await postJSON(`/api/found/${id}/mark_returned`, { is_returned: next });
          showNotification(`Found item ${id} marked ${next ? 'Returned' : 'Not Returned'}`);
          loadFound();
        } catch (e) {
          showNotification('Error updating found item', false);
          console.error(e);
        }
      });
    });
  }
}

function escapeHtml(unsafe) {
  if (!unsafe) return '';
  return unsafe.replace(/[&<"'>]/g, function(m) { return {
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":"&#039;"
  }[m]; });
}

// Buttons
btnLost.addEventListener('click', () => { setActive('lost'); loadLost(); });
btnFound.addEventListener('click', () => { setActive('found'); loadFound(); });

function setActive(which) {
  if (which === 'lost') {
    btnLost.classList.add('active');
    btnFound.classList.remove('active');
  } else {
    btnFound.classList.add('active');
    btnLost.classList.remove('active');
  }
}

// initial load defaults to Lost
setActive('lost');
loadLost();