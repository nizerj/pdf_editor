// Merge PDFs view: build an ordered file list and merge it.

let mergeFiles = [];

async function addMergeFiles() {
  const res = await pywebview.api.pick_merge_files();
  if (!res || !res.ok) return;
  mergeFiles = mergeFiles.concat(res.files);
  renderMergeList();
}

function clearMergeFiles() {
  mergeFiles = [];
  renderMergeList();
}

function moveMergeItem(idx, dir) {
  const target = idx + dir;
  if (target < 0 || target >= mergeFiles.length) return;
  const tmp = mergeFiles[idx];
  mergeFiles[idx] = mergeFiles[target];
  mergeFiles[target] = tmp;
  renderMergeList();
}

function removeMergeItem(idx) {
  mergeFiles.splice(idx, 1);
  renderMergeList();
}

function renderMergeList() {
  const box = document.getElementById('merge-list');
  if (mergeFiles.length === 0) {
    box.innerHTML = '<div style="color:#6b7280; font-size:13px; padding:12px 0;">No PDF files added yet.</div>';
    return;
  }
  box.innerHTML = '';
  mergeFiles.forEach((f, idx) => {
    const row = document.createElement('div');
    row.className = 'merge-item';
    row.innerHTML = `
      <span style="color:#6b7280; font-size:12px; width:22px;">${idx + 1}.</span>
      <span class="path" title="${f}">${f}</span>
      <button class="btn" onclick="moveMergeItem(${idx}, -1)">&#9650;</button>
      <button class="btn" onclick="moveMergeItem(${idx}, 1)">&#9660;</button>
      <button class="btn danger" onclick="removeMergeItem(${idx})">&#10005;</button>
    `;
    box.appendChild(row);
  });
}

async function runMerge() {
  if (mergeFiles.length < 2) {
    setStatus('Add at least 2 PDF files to merge.');
    return;
  }
  const res = await pywebview.api.merge_pdfs(mergeFiles);
  if (res && res.ok) {
    setStatus('Merged PDF saved to: ' + res.path);
  } else if (res && res.error) {
    setStatus('Error: ' + res.error);
  }
}
