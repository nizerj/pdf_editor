// App shell helpers shared by every view.

function setStatus(msg) {
  document.getElementById('status-bar').textContent = msg;
}

function switchTab(tab, btn) {
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.getElementById('view-' + tab).classList.add('active');
}

// Size [width, height] in CSS px available for a page inside a scrollable
// viewer element: the box for "fit to page". Uses the outer size (scrollbars
// included, since a fitted page needs none) minus padding and borders.
function viewerFitBox(area) {
  const cs = getComputedStyle(area);
  const px = (v) => parseFloat(v) || 0;
  const w = area.offsetWidth - px(cs.paddingLeft) - px(cs.paddingRight) - px(cs.borderLeftWidth) - px(cs.borderRightWidth);
  const h = area.offsetHeight - px(cs.paddingTop) - px(cs.paddingBottom) - px(cs.borderTopWidth) - px(cs.borderBottomWidth);
  return [Math.max(50, Math.floor(w) - 2), Math.max(50, Math.floor(h) - 2)];
}

// Call fn at most once per `ms` burst (e.g. while the window is being resized).
function debounce(fn, ms) {
  let timer = null;
  return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); };
}
