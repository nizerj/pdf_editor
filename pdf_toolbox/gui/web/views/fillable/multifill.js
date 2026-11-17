// Fillable Editor - multi-filling: boxes with the same name AND type are linked.
// The exported PDF turns each linked group into ONE field with several widgets,
// so filling any box fills all of them (see features/fillable.py). Here the
// editor keeps their default value in sync, marks them (×N badge, dashed
// outline) and keeps new boxes unlinked unless the user asks for it:
//   - rename a box to another box's name, or
//   - pick a name in "Fill together with", or
//   - paste a linked copy (Ctrl+Shift+V).

let reservedNames = new Set();  // field names already in the PDF (also on pages not loaded yet)

function newFieldId() {
  return 'f_' + Math.random().toString(36).slice(2, 9);
}

function linkKey(f) {
  return f.type + '\u0000' + (f.name || '').trim();
}

function eachFormField(fn) {
  Object.keys(fieldsByPage).forEach(p => (fieldsByPage[p] || []).forEach(f => {
    if (f.type !== 'image') fn(f, Number(p));
  }));
}

function linkGroupSizes() {
  const sizes = {};
  eachFormField(f => { sizes[linkKey(f)] = (sizes[linkKey(f)] || 0) + 1; });
  return sizes;
}

// Every box linked to f (f included), with its page number.
function linkGroup(f) {
  const key = linkKey(f);
  const group = [];
  eachFormField((g, page) => { if (linkKey(g) === key) group.push({ f: g, page }); });
  return group;
}

function nameConflict(f) {
  const name = (f.name || '').trim();
  let other = null;
  eachFormField(g => { if (g.type !== f.type && (g.name || '').trim() === name) other = g; });
  return other;
}

// A name nobody uses yet (`base`, else base_2, base_3 ... or the next number).
function uniqueName(base, except) {
  const used = new Set(reservedNames);
  eachFormField(f => { if (f !== except) used.add((f.name || '').trim()); });
  base = (base || '').trim() || 'field';
  if (!used.has(base)) return base;
  const m = base.match(/^(.*?)_(\d+)$/);
  const stem = m ? m[1] : base;
  let n = m ? parseInt(m[2], 10) + 1 : 2;
  while (used.has(stem + '_' + n)) n++;
  return stem + '_' + n;
}

function syncLinkedValue(f) {
  linkGroup(f).forEach(g => { g.f.default = f.default; });
}

function selectedFormField() {
  const f = (fieldsByPage[pageIndex] || []).find(item => item.id === selectedId);
  return f && f.type !== 'image' ? f : null;
}

// Properties panel: "Fill together with" + info line.
function showLinkProps(f) {
  const select = document.getElementById('prop-link');
  const info = document.getElementById('prop-link-info');
  const group = linkGroup(f);
  const own = (f.name || '').trim();
  const names = new Set();
  eachFormField(g => { if (g.type === f.type && (g.name || '').trim() !== own) names.add((g.name || '').trim()); });

  select.innerHTML = '';
  const add = (value, text) => {
    const opt = document.createElement('option');
    opt.value = value;
    opt.textContent = text;
    select.appendChild(opt);
  };
  add('', '— Nothing (own value) —');
  if (group.length > 1) add(own, `${own} (${group.length} boxes)`);
  [...names].sort().forEach(n => add(n, n));
  select.value = group.length > 1 ? own : '';

  info.classList.remove('warn');
  const conflict = nameConflict(f);
  if (conflict) {
    info.classList.add('warn');
    info.textContent = `A ${conflict.type} box already uses this name. Only boxes of the same type can be linked, so this one will be exported under a different name.`;
  } else if (group.length > 1) {
    const pages = [...new Set(group.map(g => g.page + 1))].sort((a, b) => a - b);
    info.textContent = `Linked with ${group.length - 1} other box(es) on page ${pages.join(', ')}: filling any of them fills all.`;
  } else {
    info.textContent = '';
  }
}

function linkSelectedTo(name) {
  const f = selectedFormField();
  if (!f) return;
  pushUndo();
  if (!name) {
    if (linkGroup(f).length > 1) f.name = uniqueName(f.name, f);  // unlink: give it its own name
  } else {
    const peers = linkGroup({ type: f.type, name }).filter(g => g.f !== f);
    f.name = name;
    if (peers.length) f.default = peers[0].f.default || '';  // join the group's value
  }
  selectField(f.id);
  setStatus(name ? `"${f.name}" is now filled together with its linked boxes.` : `"${f.name}" now has its own value.`);
}

// Typing a name that matches other boxes links them once the edit is committed.
document.getElementById('prop-name').addEventListener('change', () => {
  const f = selectedFormField();
  if (!f) return;
  const others = linkGroup(f).filter(g => g.f !== f);
  if (!others.length) return;
  const theirs = others[0].f.default || '';
  if (theirs || !f.default) f.default = theirs;  // join the group's value ...
  else syncLinkedValue(f);                       // ... or share ours if the group had none
  selectField(f.id);
  setStatus(`"${f.name}" is linked with ${others.length} other box(es): they fill together.`);
});
