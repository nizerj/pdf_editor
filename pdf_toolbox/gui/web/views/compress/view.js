// Compress view: shrink a PDF at one of three levels (light / medium / high).

const Compress = (() => {
  let file = null;  // {path, size} of the selected PDF
  let busy = false;

  function formatBytes(n) {
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    return (n / (1024 * 1024)).toFixed(2) + ' MB';
  }

  function level() {
    const el = document.querySelector('input[name="cp-level"]:checked');
    return el ? el.value : 'medium';
  }

  async function pick() {
    const res = await pywebview.api.pick_compress_file();
    if (!res || !res.ok) {
      if (res && res.error) setStatus('Error: ' + res.error);
      return;
    }
    file = { path: res.path, size: res.size };
    document.getElementById('cp-file').textContent = res.path + '  (' + formatBytes(res.size) + ')';
    document.getElementById('cp-result').textContent = '';
    setStatus('Selected for compression: ' + res.path);
  }

  async function run() {
    if (busy) return;
    if (!file) {
      setStatus('Select a PDF to compress first.');
      return;
    }
    busy = true;
    document.getElementById('cp-run').disabled = true;
    setStatus('Compressing (' + level() + ')...');
    try {
      const res = await pywebview.api.compress_pdf(file.path, level());
      const out = document.getElementById('cp-result');
      if (res && res.ok) {
        const pct = res.original_size ? 100 * (res.original_size - res.new_size) / res.original_size : 0;
        out.textContent = res.kept_original
          ? `Already as small as possible at this level: saved an unchanged copy (${formatBytes(res.new_size)}). Saved to: ${res.path}`
          : `${formatBytes(res.original_size)} → ${formatBytes(res.new_size)} (−${pct.toFixed(1)}%). Saved to: ${res.path}`;
        setStatus('Compressed PDF saved to: ' + res.path);
      } else if (res && res.error) {
        setStatus('Error: ' + res.error);
      } else {
        setStatus('Compression canceled');
      }
    } finally {
      busy = false;
      document.getElementById('cp-run').disabled = false;
    }
  }

  return { pick, run, formatBytes };
})();
