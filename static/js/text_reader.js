(function () {
  const r = document.getElementById('readerRoot');
  if (!r) return;

  const pages = JSON.parse(r.dataset.pages || '[]');
  const productId = Number(r.dataset.productId || '0');
  let idx = parseInt(r.dataset.startPage || '1', 10);
  const total = pages.length;

  const totalEl = document.getElementById('total');
  const curEl = document.getElementById('cur');
  const pageEl = document.getElementById('page');
  const prog = document.getElementById('prog');

  if (totalEl) totalEl.textContent = String(total);

  const key = 'reader_' + productId;
  const saved = parseInt(sessionStorage.getItem(key) || String(idx), 10);
  if (!Number.isNaN(saved) && saved >= 1 && saved <= total) idx = saved;

  function render() {
    if (curEl) curEl.textContent = String(idx);
    if (pageEl) {
      pageEl.textContent = '';
      pageEl.appendChild(document.createTextNode(pages[idx - 1] || ''));
    }
    if (prog) {
      const p = Math.round((idx / Math.max(1, total)) * 100);
      prog.style.width = p + '%';
    }
    sessionStorage.setItem(key, String(idx));
    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  function next() { if (idx < total) { idx++; render(); } }
  function prev() { if (idx > 1) { idx--; render(); } }

  const nextBtn = document.getElementById('next');
  const prevBtn = document.getElementById('prev');
  const tocBtn  = document.getElementById('toc');

  if (nextBtn) nextBtn.addEventListener('click', next);
  if (prevBtn) prevBtn.addEventListener('click', prev);

  window.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowRight') next();
    if (e.key === 'ArrowLeft') prev();
  });

  if (tocBtn) {
    tocBtn.addEventListener('click', () => {
      const items = pages.map((_, i) => `${i + 1}`).join(', ');
      alert('Страницы: ' + items + '\nПерейдите стрелками или кнопками.');
    });
  }

  render();
})();
