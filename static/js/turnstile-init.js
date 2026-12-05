document.addEventListener('DOMContentLoaded', function () {
  if (!window.turnstile) return;
  document.querySelectorAll('.cf-turnstile').forEach(el => {
    const sitekey = el.getAttribute('data-sitekey');
    if (!sitekey) return;
    try {
      turnstile.render(el, {
        sitekey,
        callback: token => {
          const h = document.getElementById('cf-turnstile-response');
          if (h) h.value = token;
        }
      });
    } catch (e) { /* no-op */ }
  });
});
