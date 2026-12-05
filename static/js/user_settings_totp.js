document.addEventListener('DOMContentLoaded', () => {

  document.querySelectorAll('[data-otp-target]').forEach((wrap) => {
    const targetName = wrap.getAttribute('data-otp-target');
    const form = wrap.closest('form');
    if (!form || !targetName) return;

    const hidden = form.querySelector(`input[name="${targetName}"]`);
    if (!hidden) return;

    const boxes = Array.from(wrap.querySelectorAll('input.otp'));
    if (!boxes.length) return;

    const sync = () => {
      hidden.value = boxes
        .map((b) => (b.value || '').replace(/\D/g, '').slice(0, 1))
        .join('');
    };

    const focusAt = (i) => {
      const el = boxes[Math.max(0, Math.min(boxes.length - 1, i))];
      if (el) el.focus();
    };

    boxes.forEach((box, i) => {
      box.setAttribute('inputmode', 'numeric');
      box.setAttribute('autocomplete', 'one-time-code');

      box.addEventListener('input', () => {
        box.value = (box.value || '').replace(/\D/g, '').slice(-1);
        sync();
        if (box.value && i < boxes.length - 1) focusAt(i + 1);
      });

      box.addEventListener('keydown', (e) => {
        if (e.key === 'Backspace' && !box.value && i > 0) {
          focusAt(i - 1);
        }
        if (e.key === 'ArrowLeft') {
          e.preventDefault();
          focusAt(i - 1);
        }
        if (e.key === 'ArrowRight') {
          e.preventDefault();
          focusAt(i + 1);
        }
      });

      box.addEventListener('paste', (e) => {
        const txt = (e.clipboardData || window.clipboardData).getData('text') || '';
        const digits = txt.replace(/\D/g, '').slice(0, boxes.length);
        if (!digits) return;

        e.preventDefault();
        digits.split('').forEach((d, idx) => {
          if (boxes[idx]) boxes[idx].value = d;
        });
        sync();
        focusAt(Math.min(digits.length, boxes.length - 1));
      });
    });

    const preset = (hidden.value || '').replace(/\D/g, '').slice(0, boxes.length);
    if (preset) {
      preset.split('').forEach((d, idx) => {
        if (boxes[idx]) boxes[idx].value = d;
      });
      sync();
    }
  });

  document.querySelectorAll('[data-copy]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const sel = btn.getAttribute('data-copy');
      const el = document.querySelector(sel);
      if (!el) return;
      const text = el.innerText.trim();
      try {
        await navigator.clipboard.writeText(text);
        btn.textContent = 'Скопировано';
        setTimeout(() => (btn.textContent = 'Копировать'), 1200);
      } catch {
        const ta = document.createElement('textarea');
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        ta.remove();
        btn.textContent = 'Скопировано';
        setTimeout(() => (btn.textContent = 'Копировать'), 1200);
      }
    });
  });

});