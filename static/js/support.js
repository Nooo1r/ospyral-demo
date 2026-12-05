document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-copy-text]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const text = btn.getAttribute('data-copy-text') || '';
      if (!text) return;

      const done = () => {
        const old = btn.textContent;
        btn.textContent = 'Скопировано';
        setTimeout(() => (btn.textContent = old), 1200);
      };

      try {
        await navigator.clipboard.writeText(text);
        done();
      } catch {
        const ta = document.createElement('textarea');
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        ta.remove();
        done();
      }
    });
  });
});