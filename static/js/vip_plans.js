document.addEventListener('DOMContentLoaded', () => {
  const formatPrice = (micros, currency) => {
    const value = BigInt(micros || '0');
    const whole = value / 1000000n;
    const frac = (value % 1000000n).toString().padStart(6, '0').slice(0, 2);
    return `${whole}.${frac} ${currency || 'OSP'}`;
  };

  document.querySelectorAll('.price[data-micros]').forEach((el) => {
    el.textContent = formatPrice(el.dataset.micros, el.dataset.currency);
  });

  const modal = document.getElementById('store-confirm-modal');
  const modalTitle = document.getElementById('store-confirm-title');
  const modalSubtitle = document.getElementById('store-confirm-subtitle');
  const modalPrice = document.getElementById('store-confirm-price');
  const modalWarning = document.getElementById('store-confirm-warning');
  const submitBtn = document.getElementById('store-confirm-submit');

  const form = document.getElementById('store-confirm-form');
  const overwriteInput = document.getElementById('store-confirm-overwrite');

  if (!modal || !form || !submitBtn) {
    return;
  }

  let currentAction = '';
  let requiresOverwrite = false;

  const openModal = (button) => {
    currentAction = button.dataset.action || '';
    requiresOverwrite = button.dataset.requiresOverwrite === '1';

    modalTitle.textContent = button.dataset.title || 'Покупка';
    modalSubtitle.textContent = button.dataset.subtitle || '';
    modalPrice.dataset.micros = button.dataset.priceMicros || '0';
    modalPrice.dataset.currency = button.dataset.currency || 'OSP';
    modalPrice.textContent = formatPrice(modalPrice.dataset.micros, modalPrice.dataset.currency);

    modalWarning.textContent = button.dataset.warning || 'Подтверди покупку.';
    submitBtn.textContent = button.dataset.confirmLabel || 'Подтвердить';

    overwriteInput.value = requiresOverwrite ? '1' : '0';
    form.setAttribute('action', currentAction);

    modal.hidden = false;
    modal.setAttribute('aria-hidden', 'false');
    document.body.classList.add('modal-open');
  };

  const closeModal = () => {
    modal.hidden = true;
    modal.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('modal-open');

    currentAction = '';
    requiresOverwrite = false;
    overwriteInput.value = '0';
    form.setAttribute('action', '');
  };

  document.querySelectorAll('.js-open-store-modal').forEach((button) => {
    button.addEventListener('click', () => openModal(button));
  });

  document.querySelectorAll('[data-store-modal-close]').forEach((btn) => {
    btn.addEventListener('click', closeModal);
  });

  submitBtn.addEventListener('click', () => {
    if (!currentAction) {
      closeModal();
      return;
    }
    form.submit();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !modal.hidden) {
      closeModal();
    }
  });
});