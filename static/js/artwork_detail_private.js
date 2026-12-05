document.addEventListener('DOMContentLoaded', () => {
  const gallery = document.querySelector('.page-gallery');
  const buttons = document.querySelectorAll('.segmented .seg');
  if (gallery && buttons.length) {
    const setMode = (mode) => {
      gallery.setAttribute('data-mode', mode);
      buttons.forEach(b => {
        const active = b.dataset.view === mode;
        b.classList.toggle('active', active);
        b.setAttribute('aria-pressed', String(active));
      });
    };
    buttons.forEach(btn => btn.addEventListener('click', () => setMode(btn.dataset.view)));
    setMode('auto');
  }

  document.addEventListener('contextmenu', (e) => {
    if (e.target.matches('.page-card img')) e.preventDefault();
  }, { capture: true });
  document.addEventListener('dragstart', (e) => {
    if (e.target.matches('.page-card img')) e.preventDefault();
  }, { capture: true });
});
