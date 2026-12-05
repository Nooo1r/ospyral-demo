document.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-open]');
  if (!btn) return;

  const id = btn.getAttribute('data-open');
  const panel = document.getElementById(id);
  if (!panel) return;

  const willOpen = panel.hasAttribute('hidden');
  panel.toggleAttribute('hidden', !willOpen);
  panel.classList.toggle('is-open', willOpen);
});