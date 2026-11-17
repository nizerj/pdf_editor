// Edit Pages view: rotate pages by 90 degrees and crop them with a mouse selection.
// Works on its own in-memory copy of a PDF (Api.edit_*); "Save PDF" writes a new file.

const EditPages = (() => {
  const BASE_SCALE = 1.5;
  const PT_TO_MM = 25.4 / 72;
  const $ = (id) => document.getElementById(id);
  const area = $('ep-canvas-area');
  const overlay = $('ep-overlay');
  const selBox = $('ep-selection');

  let pageIndex = 0;
  let pageCount = 0;
  let zoom = 1.0;          // relative to BASE_SCALE, like the Fillable Editor
  let fitMode = true;      // start with the whole page visible
  let scale = BASE_SCALE;  // scale of the page currently shown (CSS px per point)
  let selection = null;    // [x0, y0, x1, y1] in page points, as displayed
  let dirty = false;       // unsaved rotate / crop changes

  const allPages = () => $('ep-scope').value === 'all';
  const fail = (res, what) => setStatus('Error: ' + ((res && res.error) || what + ' failed'));

  // ---- document & paging ----
  async function open() {
    if (dirty && !confirm('Discard the unsaved changes to the current PDF?')) return;
    const res = await pywebview.api.edit_open_pdf();
    if (!res || !res.ok) {
      if (res && res.error) setStatus('Error: ' + res.error);
      return;
    }
    pageCount = res.page_count;
    zoom = 1.0;
    dirty = false;
    setFit(true);
    clearSelection();
    $('ep-empty-state').style.display = 'none';
    $('ep-page-wrap').style.display = 'block';
    await load(0);
    setStatus('Loaded for editing: ' + res.path);
  }

  async function load(idx) {
    const res = fitMode
      ? await pywebview.api.edit_render_page(idx, BASE_SCALE * zoom, viewerFitBox(area))
      : await pywebview.api.edit_render_page(idx, BASE_SCALE * zoom);
    if (!res || !res.ok) return false;
    pageIndex = idx;
    pageCount = res.page_count;
    scale = res.scale;
    if (fitMode) zoom = scale / BASE_SCALE;
    const img = $('ep-img');
    img.src = 'data:image/png;base64,' + res.image;
    img.style.width = res.width + 'px';
    img.style.height = res.height + 'px';
    $('ep-page').textContent = (idx + 1) + ' / ' + pageCount;
    $('ep-zoom').textContent = Math.round(zoom * 100) + '%';
    drawSelection();
    return true;
  }

  function changePage(delta) {
    const next = pageIndex + delta;
    if (pageCount === 0 || next < 0 || next >= pageCount) return;
    load(next);
  }

  // ---- zoom & fit ----
  function setFit(on) {
    fitMode = on;
    $('ep-fit').classList.toggle('active', on);
  }

  async function fit() {
    setFit(true);
    if (pageCount) await load(pageIndex);
  }

  async function changeZoom(delta) {
    if (pageCount === 0) return;
    const next = Math.min(4.0, Math.max(0.25, Math.round((zoom + delta) * 100) / 100));
    if (next === zoom) return;
    setFit(false);
    zoom = next;
    await load(pageIndex);
  }

  async function resetZoom() {
    if (pageCount === 0) return;
    setFit(false);
    zoom = 1.0;
    await load(pageIndex);
  }

  window.addEventListener('resize', debounce(() => {
    if (fitMode && pageCount > 0 && area.offsetParent !== null) load(pageIndex);
  }, 200));

  // ---- mouse selection (area to keep) ----
  function drawSelection() {
    if (!selection) {
      selBox.style.display = 'none';
      return;
    }
    const [x0, y0, x1, y1] = selection;
    selBox.style.display = 'block';
    selBox.style.left = (x0 * scale) + 'px';
    selBox.style.top = (y0 * scale) + 'px';
    selBox.style.width = ((x1 - x0) * scale) + 'px';
    selBox.style.height = ((y1 - y0) * scale) + 'px';
  }

  function clearSelection() {
    selection = null;
    drawSelection();
  }

  function describe([x0, y0, x1, y1]) {
    const w = x1 - x0, h = y1 - y0;
    return `${Math.round(w)} × ${Math.round(h)} pt (${Math.round(w * PT_TO_MM)} × ${Math.round(h * PT_TO_MM)} mm)`;
  }

  overlay.addEventListener('mousedown', (e) => {
    if (e.button !== 0 || pageCount === 0) return;
    e.preventDefault();
    const rect = overlay.getBoundingClientRect();
    const px = (ev) => Math.max(0, Math.min(rect.width, ev.clientX - rect.left));
    const py = (ev) => Math.max(0, Math.min(rect.height, ev.clientY - rect.top));
    const sx = px(e), sy = py(e);

    function onMove(ev) {
      const cx = px(ev), cy = py(ev);
      selection = [Math.min(sx, cx) / scale, Math.min(sy, cy) / scale,
                   Math.max(sx, cx) / scale, Math.max(sy, cy) / scale];
      drawSelection();
    }
    function onUp(ev) {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      onMove(ev);
      const [x0, y0, x1, y1] = selection;
      if ((x1 - x0) * scale < 3 && (y1 - y0) * scale < 3) {  // a plain click clears
        clearSelection();
        return;
      }
      setStatus('Selection: ' + describe(selection) + ' - click "Apply Crop" to keep only this area.');
    }
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && area.offsetParent !== null) clearSelection();
  });

  // ---- edits ----
  async function rotate(angle) {
    if (pageCount === 0) return;
    const res = await pywebview.api.edit_rotate(pageIndex, angle, allPages());
    if (!res || !res.ok) return fail(res, 'Rotation');
    dirty = true;
    clearSelection();
    await load(pageIndex);
    setStatus(`Rotated ${res.pages} page(s) ${angle > 0 ? 'clockwise' : 'counter-clockwise'}. Click "Save PDF" to keep the changes.`);
  }

  async function applyCrop() {
    if (pageCount === 0) return;
    if (!selection) {
      setStatus('Drag on the page to select the area to keep, then click "Apply Crop".');
      return;
    }
    const res = await pywebview.api.edit_crop(pageIndex, selection, allPages());
    if (!res || !res.ok) return fail(res, 'Crop');
    dirty = true;
    clearSelection();
    await load(pageIndex);
    setStatus(`Cropped ${res.pages} page(s). Click "Save PDF" to keep the changes.`);
  }

  async function resetCrop() {
    if (pageCount === 0) return;
    const res = await pywebview.api.edit_reset_crop(pageIndex, allPages());
    if (!res || !res.ok) return fail(res, 'Reset');
    dirty = true;
    clearSelection();
    await load(pageIndex);
    setStatus(`Crop removed from ${res.pages} page(s).`);
  }

  async function save() {
    if (pageCount === 0) return;
    setStatus('Saving PDF...');
    const res = await pywebview.api.edit_save();
    if (res && res.ok) {
      dirty = false;
      setStatus('Saved edited PDF to: ' + res.path);
    } else if (res && res.error) {
      setStatus('Error: ' + res.error);
    } else {
      setStatus('Save canceled');
    }
  }

  return { open, load, changePage, fit, changeZoom, resetZoom, rotate, applyCrop, resetCrop, save, clearSelection };
})();
