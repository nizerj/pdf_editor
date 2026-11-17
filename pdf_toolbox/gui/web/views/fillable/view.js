// Fillable Editor view: open/render pages, zoom & paging, draw/edit form
// fields, auto-detect and export. Backend calls go to pywebview.api.
// Features of this view live in their own files (loaded after this one):
//   history.js    undo / redo            multifill.js  linked boxes (same name)
//   images.js     images & SVG figures   shortcuts.js  keyboard shortcuts, copy/paste

// ---- state ----
let currentTool = 'text';
let currentStyle = 'blue';
let pageIndex = 0;
let pageCount = 0;
let baseScale = 1.5;
let zoomFactor = 1.0;
let pageScale = 1.5;
let fieldsByPage = {};
let selectedId = null;
let fitMode = false;  // "Fit" zoom: page scaled to fit the viewer, kept on page change / resize
let pageSizePt = [0, 0];  // size of the current page in points, as displayed

const overlay = document.getElementById('overlay');
const pdfImg = document.getElementById('pdf-img');
const pageWrap = document.getElementById('page-wrap');
const emptyState = document.getElementById('empty-state');
const canvasArea = document.getElementById('canvas-area');

// ---- tools & styles ----
function setTool(t) {
  currentTool = t;
  document.querySelectorAll('#view-fillable .tool-group:first-of-type .tool-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('tool-' + t).classList.add('active');
}

function onDefaultStyleChange(val) {
  currentStyle = val;
}

function applyStyleToAll() {
  pushUndo();
  Object.keys(fieldsByPage).forEach(p => {
    (fieldsByPage[p] || []).forEach(f => {
      if (f.type !== 'image') f.style = currentStyle;
    });
  });
  if (selectedId) {
    document.getElementById('prop-style').value = currentStyle;
  }
  renderFields();
  setStatus('Applied "' + currentStyle + '" style to all boxes.');
}

// ---- zoom ----
function setFitMode(on) {
  fitMode = on;
  document.getElementById('fit-btn').classList.toggle('active', on);
}

async function fitToPage() {
  if (pageCount === 0) return;
  setFitMode(true);
  await loadPage(pageIndex);
}

async function changeZoom(delta) {
  if (pageCount === 0) return;
  const next = Math.min(4.0, Math.max(0.5, Math.round((zoomFactor + delta) * 100) / 100));
  if (next === zoomFactor) return;
  setFitMode(false);
  zoomFactor = next;
  document.getElementById('zoom-indicator').textContent = Math.round(zoomFactor * 100) + '%';
  await loadPage(pageIndex);
}

async function resetZoom() {
  if (pageCount === 0 || (zoomFactor === 1.0 && !fitMode)) return;
  setFitMode(false);
  zoomFactor = 1.0;
  document.getElementById('zoom-indicator').textContent = '100%';
  await loadPage(pageIndex);
}

canvasArea.addEventListener('wheel', (e) => {
  if (e.ctrlKey) {
    e.preventDefault();
    changeZoom(e.deltaY < 0 ? 0.25 : -0.25);
  }
}, { passive: false });

window.addEventListener('resize', debounce(() => {
  if (fitMode && pageCount > 0 && canvasArea.offsetParent !== null) loadPage(pageIndex);
}, 200));

// ---- document: open & page navigation ----
async function openPdf() {
  const res = await pywebview.api.open_pdf();
  if (!res || !res.ok) return;
  pageCount = res.page_count;
  pageIndex = 0;
  zoomFactor = 1.0;
  setFitMode(false);
  document.getElementById('zoom-indicator').textContent = '100%';
  fieldsByPage = {};
  selectedId = null;
  reservedNames = new Set(res.field_names || []);
  clearHistory();
  emptyState.style.display = 'none';
  pageWrap.style.display = 'block';
  await loadPage(0);
  setStatus('Loaded: ' + res.path);
}

async function loadPage(idx) {
  const targetScale = baseScale * zoomFactor;
  const res = fitMode
    ? await pywebview.api.render_page(idx, targetScale, viewerFitBox(canvasArea))
    : await pywebview.api.render_page(idx, targetScale);
  if (!res || !res.ok) return;
  pageIndex = idx;
  pageScale = res.scale;
  if (fitMode) {
    zoomFactor = res.scale / baseScale;
    document.getElementById('zoom-indicator').textContent = Math.round(zoomFactor * 100) + '%';
  }
  pdfImg.src = 'data:image/png;base64,' + res.image;
  pdfImg.style.width = res.width + 'px';
  pdfImg.style.height = res.height + 'px';
  pageSizePt = [res.width / res.scale, res.height / res.scale];
  document.getElementById('page-indicator').textContent = (idx + 1) + ' / ' + pageCount;
  if (!fieldsByPage[idx]) {
    fieldsByPage[idx] = (res.existing_fields || []).map(f => ({
      ...f,
      style: f.style || currentStyle
    }));
  }
  selectField(selectedId);
  renderFields();
}

function changePage(delta) {
  if (pageCount === 0) return;
  const next = pageIndex + delta;
  if (next < 0 || next >= pageCount) return;
  selectedId = null;
  loadPage(next);
}

// ---- fields: render, select, edit ----
function renderFields() {
  overlay.innerHTML = '';
  const list = fieldsByPage[pageIndex] || [];
  const groupSizes = linkGroupSizes();
  const selected = list.find(item => item.id === selectedId);
  const selectedKey = selected && selected.type !== 'image' ? linkKey(selected) : null;
  list.forEach(f => {
    const styleName = f.style || 'blue';
    const el = document.createElement('div');
    el.className = 'field-box style-' + styleName + ' ' + f.type + (f.id === selectedId ? ' selected' : '');
    el.style.left = (f.x * pageScale) + 'px';
    el.style.top = (f.y * pageScale) + 'px';
    el.style.width = (f.w * pageScale) + 'px';
    el.style.height = (f.h * pageScale) + 'px';

    if (f.type === 'image') {
      renderImageBox(el, f);
    } else {
      const linked = groupSizes[linkKey(f)] || 1;
      if (linked > 1) {
        // tab on the box's top edge (outside it: never covers its text or resize handle)
        const badge = document.createElement('span');
        badge.className = 'link-badge';
        badge.textContent = '×' + linked;
        badge.style.left = ((f.x + f.w) * pageScale) + 'px';
        badge.style.top = (f.y * pageScale) + 'px';
        overlay.appendChild(badge);
        el.title = `Linked: "${f.name}" fills together with ${linked - 1} other box(es)`;
        if (f.id !== selectedId && linkKey(f) === selectedKey) el.classList.add('linked-peer');
      }
    }
    if (f.type === 'image') {
      // the preview image is the content (renderImageBox): no text label
    } else if (f.type === 'checkbox') {
      el.textContent = 'X';
      el.style.fontSize = Math.max(8, Math.min(f.w, f.h) * pageScale * 0.75) + 'px';
    } else {
      el.textContent = f.default ? f.default : f.name;
      el.style.fontSize = Math.max(9, Math.min(13, f.h * pageScale * 0.55)) + 'px';
    }

    el.addEventListener('mousedown', (e) => {
      if (e.target.classList.contains('resize-handle')) return;
      e.stopPropagation();
      selectField(f.id);
      startDragField(e, f);
    });

    const handle = document.createElement('div');
    handle.className = 'resize-handle';
    handle.addEventListener('mousedown', (e) => {
      e.stopPropagation();
      selectField(f.id);
      startResizeField(e, f);
    });
    el.appendChild(handle);
    overlay.appendChild(el);
  });
}

function selectField(id) {
  commitPropEdit();
  selectedId = id;
  const list = fieldsByPage[pageIndex] || [];
  const f = list.find(item => item.id === id);
  const noSel = document.getElementById('no-selection');
  const form = document.getElementById('prop-form');
  if (!f) {
    selectedId = null;
    noSel.style.display = 'block';
    form.style.display = 'none';
  } else {
    noSel.style.display = 'none';
    form.style.display = 'flex';
    const isImage = f.type === 'image';
    document.getElementById('field-props').style.display = isImage ? 'none' : 'flex';
    document.getElementById('image-props').style.display = isImage ? 'flex' : 'none';
    if (isImage) {
      showImageProps(f);
    } else {
      document.getElementById('prop-name').value = f.name;
      document.getElementById('prop-type').value = f.type;
      document.getElementById('prop-style').value = f.style || 'blue';
      document.getElementById('prop-default').value = f.default || '';
      showLinkProps(f);
    }
  }
  renderFields();
}

function updateSelectedProp(key, val) {
  const list = fieldsByPage[pageIndex] || [];
  const f = list.find(item => item.id === selectedId);
  if (!f) return;
  beginPropEdit();
  f[key] = val;
  if (key === 'default') syncLinkedValue(f);           // linked boxes share one value
  if (key === 'name' || key === 'type') showLinkProps(f);
  if (key === 'compression') refreshImageEstimate(f);
  renderFields();
}

function deleteSelected() {
  if (!selectedId) return;
  pushUndo();
  fieldsByPage[pageIndex] = (fieldsByPage[pageIndex] || []).filter(f => f.id !== selectedId);
  selectField(null);
}

function clearPageFields() {
  if ((fieldsByPage[pageIndex] || []).length) pushUndo();
  fieldsByPage[pageIndex] = [];
  selectField(null);
}

// ---- fields: draw, drag, resize ----
overlay.addEventListener('mousedown', (e) => {
  if (e.target !== overlay) return;
  const rect = overlay.getBoundingClientRect();
  const startX = e.clientX - rect.left;
  const startY = e.clientY - rect.top;

  const temp = document.createElement('div');
  temp.className = 'field-box style-' + currentStyle + ' ' + currentTool;
  overlay.appendChild(temp);

  function onMove(ev) {
    const curX = Math.max(0, Math.min(rect.width, ev.clientX - rect.left));
    const curY = Math.max(0, Math.min(rect.height, ev.clientY - rect.top));
    const x = Math.min(startX, curX);
    const y = Math.min(startY, curY);
    const w = Math.abs(curX - startX);
    const h = Math.abs(curY - startY);
    temp.style.left = x + 'px';
    temp.style.top = y + 'px';
    temp.style.width = w + 'px';
    temp.style.height = h + 'px';
  }

  function onUp(ev) {
    window.removeEventListener('mousemove', onMove);
    window.removeEventListener('mouseup', onUp);
    temp.remove();

    const curX = Math.max(0, Math.min(rect.width, ev.clientX - rect.left));
    const curY = Math.max(0, Math.min(rect.height, ev.clientY - rect.top));
    let x = Math.min(startX, curX) / pageScale;
    let y = Math.min(startY, curY) / pageScale;
    let w = Math.abs(curX - startX) / pageScale;
    let h = Math.abs(curY - startY) / pageScale;

    if (currentTool === 'image') {
      placeImage({ x, y, w, h }, !(w < 3 && h < 3));
      return;
    }
    if (w < 3 && h < 3) {
      if (currentTool === 'checkbox') {
        w = 12; h = 12;
      } else if (currentTool === 'multiline') {
        w = 180; h = 55;
      } else {
        w = 140; h = 20;
      }
    } else {
      w = Math.max(4, w);
      h = Math.max(4, h);
    }

    const list = fieldsByPage[pageIndex] || (fieldsByPage[pageIndex] = []);
    const id = newFieldId();
    // unique in the whole document: same-name boxes would be linked (multifill.js)
    const name = uniqueName(currentTool + '_' + (pageIndex + 1) + '_' + (list.length + 1));
    pushUndo();
    list.push({ id, name, type: currentTool, style: currentStyle, x, y, w, h, default: '' });
    selectField(id);
  }

  window.addEventListener('mousemove', onMove);
  window.addEventListener('mouseup', onUp);
});

function startDragField(e, field) {
  const startX = e.clientX;
  const startY = e.clientY;
  const origX = field.x;
  const origY = field.y;
  const before = historySnapshot();
  let moved = false;

  function onMove(ev) {
    moved = true;
    field.x = Math.max(0, origX + (ev.clientX - startX) / pageScale);
    field.y = Math.max(0, origY + (ev.clientY - startY) / pageScale);
    renderFields();
  }
  function onUp() {
    window.removeEventListener('mousemove', onMove);
    window.removeEventListener('mouseup', onUp);
    if (moved) pushUndo(before);
  }
  window.addEventListener('mousemove', onMove);
  window.addEventListener('mouseup', onUp);
}

function startResizeField(e, field) {
  const startX = e.clientX;
  const startY = e.clientY;
  const origW = field.w;
  const origH = field.h;
  const before = historySnapshot();
  let moved = false;

  function onMove(ev) {
    moved = true;
    field.w = Math.max(4, origW + (ev.clientX - startX) / pageScale);
    field.h = Math.max(4, origH + (ev.clientY - startY) / pageScale);
    if (field.type === 'image' && !ev.shiftKey) {  // images keep their proportions (Shift: free)
      const ratio = origW / origH;
      if (field.w / field.h > ratio) field.h = field.w / ratio;
      else field.w = field.h * ratio;
    }
    renderFields();
  }
  function onUp() {
    window.removeEventListener('mousemove', onMove);
    window.removeEventListener('mouseup', onUp);
    if (moved) {
      pushUndo(before);
      if (field.type === 'image') refreshImageEstimate(field);
    }
  }
  window.addEventListener('mousemove', onMove);
  window.addEventListener('mouseup', onUp);
}

// ---- auto-detect ----
async function autoDetect() {
  if (pageCount === 0) return;
  const res = await pywebview.api.auto_detect_page(pageIndex, currentStyle);
  if (!res || !res.ok) return;
  pushUndo();
  const current = fieldsByPage[pageIndex] || [];
  fieldsByPage[pageIndex] = current.concat(res.fields);
  res.fields.forEach(f => { f.name = uniqueName(f.name, f); });  // never link by accident
  renderFields();
  setStatus('Auto-detected ' + res.fields.length + ' field(s) on page ' + (pageIndex + 1));
}

// ---- export fillable PDF ----
async function saveFillable() {
  if (pageCount === 0) return;
  setStatus('Saving fillable PDF...');
  const res = await pywebview.api.save_fillable(fieldsByPage);
  if (res && res.ok) {
    setStatus('Saved fillable PDF to: ' + res.path);
  } else if (res && res.error) {
    setStatus('Error: ' + res.error);
  } else {
    setStatus('Save canceled');
  }
}
