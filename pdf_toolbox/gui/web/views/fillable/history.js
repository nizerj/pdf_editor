// Fillable Editor - undo / redo (Ctrl+Z, Ctrl+Y / Ctrl+Shift+Z).
// Every edit pushes a snapshot of fieldsByPage (and of the selection, so an undo
// re-selects the box it brings back) before changing it. Typing in
// the properties panel is coalesced: one undo step per edited box, committed
// when focus leaves the panel or another box is selected.

const HISTORY_LIMIT = 100;
let undoStack = [];
let redoStack = [];
let propEditSnapshot = null;

function historySnapshot() {
  return JSON.stringify({ fields: fieldsByPage, selected: selectedId });
}

function recordUndo(snapshot) {
  undoStack.push(snapshot);
  if (undoStack.length > HISTORY_LIMIT) undoStack.shift();
  redoStack = [];
}

// Call before changing fieldsByPage (or pass the snapshot taken before the change).
function pushUndo(snapshot) {
  const state = snapshot === undefined ? historySnapshot() : snapshot;
  commitPropEdit();  // an unfinished panel edit becomes its own, earlier undo step
  recordUndo(state);
}

function clearHistory() {
  undoStack = [];
  redoStack = [];
  propEditSnapshot = null;
}

function beginPropEdit() {
  if (propEditSnapshot === null) propEditSnapshot = historySnapshot();
}

function commitPropEdit() {
  const before = propEditSnapshot;
  propEditSnapshot = null;
  if (before !== null && before !== historySnapshot()) recordUndo(before);
}

function restoreFrom(from, to) {
  commitPropEdit();
  if (!from.length) return false;
  to.push(historySnapshot());
  const state = JSON.parse(from.pop());
  fieldsByPage = state.fields;
  const onPage = (id) => id && (fieldsByPage[pageIndex] || []).some(f => f.id === id);
  selectField(onPage(state.selected) ? state.selected : (onPage(selectedId) ? selectedId : null));
  return true;
}

function undo() {
  setStatus(restoreFrom(undoStack, redoStack) ? 'Undone.' : 'Nothing to undo.');
}

function redo() {
  setStatus(restoreFrom(redoStack, undoStack) ? 'Redone.' : 'Nothing to redo.');
}

document.getElementById('prop-form').addEventListener('focusout', commitPropEdit);
