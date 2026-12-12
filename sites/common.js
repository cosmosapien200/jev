window.S = {
  get() { try { return JSON.parse(localStorage.getItem('jev_state') || '{}'); } catch (e) { return {}; } },
  set(k, v) { const s = S.get(); s[k] = v; localStorage.setItem('jev_state', JSON.stringify(s)); },
  push(k, v) { const s = S.get(); (s[k] = s[k] || []).push(v); localStorage.setItem('jev_state', JSON.stringify(s)); },
};
function toast(msg) { const t = document.createElement('div'); t.setAttribute('role', 'status'); t.className = 'toast'; t.textContent = msg; document.body.appendChild(t); }
