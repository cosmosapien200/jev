// JEV page snapshot: one evaluate() call, returns compact interactive-element list.
// Assigns stable data-jev-id attributes so ids survive across observations
// as long as the DOM node survives.
(opts) => {
  opts = opts || {};
  const MAX_NAME = 80;
  const W = window;
  if (!W.__jevSeq) W.__jevSeq = 0;
  if (!W.__jevDoc) W.__jevDoc = Math.random().toString(36).slice(2, 10);

  const INTERACTIVE_ROLES = new Set([
    'button', 'link', 'textbox', 'searchbox', 'checkbox', 'radio', 'switch', 'tab',
    'menuitem', 'menuitemcheckbox', 'menuitemradio', 'option', 'combobox', 'slider',
    'spinbutton', 'treeitem', 'listbox'
  ]);

  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const trunc = (s, n = MAX_NAME) => (s.length > n ? s.slice(0, n - 1) + '…' : s);

  function isVisible(el) {
    if (!el.isConnected) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) {
      // allow visually-hidden native checkbox/radio inside a visible label
      if (!(el.tagName === 'INPUT' && el.closest('label'))) return false;
    }
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none') return false;
    if (el.closest('[aria-hidden="true"],[hidden],[inert]')) return false;
    let p = el;
    while (p && p.nodeType === 1) {
      const s = getComputedStyle(p);
      if (s.display === 'none') return false;
      if (s.opacity === '0') {
        // Transparent ancestors hide content, but a transparent control *itself* is a common
        // custom-checkbox pattern (invisible native input on top of a drawn box): keep it when it
        // is a checkbox/radio or it is what actually receives clicks at its position.
        if (p !== el) return false;
        if (!(el.tagName === 'INPUT' && /^(checkbox|radio)$/i.test(el.type)) && !receivesClicks(el)) return false;
      }
      p = p.parentElement;
    }
    return true;
  }

  function receivesClicks(el) {
    const r = el.getBoundingClientRect();
    if (r.bottom <= 0 || r.top >= innerHeight || r.width < 1) return false;
    const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return !!top && (top === el || el.contains(top));
  }

  function roleOf(el) {
    const r = el.getAttribute('role');
    if (r) return r.split(' ')[0];
    const t = el.tagName.toLowerCase();
    if (t === 'a' && el.hasAttribute('href')) return 'link';
    if (t === 'button' || t === 'summary') return 'button';
    if (t === 'select') return el.multiple ? 'listbox' : 'combobox';
    if (t === 'textarea') return 'textbox';
    if (t === 'input') {
      const ty = (el.type || 'text').toLowerCase();
      if (['button', 'submit', 'reset', 'image'].includes(ty)) return 'button';
      if (ty === 'checkbox') return el.getAttribute('role') === 'switch' ? 'switch' : 'checkbox';
      if (ty === 'radio') return 'radio';
      if (ty === 'range') return 'slider';
      if (ty === 'number') return 'spinbutton';
      if (ty === 'search') return 'searchbox';
      if (ty === 'hidden') return null;
      return 'textbox';
    }
    if (el.isContentEditable && el.getAttribute('contenteditable') !== 'false') return 'textbox';
    if (el.hasAttribute('onclick') || (el.tabIndex >= 0 && el.hasAttribute('tabindex'))) return 'button';
    return null;
  }

  function textOfIds(ids) {
    return clean(ids.split(/\s+/).map(id => {
      const n = document.getElementById(id); return n ? n.innerText || n.textContent : '';
    }).join(' '));
  }

  function nameOf(el, role) {
    let n = el.getAttribute('aria-label');
    if (n) return clean(n);
    const lb = el.getAttribute('aria-labelledby');
    if (lb) { n = textOfIds(lb); if (n) return n; }
    const tag = el.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') {
      if (el.id) {
        const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
        if (l) { n = clean(l.innerText); if (n) return n; }
      }
      const wrap = el.closest('label');
      if (wrap) { n = clean(wrap.innerText); if (n) return n; }
      if (el.placeholder) return clean(el.placeholder);
      if (['button', 'submit', 'reset'].includes(el.type) && el.value) return clean(el.value);
      if (el.title) return clean(el.title);
      if (el.name) return clean(el.name);
      return '';
    }
    if (tag === 'IMG') return clean(el.alt);
    n = clean(el.innerText || el.textContent);
    if (!n) {
      const img = el.querySelector('img[alt]');
      if (img) n = clean(img.alt);
    }
    if (!n && el.title) n = clean(el.title);
    return n;
  }

  // Disambiguating context: row / list item / card heading / dialog / form legend / landmark
  function contextOf(el) {
    const parts = [];
    const row = el.closest('tr,[role=row]');
    if (row) {
      const cells = [...row.querySelectorAll('td,th,[role=cell],[role=gridcell]')]
        .filter(c => !c.contains(el) && !c.querySelector('select,button,input'))
        .map(c => clean(c.innerText)).filter(t => t && t.length < 40);
      if (cells.length) parts.push('row: ' + cells.slice(0, 3).join(' | '));
    } else {
      const item = el.closest('li,article,[role=listitem],[role=article],.card,[data-card]');
      if (item) {
        const h = item.querySelector('h1,h2,h3,h4,h5,h6,[role=heading],strong,b');
        const t = h ? clean(h.innerText) : clean(item.innerText).slice(0, 40);
        if (t && t !== nameOf(el)) parts.push('in: ' + trunc(t, 50));
      }
    }
    const dlg = el.closest('dialog,[role=dialog],[role=alertdialog]');
    if (dlg) parts.push('dialog: ' + trunc(clean(dlg.getAttribute('aria-label') || (dlg.querySelector('h1,h2,h3') || {}).innerText || 'dialog'), 40));
    const fs = el.closest('fieldset');
    if (fs) { const lg = fs.querySelector('legend'); if (lg) parts.push('group: ' + trunc(clean(lg.innerText), 40)); }
    const menu = el.closest('[role=menu],[role=listbox]');
    if (menu && menu !== el) { const ml = menu.getAttribute('aria-label'); if (ml) parts.push('menu: ' + clean(ml)); }
    return parts.join('; ');
  }

  function stateOf(el, role) {
    const s = {};
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') s.disabled = true;
    if (role === 'checkbox' || role === 'radio' || role === 'switch' || role === 'menuitemcheckbox') {
      const ac = el.getAttribute('aria-checked');
      s.checked = ac != null ? ac === 'true' : !!el.checked;
    }
    const ex = el.getAttribute('aria-expanded'); if (ex != null) s.expanded = ex === 'true';
    const sel = el.getAttribute('aria-selected'); if (sel === 'true') s.selected = true;
    if (el.tagName === 'SELECT') {
      s.value = clean(el.options[el.selectedIndex]?.text || '');
      s.options = [...el.options].slice(0, 25).map(o => clean(o.text));
    } else if ((el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') && !['checkbox', 'radio', 'button', 'submit'].includes(el.type)) {
      if (el.value) s.value = trunc(el.value, 60);
      if (el.type && el.type !== 'text' && el.tagName === 'INPUT') s.type = el.type;
    } else if (el.isContentEditable) {
      const v = clean(el.innerText); if (v) s.value = trunc(v, 60);
    }
    return s;
  }

  const out = [];
  const seen = new Set();
  function walk(root) {
    const all = root.querySelectorAll('*');
    for (const el of all) {
      if (el.shadowRoot) walk(el.shadowRoot);
      const role = roleOf(el);
      if (!role || !INTERACTIVE_ROLES.has(role)) continue;
      // skip a native input wrapped in a label we already captured? keep both; dedupe by node
      if (seen.has(el)) continue;
      if (!isVisible(el)) continue;
      // skip elements nested inside another interactive element of same name (e.g. span in button)
      seen.add(el);
      // occlusion: an in-view element whose centre is covered by something else
      // (modal backdrop, overlay) cannot be clicked -> drop it
      {
        const rr = el.getBoundingClientRect();
        if (rr.width >= 1 && rr.top >= 0 && rr.bottom <= innerHeight && rr.left >= 0 && rr.right <= innerWidth && root === document) {
          const top = document.elementFromPoint(rr.left + rr.width / 2, rr.top + rr.height / 2);
          if (top && top !== el && !el.contains(top) && !top.contains(el) && !(top.closest('label') && top.closest('label').contains(el))) {
            const lab = el.labels && [...el.labels].some(l => l.contains(top));
            if (!lab) continue;
          }
        }
      }
      let id = el.getAttribute('data-jev-id');
      if (!id) { id = 'e' + (++W.__jevSeq); el.setAttribute('data-jev-id', id); }
      const name = trunc(nameOf(el, role));
      const r = el.getBoundingClientRect();
      out.push({
        id, role, name,
        ctx: contextOf(el),
        state: stateOf(el, role),
        inView: r.bottom > 0 && r.top < innerHeight,
        href: role === 'link' ? (el.getAttribute('href') || '').slice(0, 80) : undefined,
      });
    }
  }
  walk(document);

  // page-level text signals: headings, alerts/status, dialogs (for context + verification)
  const texts = [];
  for (const h of document.querySelectorAll('h1,h2,h3,[role=heading],[role=alert],[role=status],.toast,output')) {
    if (!isVisible(h)) continue;
    const t = trunc(clean(h.innerText), 100);
    if (t) texts.push((h.matches('[role=alert],[role=status],.toast,output') ? '! ' : '# ') + t);
  }
  return {
    url: location.href, title: document.title, doc: W.__jevDoc,
    elements: out, texts: [...new Set(texts)].slice(0, 30),
    scroll: { y: Math.round(scrollY), h: document.documentElement.scrollHeight, vh: innerHeight },
  };
}
