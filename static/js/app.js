const chat = document.getElementById('chat');
const form = document.getElementById('chatForm');
const question = document.getElementById('question');
const trace = document.getElementById('trace');
const sourceUsed = document.getElementById('sourceUsed');
const themeToggle = document.getElementById('themeToggle');
const clearChatBtn = document.getElementById('clearChat');

// ===== THEME TOGGLE (LIGHT / DARK) =====
function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem('rag_theme', theme);
  themeToggle.textContent = theme === 'dark' ? '☀️ Light' : '🌙 Dark';
}

applyTheme(localStorage.getItem('rag_theme') || 'light');

themeToggle.addEventListener('click', () => {
  const current = document.documentElement.getAttribute('data-theme');
  applyTheme(current === 'dark' ? 'light' : 'dark');
});

// ===== CLEAR CHAT =====
clearChatBtn.addEventListener('click', () => {
  chat.innerHTML = `
    <div class="message assistant">
      <div class="avatar">AI</div>
      <div class="bubble">
        <div class="welcome-title">How can I help with IT support today?</div>
        <p>Ask about company IT policies (VPN, password resets, MFA) or try an external vendor question to see the web fallback in action.</p>
      </div>
    </div>
  `;
  trace.innerHTML = '<div class="empty">No request yet. Send a question to watch the agent\'s steps here.</div>';
  setSource('—');
});

// ===== HELPERS =====
function escapeHtml(s = '') {
  return String(s).replace(/[&<>'"]/g, c => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    "'": '&#39;',
    '"': '&quot;',
  }[c]));
}

function formatText(s = '') {
  return escapeHtml(s)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\n/g, '<br>');
}

function addMessage(role, text, source = '', citations = [], isError = false) {
  const wrap = document.createElement('div');
  wrap.className = `message ${role}`;

  const citeHtml = citations.length
    ? `<div class="citations"><strong>Sources</strong>${citations
        .map(c =>
          c.url
            ? `<a href="${escapeHtml(c.url)}" target="_blank" rel="noopener">${escapeHtml(c.title)}</a>`
            : `<span class="cite-item">${escapeHtml(c.title)}</span>`
        )
        .join('')}</div>`
    : '';

  const footerHtml =
    role === 'assistant' && !isError
      ? `<div class="bubble-footer">
           ${source ? `<div class="answer-source">Source: ${escapeHtml(source)}</div>` : '<span></span>'}
           <button class="copy-btn" type="button">Copy</button>
         </div>`
      : '';

  wrap.innerHTML = `
    <div class="avatar">AI</div>
    <div class="bubble${isError ? ' error-bubble' : ''}">
      <div>${formatText(text)}</div>
      ${footerHtml}
      ${citeHtml}
    </div>
  `;

  const copyBtn = wrap.querySelector('.copy-btn');
  if (copyBtn) {
    copyBtn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(text);
        copyBtn.textContent = 'Copied ✓';
        setTimeout(() => (copyBtn.textContent = 'Copy'), 1500);
      } catch {
        copyBtn.textContent = 'Failed';
      }
    });
  }

  chat.appendChild(wrap);
  chat.scrollTop = chat.scrollHeight;
  return wrap;
}

function addLoadingMessage() {
  const wrap = document.createElement('div');
  wrap.className = 'message assistant';
  wrap.innerHTML = `
    <div class="avatar">AI</div>
    <div class="bubble">
      <div class="typing-dots"><span></span><span></span><span></span></div>
    </div>
  `;
  chat.appendChild(wrap);
  chat.scrollTop = chat.scrollHeight;
  return wrap;
}

function renderTrace(items = []) {
  trace.innerHTML = items.length
    ? items
        .map(
          (x, i) =>
            `<div class="trace-item"><span class="trace-step-idx">${i + 1}</span><span>${escapeHtml(x)}</span></div>`
        )
        .join('')
    : '<div class="empty">No trace.</div>';
}

function setSource(label, isError = false) {
  sourceUsed.textContent = label || '—';
  sourceUsed.classList.toggle('is-error', isError);
}

// ===== CHAT REQUEST =====
async function askAgent(q) {
  addMessage('user', q);
  question.value = '';
  renderTrace(['Running LangGraph workflow...']);
  setSource('Running');

  const btn = form.querySelector('button[type="submit"]');
  btn.disabled = true;
  const loadingEl = addLoadingMessage();

  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Request failed');

    loadingEl.remove();
    addMessage('assistant', data.answer, data.source_used, data.citations || []);
    renderTrace(data.trace || []);
    setSource(data.source_used);
  } catch (e) {
    loadingEl.remove();
    addMessage('assistant', `Error: ${e.message}`, '', [], true);
    renderTrace(['Request failed']);
    setSource('Error', true);
  } finally {
    btn.disabled = false;
    question.focus();
  }
}

form.addEventListener('submit', e => {
  e.preventDefault();
  const q = question.value.trim();
  if (q) askAgent(q);
});

question.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    const q = question.value.trim();
    if (q && !form.querySelector('button[type="submit"]').disabled) {
      askAgent(q);
    }
  }
});

document.querySelectorAll('.example').forEach(b =>
  b.addEventListener('click', () => {
    if (!form.querySelector('button[type="submit"]').disabled) {
      const q = b.dataset.q || b.textContent.trim();
      askAgent(q);
    }
  })
);

// ===== UPLOAD MODAL =====
const modal = document.getElementById('uploadModal');
const uploadBtn = document.getElementById('uploadBtn');
const uploadStatus = document.getElementById('uploadStatus');

document.getElementById('openUpload').onclick = () => {
  uploadStatus.textContent = '';
  uploadStatus.className = 'upload-status';
  modal.classList.remove('hidden');
};

document.getElementById('closeUpload').onclick = () => modal.classList.add('hidden');

modal.addEventListener('click', e => {
  if (e.target === modal) modal.classList.add('hidden');
});

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !modal.classList.contains('hidden')) {
    modal.classList.add('hidden');
  }
});

uploadBtn.onclick = async () => {
  const file = document.getElementById('fileInput').files[0];
  const key = document.getElementById('adminKey').value;

  if (!file) {
    uploadStatus.textContent = 'Choose a file first.';
    uploadStatus.className = 'upload-status err';
    return;
  }

  uploadBtn.disabled = true;
  uploadStatus.textContent = 'Indexing document...';
  uploadStatus.className = 'upload-status';

  const fd = new FormData();
  fd.append('file', file);

  try {
    const r = await fetch('/api/ingest', {
      method: 'POST',
      headers: { 'X-Admin-Key': key },
      body: fd,
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'Upload failed');
    uploadStatus.textContent = `Indexed ${d.file}: ${d.chunks} chunks.`;
    uploadStatus.className = 'upload-status ok';
  } catch (e) {
    uploadStatus.textContent = `Error: ${e.message}`;
    uploadStatus.className = 'upload-status err';
  } finally {
    uploadBtn.disabled = false;
  }
};