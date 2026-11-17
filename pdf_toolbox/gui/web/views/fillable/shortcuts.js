// Fillable Editor - keyboard shortcuts and copy / paste of boxes.
//   Del / Backspace     delete the selected box
//   Ctrl+C / Ctrl+X     copy / cut the selected box
//   Ctrl+V              paste a copy: same size, type, style and value, NEW name
//   Ctrl+Shift+V        paste a LINKED copy: same name, so both fill together
//   Ctrl+D              duplicate the selected box
//   Ctrl+Z, Ctrl+Y / Ctrl+Shift+Z   undo, redo (history.js)
//   Arrows              move the selected box 1 pt (Shift: 10 pt)
//   Esc                 deselect        PgUp / PgDn   previous / next page
// Shortcuts only work in this view and never while typing in a text field.

const PASTE_OFFSET = 12;  // points; repeated pastes cascade down-right
let clipboard = null;
let pasteCount = 0;
let lastNudge = 0;

function selectedBox() {
  return (fieldsByPage[pageIndex] || []).find(f => f.id === selectedId) || null;
}

function describeBox(f) {
  return f.type === 'image' ? `image "${f.name}"` : `"${f.name}"`;
}

function copySelected() {
  const f = selectedBox();
  if (!f) return false;
  clipboard = JSON.parse(JSON.stringify(f));
  pasteCount = 0;
  setStatus(`Copied ${describeBox(f)}. Ctrl+V pastes a copy, Ctrl+Shift+V a linked copy.`);
  return true;
}

function cutSelected() {
  const f = selectedBox();
  if (!f || !copySelected()) return;
  deleteSelected();
  setStatus(`Cut ${describeBox(f)}. Ctrl+V pastes it.`);
}

function insertCopy(src, linked, step) {
  if (pageCount === 0) return;
  pushUndo();
  const copy = JSON.parse(JSON.stringify(src));
  copy.id = newFieldId();
  const offset = PASTE_OFFSET * step;
  copy.x = Math.max(0, Math.min(src.x + offset, pageSizePt[0] - copy.w));
  copy.y = Math.max(0, Math.min(src.y + offset, pageSizePt[1] - copy.h));
  if (copy.type !== 'image' && !linked) copy.name = uniqueName(src.name);
  const list = fieldsByPage[pageIndex] || (fieldsByPage[pageIndex] = []);
  list.push(copy);
  selectField(copy.id);
  if (copy.type === 'image') setStatus(`Pasted ${describeBox(copy)}.`);
  else if (linked) setStatus(`Pasted a linked copy of "${copy.name}": both boxes fill together.`);
  else setStatus(`Pasted "${copy.name}" (own value). Ctrl+Shift+V pastes a linked copy instead.`);
}

function pasteClipboard(linked) {
  if (!clipboard) {
    setStatus('Nothing to paste: select a box and press Ctrl+C first.');
    return;
  }
  pasteCount += 1;
  insertCopy(clipboard, linked, pasteCount);
}

function duplicateSelected() {
  const f = selectedBox();
  if (f) insertCopy(f, false, 1);
}

function nudgeSelected(dx, dy) {
  const f = selectedBox();
  if (!f) return false;
  const now = Date.now();
  if (now - lastNudge > 800) pushUndo();  // a burst of arrow presses = one undo step
  lastNudge = now;
  f.x = Math.max(0, Math.min(f.x + dx, pageSizePt[0] - f.w));
  f.y = Math.max(0, Math.min(f.y + dy, pageSizePt[1] - f.h));
  renderFields();
  return true;
}

function isTyping(target) {
  return target && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName));
}

document.addEventListener('keydown', (e) => {
  if (!document.getElementById('view-fillable').classList.contains('active')) return;
  if (isTyping(e.target) || pageCount === 0) return;
  const mod = e.ctrlKey || e.metaKey;
  const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  const step = e.shiftKey ? 10 : 1;
  let handled = true;

  if (mod && key === 'z' && !e.shiftKey) undo();
  else if (mod && (key === 'y' || (key === 'z' && e.shiftKey))) redo();
  else if (mod && key === 'c') handled = copySelected();
  else if (mod && key === 'x') cutSelected();
  else if (mod && key === 'v') pasteClipboard(e.shiftKey);
  else if (mod && key === 'd') duplicateSelected();
  else if (mod) handled = false;
  else if (key === 'Delete' || key === 'Backspace') { handled = !!selectedId; deleteSelected(); }
  else if (key === 'Escape') selectField(null);
  else if (key === 'ArrowLeft') handled = nudgeSelected(-step, 0);
  else if (key === 'ArrowRight') handled = nudgeSelected(step, 0);
  else if (key === 'ArrowUp') handled = nudgeSelected(0, -step);
  else if (key === 'ArrowDown') handled = nudgeSelected(0, step);
  else if (key === 'PageDown') changePage(1);
  else if (key === 'PageUp') changePage(-1);
  else handled = false;

  if (handled) e.preventDefault();
});
