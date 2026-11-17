// Fillable Editor - images and vector figures (SVG) placed on the page.
// Items live in fieldsByPage like form boxes ({type: 'image', image_id,
// compression, x, y, w, h}); the files themselves stay in Python
// (Api.add_image) and only a preview is kept here. On export they are drawn
// into the page, under the form fields (features/images.py).

const imageAssets = {};  // image_id -> {name, kind, width, height, file_size, preview}
let estimateTimer = null;

function formatSize(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(2) + ' MB';
}

// Natural size in points: pixels shown at 96 dpi; SVG sizes are already points.
function naturalSizePt(asset) {
  return asset.kind === 'vector' ? [asset.width, asset.height] : [asset.width * 0.75, asset.height * 0.75];
}

// Called by the Image tool: `box` is the dragged area (points), or a click point.
async function placeImage(box, dragged) {
  if (pageCount === 0) return;
  const page = pageIndex;
  const res = await pywebview.api.add_image();
  if (!res || !res.ok) {
    if (res && res.error) setStatus('Error: ' + res.error);
    return;
  }
  imageAssets[res.image_id] = res;
  const aspect = res.width / res.height;
  let w, h;
  if (dragged) {  // fit inside the dragged box, keeping proportions
    w = box.w;
    h = w / aspect;
    if (h > box.h) { h = box.h; w = h * aspect; }
  } else {        // natural size, at most half the page
    const [nw, nh] = naturalSizePt(res);
    const s = Math.min(1, (pageSizePt[0] * 0.5) / nw, (pageSizePt[1] * 0.5) / nh);
    w = nw * s;
    h = nh * s;
  }
  w = Math.max(4, w);
  h = Math.max(4, h);
  const x = Math.max(0, Math.min(box.x, pageSizePt[0] - w));
  const y = Math.max(0, Math.min(box.y, pageSizePt[1] - h));
  pushUndo();
  const list = fieldsByPage[page] || (fieldsByPage[page] = []);
  const id = newFieldId();
  list.push({ id, name: res.name, type: 'image', image_id: res.image_id, compression: 'compressed', x, y, w, h });
  if (page === pageIndex) selectField(id);
  const what = res.kind === 'vector' ? 'figure' : 'image';
  setStatus(`Added ${what} "${res.name}" (${formatSize(res.file_size)}). Drag to move, corner to resize (Shift: free).`);
}

function renderImageBox(el, f) {
  el.className = 'field-box image' + (f.id === selectedId ? ' selected' : '');
  const asset = imageAssets[f.image_id];
  if (asset) el.style.backgroundImage = `url("${asset.preview}")`;
  el.title = asset ? asset.name : 'Image';
}

function showImageProps(f) {
  const asset = imageAssets[f.image_id] || {};
  const kind = asset.kind === 'vector' ? 'Vector figure (SVG)' : 'Image';
  const dims = asset.kind === 'vector'
    ? `${Math.round(asset.width)} × ${Math.round(asset.height)} pt`
    : `${asset.width} × ${asset.height} px`;
  document.getElementById('prop-image-info').textContent =
    `${kind}: ${asset.name || f.name}\n${dims}, file ${formatSize(asset.file_size || 0)}`;
  const select = document.getElementById('prop-compression');
  select.value = f.compression || 'compressed';
  select.disabled = asset.kind === 'vector';
  refreshImageEstimate(f);
}

// Ask Python how big the image will be in the PDF, for both choices.
function refreshImageEstimate(f) {
  clearTimeout(estimateTimer);
  const out = document.getElementById('prop-image-size');
  if (!f || f.type !== 'image') return;
  out.textContent = 'Calculating size...';
  estimateTimer = setTimeout(async () => {
    const res = await pywebview.api.image_estimate(f.image_id, f.w, f.h);
    if (selectedId !== f.id) return;
    if (!res || !res.ok) {
      out.textContent = (res && res.error) || '';
      return;
    }
    if (res.vector) {
      out.textContent = `Stays vector: sharp at any size, ${formatSize(res.bytes)}. Nothing to compress.`;
      return;
    }
    const c = res.compressed, o = res.original;
    const line = (label, e) => `${label}: ${formatSize(e.bytes)} (${e.format}, ${e.pixels.join('×')} px)`;
    out.textContent = line('Compressed', c) + '\n' + line('Original', o) +
      (c.bytes >= o.bytes ? '\nThe original is already as small: compressing would not help.' : '');
  }, 250);
}

function resetImageProportions() {
  const f = (fieldsByPage[pageIndex] || []).find(item => item.id === selectedId);
  const asset = f && imageAssets[f.image_id];
  if (!asset) return;
  pushUndo();
  f.h = f.w * asset.height / asset.width;
  renderFields();
  refreshImageEstimate(f);
}
