document.addEventListener('DOMContentLoaded', function () {
  document.querySelectorAll('.vp-stars[data-score]').forEach(function (el) {
    const s = parseFloat(el.dataset.score || '0');
    if (!isNaN(s)) el.style.setProperty('--rating', s.toFixed(1));
  });

  document.querySelectorAll('.stars').forEach(el => {
    const score = parseFloat(el.dataset.score || '0');
    if (isNaN(score)) return;
    const full = Math.floor(score);
    const half = (score - full) >= 0.5;
    let html = '';
    for (let i = 1; i <= 5; i++) {
      if (i <= full) html += '★';
      else if (i === full + 1 && half) html += '☆';
      else html += '☆';
    }
    el.textContent = html;
  });

  const searchInput = document.querySelector('input.flt.flt-search[name="q"]');
  if (searchInput && searchInput.form) {
    let t;
    searchInput.addEventListener('input', () => {
      clearTimeout(t);
      t = setTimeout(() => searchInput.form.requestSubmit(), 450);
    });
  }

  document.querySelectorAll('.product-card, .tp-card').forEach(card => {
    card.addEventListener('pointermove', e => {
      const r = card.getBoundingClientRect();
      const x = ((e.clientX - r.left) / r.width) * 100;
      card.style.setProperty('--mx', Math.max(0, Math.min(100, x)) + '%');
    }, { passive: true });
  });
});
