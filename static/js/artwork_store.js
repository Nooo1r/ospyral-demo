document.addEventListener('DOMContentLoaded', function () {
  document.querySelectorAll('.vp-stars[data-score]').forEach(function (el) {
    const s = parseFloat(el.dataset.score || '0');
    if (!isNaN(s)) el.style.setProperty('--rating', s.toFixed(1));
  });
});
document.addEventListener('DOMContentLoaded', function () {
  document.querySelectorAll('.art-card').forEach(card => {
    card.addEventListener('pointermove', e => {
      const r = card.getBoundingClientRect();
      const x = ((e.clientX - r.left) / r.width) * 100;
      card.style.setProperty('--mx', Math.max(0, Math.min(100, x)) + '%');
    }, { passive: true });
  });
});