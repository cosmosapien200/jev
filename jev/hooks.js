// JEV init script: runs before any page script (context.add_init_script).
// Marks elements that get a click-type event listener, so the snapshot can list plain
// <span>/<div>/<svg> elements that are clickable only through JavaScript (jQuery, d3, React
// handlers bound to the element itself). Listeners on window/document/html/body are delegation
// roots, not targets, and are ignored.
(() => {
  if (window.__jevHooked) return;
  Object.defineProperty(window, '__jevHooked', { value: true });
  const TYPES = new Set(['click', 'mousedown', 'mouseup', 'pointerdown', 'pointerup', 'dblclick', 'touchstart']);
  const orig = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function (type, fn, opts) {
    try {
      if (TYPES.has(type) && this instanceof Element && this !== document.documentElement && this !== document.body) {
        this.__jevClick = true;
      }
    } catch (e) { /* never break the page */ }
    return orig.call(this, type, fn, opts);
  };
})();
