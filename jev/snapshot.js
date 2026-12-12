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
    'spinbutton', 'treeitem', 'listbox', 'clickable'
  ]);
  // real controls: a JS-clickable span inside one of these is the control's text, not a target
  const CONTROL_SEL = 'a[href],button,input,select,textarea,summary,[role=button],[role=link],[role=tab],' +
    '[role=menuitem],[role=option],[role=checkbox],[role=radio],[role=switch],[role=treeitem],[contenteditable=true]';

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
    if (jsClickable(el)) return 'clickable';
    return null;
  }

  // Clickable only through JavaScript: a click-type listener bound to the element itself (marked by
  // hooks.js), an onclick/onmousedown property, or the outermost element showing a pointer cursor
  // (catches handlers delegated to a parent). Not listed when it sits inside a real control, or
  // when it wraps real controls (they are listed themselves).
  function jsClickable(el) {
    if (el === document.body || el === document.documentElement) return false;
    if (/^(SCRIPT|STYLE|HEAD|LABEL|OPTION|CANVAS|IFRAME|svg)$/.test(el.tagName)) return false;
    const own = el.__jevClick || typeof el.onclick === 'function' || typeof el.onmousedown === 'function';
    if (!own) {
      if (getComputedStyle(el).cursor !== 'pointer') return false;
      const pp = el.parentElement;
      if (pp && pp !== document.body && getComputedStyle(pp).cursor === 'pointer') return false;
    }
    if (el.parentElement && el.parentElement.closest(CONTROL_SEL)) return false;
    if (el.querySelector(CONTROL_SEL)) return false;
    if (own) {
      // a parent that handles clicks for its children (event delegation): the children, which show
      // a pointer cursor but have no listener of their own, are the targets; the parent is not
      const kids = el.getElementsByTagName('*');
      for (let i = 0; i < kids.length && i < 300; i++) {
        const k = kids[i];
        if (!k.__jevClick && typeof k.onclick !== 'function' && getComputedStyle(k).cursor === 'pointer' &&
            getComputedStyle(el).cursor !== 'pointer') return false;
      }
    }
    return true;
  }

  // A short description for an element with no text (icon, coloured box, SVG shape).
  function describe(el) {
    const tag = el.tagName.toLowerCase();
    const parts = [tag];
    const cls = typeof el.className === 'string' ? el.className.trim().split(/\s+/).filter(Boolean).slice(0, 2) : [];
    if (cls.length) parts.push('.' + cls.join('.'));
    const cs = getComputedStyle(el);
    const col = el.getAttribute('fill') || el.style.backgroundColor || el.style.background ||
      (el instanceof SVGElement ? cs.fill : cs.backgroundColor);
    if (col && !/^(rgba\(0, 0, 0, 0\)|transparent|none)$/.test(col)) parts.push('color ' + col);
    if (el.id && !/^\d/.test(el.id)) parts.push('#' + el.id);
    return parts.join(' ');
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
    if (!n && (role === 'clickable' || role === 'button' || role === 'link')) n = describe(el);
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
    if (!parts.length && !/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName) && !clean(el.innerText || el.textContent)) {
      // an icon with no text of its own ("star", "trash"): say which item it belongs to
      let a = el.parentElement;
      for (let i = 0; a && a !== document.body && i < 5; i++, a = a.parentElement) {
        const t = clean(a.innerText);
        if (t) { parts.push('in: ' + trunc(t, 50)); break; }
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
  const captured = new Set();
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
      captured.add(el);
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

  // Visible non-interactive text (table rows, paragraphs, labels of a problem), so the model can
  // read what the page says, not just what it can click. One entry per block; table cells joined
  // with " | ". Text inside listed elements and headings is left out (already shown).
  function pageText() {
    const vc = new Map(), dc = new Map();
    const style = (e) => { let s = dc.get(e); if (!s) { s = getComputedStyle(e); dc.set(e, s); } return s; };
    const shown = (e) => {
      if (!e || e.nodeType !== 1) return true;
      if (vc.has(e)) return vc.get(e);
      const cs = style(e);
      const v = !(cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0' || e.hidden ||
                  e.getAttribute('aria-hidden') === 'true') && shown(e.parentElement);
      vc.set(e, v); return v;
    };
    const inListed = (e) => { for (; e && e !== document.body; e = e.parentElement) if (captured.has(e)) return true; return false; };
    const blockOf = (e) => {
      while (e && e !== document.body && /^(inline|inline-block|inline-flex|contents)$/.test(style(e).display)) e = e.parentElement;
      return e || document.body;
    };
    const blocks = new Map(), order = [];
    const tw = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
    let n, budget = 4000;
    while ((n = tw.nextNode()) && budget-- > 0) {
      const t = clean(n.nodeValue);
      if (!t) continue;
      const p = n.parentElement;
      if (!p || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|OPTION|TEXTAREA|SELECT)$/.test(p.tagName)) continue;
      if (p.closest('h1,h2,h3,[role=heading],[role=alert],[role=status],.toast,output')) continue;
      if (inListed(p) || !shown(p)) continue;
      const lab = p.closest('label');  // a label's text is already its control's name
      if (lab && (lab.control ? captured.has(lab.control) : true)) continue;
      const r = p.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) continue;
      const cell = p.closest('td,th,[role=cell],[role=gridcell],[role=columnheader]');
      const block = cell ? (cell.closest('tr,[role=row]') || cell) : blockOf(p);
      let b = blocks.get(block);
      if (!b) { b = { parts: [], cell: null }; blocks.set(block, b); order.push(block); }
      if (b.parts.length && cell && b.cell !== cell) b.parts.push('|');
      b.cell = cell; b.parts.push(t);
    }
    const res = [];
    for (const bl of order) {
      const t = trunc(clean(blocks.get(bl).parts.join(' ')), 200);
      if (t && !res.includes(t)) res.push(t);
      if (res.length >= 120) break;
    }
    return res;
  }

  // page-level text signals: headings, alerts/status, dialogs (for context + verification)
  const texts = [];
  for (const h of document.querySelectorAll('h1,h2,h3,[role=heading],[role=alert],[role=status],.toast,output')) {
    if (!isVisible(h)) continue;
    const t = trunc(clean(h.innerText), 100);
    if (t) texts.push((h.matches('[role=alert],[role=status],.toast,output') ? '! ' : '# ') + t);
  }
  return {
    url: location.href, title: document.title, doc: W.__jevDoc,
    elements: out, texts: [...new Set(texts)].slice(0, 30), content: pageText(),
    scroll: { y: Math.round(scrollY), h: document.documentElement.scrollHeight, vh: innerHeight },
  };
}
