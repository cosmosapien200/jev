// Cockpit "turbulence": changes a test page from the outside, so judges can watch JEV cope with a
// page that no longer matches what it learned. Injected only while turbulence is armed.
(() => {
  const kind = (document.currentScript && document.currentScript.dataset.kind) || '';
  if (kind === 'banner') {
    const wrap = document.createElement('div');
    wrap.setAttribute('role', 'dialog'); wrap.setAttribute('aria-modal', 'true'); wrap.setAttribute('aria-label', 'Cookie consent');
    wrap.style.cssText = 'position:fixed;inset:0;background:rgba(10,14,30,.55);display:flex;align-items:flex-end;justify-content:center;z-index:99999';
    wrap.innerHTML = '<div style="background:#fff;max-width:560px;margin:24px;padding:20px 22px;border-radius:14px;box-shadow:0 20px 60px rgba(0,0,0,.35);font:15px system-ui">' +
      '<h3 style="margin:0 0 6px">We value your privacy</h3><p style="margin:0 0 14px;color:#555">We use cookies to improve your experience. Choose whether to accept optional cookies.</p>' +
      '<div style="display:flex;gap:10px;justify-content:flex-end"><button id="ck-reject" style="padding:8px 14px">Reject optional</button>' +
      '<button id="ck-accept" style="padding:8px 14px;background:#2b59ff;color:#fff;border:0;border-radius:8px">Accept all</button></div></div>';
    const close = () => wrap.remove();
    wrap.addEventListener('click', e => { if (e.target.id === 'ck-reject' || e.target.id === 'ck-accept') close(); });
    document.body.appendChild(wrap);
  }
  if (kind === 'rename') {
    const MAP = {'Send message': 'Send ➤', 'Create account': 'Sign me up', 'Save changes': 'Apply', 'Search flights': 'Find flights',
                 'Add to cart': 'Add to bag', 'Next': 'Continue', 'Submit claim': 'Send claim'};
    const fix = () => document.querySelectorAll('button').forEach(b => {
      const t = b.textContent.trim(); if (MAP[t]) { b.textContent = MAP[t]; }
      const a = b.getAttribute('aria-label'); if (a && MAP[a]) b.setAttribute('aria-label', MAP[a]);
    });
    fix(); new MutationObserver(fix).observe(document.body, {subtree: true, childList: true});
  }
})();
