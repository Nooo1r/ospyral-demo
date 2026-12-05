(function () {
  const cfg = window.OSP_TOPUP_CONFIG || {};

  const amountInput = document.getElementById('amount');
  const startBtn = document.getElementById('btn-start-osp-topup');
  const verifyBtn = document.getElementById('btn-verify-osp-topup');
  const openWalletBtn = document.getElementById('btn-open-osp-wallet');

  const intentCard = document.getElementById('osp-intent-card');
  const payCurrencyEl = document.getElementById('osp-pay-currency');
  const payAmountEl = document.getElementById('osp-pay-amount');
  const payToEl = document.getElementById('osp-pay-to');
  const commentEl = document.getElementById('osp-comment');
  const expiresEl = document.getElementById('osp-expires');
  const targetAmountEl = document.getElementById('osp-target-amount');
  const statusEl = document.getElementById('osp-topup-status');
  const lastCheckEl = document.getElementById('osp-topup-last-check');

  let currentIntentId = 0;
  let currentComment = '';
  let currentPayCurrency = '';
  let verifyCooldownUntil = 0;

  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return '';
  }

  function resolveCsrfToken() {
    if (cfg.csrfToken) return cfg.csrfToken;
    const formToken = document.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';
    if (formToken) return formToken;
    return getCookie('csrftoken') || '';
  }

  async function safeRead(res) {
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) {
      try { return await res.json(); } catch { return null; }
    }
    try { return await res.text(); } catch { return null; }
  }

  function normalizeErrorMessage(data) {
    if (!data) return null;
    return data.error || data.detail || data.message || null;
  }

  function setStatus(text, isError = false) {
    if (!statusEl) return;
    statusEl.textContent = text || '';
    statusEl.style.color = isError ? '#ff7b7b' : '';
  }

  function setLastCheck() {
    if (!lastCheckEl) return;
    lastCheckEl.textContent = 'Последняя проверка: ' + new Date().toLocaleString('ru-RU');
  }

  function clampAmountInput() {
    if (!amountInput || !amountInput.value) return;

    const raw = String(amountInput.value).replace(',', '.');
    const [a, b = ''] = raw.split('.');
    const merged = [a, b.slice(0, 2)].filter(Boolean).join('.');

    let num = Number(merged || '0');
    if (!Number.isFinite(num)) num = 0;

    num = Math.max(1, Math.min(10000, num));

    if (raw.includes('.')) {
      amountInput.value = num.toFixed(Math.min(2, b.length));
    } else {
      amountInput.value = String(Math.floor(num));
    }
  }

  function buildTonDeepLink(payTo, amountNano, comment) {
    const addr = String(payTo || '').trim();
    const amount = String(amountNano || '').trim();
    const text = encodeURIComponent(String(comment || '').trim());
    if (!addr || !amount) return '';
    return `ton://transfer/${addr}?amount=${amount}&text=${text}`;
  }

  function lock(el, value) {
    if (el) el.disabled = !!value;
  }

  async function requestJson(url, { method = 'GET', body = null, headers = {}, lockEls = [] } = {}) {
    lockEls.forEach(el => lock(el, true));
    try {
      const csrfToken = resolveCsrfToken();
      const upperMethod = String(method || 'GET').toUpperCase();

      const res = await fetch(url, {
        method: upperMethod,
        credentials: 'same-origin',
        headers: {
          ...(upperMethod === 'GET' ? {} : { 'X-CSRFToken': csrfToken }),
          ...headers,
        },
        body,
      });

      const data = await safeRead(res);
      return { ok: res.ok, status: res.status, data };
    } finally {
      lockEls.forEach(el => lock(el, false));
    }
  }

  function resetIntentUi(keepStatus = false) {
    currentIntentId = 0;
    currentComment = '';
    currentPayCurrency = '';

    if (intentCard) intentCard.hidden = true;
    if (payCurrencyEl) payCurrencyEl.textContent = '—';
    if (payAmountEl) payAmountEl.textContent = '—';
    if (payToEl) payToEl.textContent = '—';
    if (commentEl) commentEl.textContent = '—';
    if (expiresEl) expiresEl.textContent = '—';
    if (targetAmountEl) targetAmountEl.textContent = '—';
    if (lastCheckEl) lastCheckEl.textContent = '';

    if (openWalletBtn) {
      openWalletBtn.href = '#';
      openWalletBtn.style.display = 'none';
    }

    if (verifyBtn) verifyBtn.disabled = true;
    if (!keepStatus) setStatus('');
  }

  document.querySelectorAll('[data-set-amount]').forEach(btn => {
    btn.addEventListener('click', () => {
      if (!amountInput) return;
      amountInput.value = String(btn.getAttribute('data-set-amount') || '');
      amountInput.dispatchEvent(new Event('input', { bubbles: true }));
    });
  });

  amountInput?.addEventListener('input', clampAmountInput);

  document.querySelectorAll('.btn.copy[data-copy]').forEach(btn => {
    btn.addEventListener('click', () => {
      const el = document.querySelector(btn.dataset.copy);
      if (!el) return;

      navigator.clipboard.writeText(el.textContent.trim()).then(() => {
        const oldText = btn.textContent;
        btn.textContent = 'Скопировано';
        setTimeout(() => { btn.textContent = oldText || 'Скопировать'; }, 1500);
      });
    });
  });

  startBtn?.addEventListener('click', async () => {
    const amountRaw = String(amountInput?.value || '').trim().replace(',', '.');
    const payCurrency = document.querySelector('input[name="pay_currency"]:checked')?.value || 'TON';

    const amountNum = Number(amountRaw);
    if (!Number.isFinite(amountNum) || amountNum < 1 || amountNum > 10000) {
      setStatus('Укажите корректную сумму OSP от 1 до 10000.', true);
      amountInput?.focus();
      return;
    }

    if (!cfg.startUrl) {
      setStatus('URL создания OSP-инструкции не задан.', true);
      return;
    }

    setStatus('Готовим инструкцию для покупки OSP...');
    resetIntentUi(true);

    const body = new URLSearchParams({
      amount: amountRaw,
      pay_currency: payCurrency,
    }).toString();

    const resp = await requestJson(cfg.startUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body,
      lockEls: [startBtn],
    });

    if (!resp.ok || !resp.data?.ok) {
      setStatus(normalizeErrorMessage(resp.data) || 'Не удалось создать инструкцию.', true);
      return;
    }

    const data = resp.data;

    currentIntentId = Number(data.intentId || 0);
    currentComment = String(data.comment || '').trim();
    currentPayCurrency = String(data.payCurrency || '').trim();

    if (intentCard) intentCard.hidden = false;
    if (targetAmountEl) targetAmountEl.textContent = `${data.ospAmount || amountRaw} OSP`;
    if (payCurrencyEl) payCurrencyEl.textContent = currentPayCurrency || '—';
    if (payAmountEl) payAmountEl.textContent = data.amountDisplay
      ? `${data.amountDisplay} ${currentPayCurrency}`
      : '—';
    if (payToEl) payToEl.textContent = data.payTo || '—';
    if (commentEl) commentEl.textContent = currentComment || '—';
    if (expiresEl) {
      expiresEl.textContent = data.expiresAt
        ? new Date(data.expiresAt).toLocaleString('ru-RU')
        : '—';
    }

    if (verifyBtn) verifyBtn.disabled = false;

    if (openWalletBtn) {
      if (currentPayCurrency === 'TON' && data.amountNano) {
        openWalletBtn.href = buildTonDeepLink(data.payTo, data.amountNano, data.comment);
        openWalletBtn.style.display = '';
      } else {
        openWalletBtn.href = '#';
        openWalletBtn.style.display = 'none';
      }
    }

    if (currentPayCurrency === 'TON') {
      setStatus('Инструкция создана. Для TON можно открыть кошелёк кнопкой ниже или отправить платёж вручную с точным комментарием.');
    } else {
      setStatus('Инструкция создана. Отправьте USDT (Jetton on TON) с точным комментарием, затем нажмите «Проверить оплату».');
    }
  });

  openWalletBtn?.addEventListener('click', () => {
    if (currentPayCurrency === 'TON') {
      setStatus('После отправки TON вернитесь на страницу и нажмите «Проверить оплату».');
    }
  });

  verifyBtn?.addEventListener('click', async () => {
    if (!currentIntentId) {
      setStatus('Сначала создайте инструкцию.', true);
      return;
    }

    if (!cfg.verifyUrl) {
      setStatus('URL проверки OSP-платежа не задан.', true);
      return;
    }

    const now = Date.now();
    if (now < verifyCooldownUntil) {
      setStatus('Проверка слишком частая. Подождите несколько секунд.', true);
      return;
    }
    verifyCooldownUntil = now + 8000;

    setStatus('Проверяем внешний платёж и зачисление OSP...');

    const body = new URLSearchParams({
      intent_id: String(currentIntentId),
    }).toString();

    const resp = await requestJson(cfg.verifyUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body,
      lockEls: [verifyBtn],
    });

    setLastCheck();

    if (!resp.ok) {
      setStatus(normalizeErrorMessage(resp.data) || 'Не удалось проверить оплату.', true);
      return;
    }

    const data = resp.data || {};
    if (data.credited) {
      setStatus(`OSP успешно зачислены: ${data.ospAmount || '—'} OSP.`);
      setTimeout(() => {
        window.location.href = cfg.walletsUrl || '/wallets/';
      }, 1200);
      return;
    }

    if (data.pending) {
      setStatus('Платёж пока не найден. Проверьте перевод чуть позже.');
      return;
    }

    setStatus(normalizeErrorMessage(data) || 'Не удалось подтвердить оплату.', true);
  });
})();