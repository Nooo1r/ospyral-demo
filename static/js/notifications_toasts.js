(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const stack = document.querySelector('.toast-stack');
    if (!stack) return;

    const toasts = stack.querySelectorAll('.toast');

    toasts.forEach((el) => {
      const DEFAULT_MS = 5000;
      const ms = parseInt(el.dataset.duration, 10) || DEFAULT_MS;
      const href = el.dataset.href || "";

      el.style.setProperty('--dur', `${ms}ms`);

      const closeBtn = el.querySelector('.toast__close');
      const bar = el.querySelector('.toast__timer');

      const removeNow = () => {
        if (el && el.parentNode) el.remove();
      };

      let start = Date.now();
      let remaining = ms;
      let timer = setTimeout(removeNow, remaining);

      const pause = () => {
        clearTimeout(timer);
        remaining -= (Date.now() - start);
        if (bar) bar.style.animationPlayState = 'paused';
      };

      const resume = () => {
        start = Date.now();
        timer = setTimeout(removeNow, remaining);
        if (bar) bar.style.animationPlayState = 'running';
      };

      el.addEventListener('mouseenter', pause);
      el.addEventListener('mouseleave', resume);
      el.addEventListener('touchstart', pause, { passive: true });
      el.addEventListener('touchend', resume);

      if (closeBtn) {
        closeBtn.addEventListener('click', (ev) => {
          ev.stopPropagation();
          removeNow();
        });
      }

      const goToHref = () => {
        if (!href) return;
        window.location.href = href;
      };

      el.addEventListener('click', (ev) => {
        if (ev.target.closest('.toast__close')) return;
        goToHref();
      });

      el.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter' || ev.key === ' ') {
          ev.preventDefault();
          goToHref();
        }
      });
    });
  });
})();