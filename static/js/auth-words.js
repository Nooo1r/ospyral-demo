document.addEventListener('DOMContentLoaded', () => {
  const grid = document.getElementById('wordsGrid');
  const hidden = document.getElementById('words_joined');
  if (!grid || !hidden) return;

  const inputs = Array.from(grid.querySelectorAll('.word-input'));

  const normalize = (s) =>
    (s || '')
      .trim()
      .toLowerCase()
      .replace(/[^a-zа-яё0-9_-]/gi, '');

  const syncHidden = () => {
    const words = inputs.map(i => normalize(i.value)).filter(Boolean);
    hidden.value = words.join(' ');
  };

  // авто-переход по Enter
  inputs.forEach((inp, idx) => {
    inp.addEventListener('input', syncHidden);

    inp.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        inputs[Math.min(idx + 1, inputs.length - 1)].focus();
      }
    });

    // вставка всех 12 слов в любое поле (обычно в первое)
    inp.addEventListener('paste', (e) => {
      const txt = (e.clipboardData || window.clipboardData).getData('text') || '';
      const parts = txt
        .trim()
        .split(/[\s,;]+/g)
        .map(normalize)
        .filter(Boolean);

      if (parts.length <= 1) return;

      e.preventDefault();
      for (let i = 0; i < inputs.length; i++) {
        inputs[i].value = parts[i] || '';
      }
      syncHidden();
      inputs[Math.min(parts.length, inputs.length) - 1].focus();
    });
  });

  // финальная синхронизация на сабмите
  const form = grid.closest('form');
  if (form) {
    form.addEventListener('submit', () => {
      syncHidden();
      // простая валидация: не даём отправить если не 12 слов
      const count = inputs.map(i => normalize(i.value)).filter(Boolean).length;
      if (count !== 12) {
        form.querySelector('.auth-note')?.scrollIntoView({behavior:'smooth', block:'center'});
        // можно заменить на toast, если хочешь
        alert('Нужно ввести ровно 12 слов.');
        event.preventDefault();
      }
    });
  }

  // фокус в первое поле
  inputs[0]?.focus();
});
