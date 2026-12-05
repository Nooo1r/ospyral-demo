(function () {
  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) {
      return parts.pop().split(';').shift();
    }
    return '';
  }

  function resolveCsrfToken() {
    if (window.CSRF) return window.CSRF;

    const fromConfig = (window.WALLETS_CONFIG && window.WALLETS_CONFIG.csrfToken) || '';
    if (fromConfig) return fromConfig;

    const fromHidden = document.getElementById('ton-link-csrf')?.value || '';
    if (fromHidden) return fromHidden;

    const fromAnyForm = document.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';
    if (fromAnyForm) return fromAnyForm;

    const fromCookie = getCookie('csrftoken');
    if (fromCookie) return fromCookie;

    return '';
  }

  function secondsFromRetryAfter(res) {
    const h = res.headers?.get?.('Retry-After');
    const n = h ? parseInt(h, 10) : NaN;
    return Number.isFinite(n) ? n : null;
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

  function lock(el, v) {
    if (el) el.disabled = !!v;
  }

  async function handleResponse(res, { onStatus, contextText } = {}) {
    const data = await safeRead(res);
    const errText = normalizeErrorMessage(data);

    if (res.status === 403) {
      const msg = 'Операция недоступна (возможна остановка/лимиты/2FA).';
      onStatus?.(msg, true, { status: 403, data });
      return { ok: false, status: 403, data, userMessage: msg };
    }

    if (res.status === 429) {
      const retry = secondsFromRetryAfter(res);
      const msg = retry
        ? `Слишком часто. Подождите ${retry} секунд.`
        : 'Слишком часто. Подождите и попробуйте снова.';
      onStatus?.(msg, true, { status: 429, data, retry });
      return { ok: false, status: 429, data, retry, userMessage: msg };
    }

    if (res.status === 400) {
      const msg = errText || 'Неверные данные (код/адрес/сумма).';
      onStatus?.(msg, true, { status: 400, data });
      return { ok: false, status: 400, data, userMessage: msg };
    }

    if (!res.ok) {
      const msg = errText || (contextText ? `Ошибка: ${contextText}` : 'Ошибка запроса.');
      onStatus?.(msg, true, { status: res.status, data });
      return { ok: false, status: res.status, data, userMessage: msg };
    }

    return { ok: true, status: res.status, data };
  }

  async function requestJson(
    url,
    { method = 'GET', body = null, headers = {}, lockEls = [], onStatus, contextText } = {}
  ) {
    (lockEls || []).forEach(el => lock(el, true));

    try {
      const m = String(method || 'GET').toUpperCase();
      const needsCsrf = (m !== 'GET' && m !== 'HEAD' && m !== 'OPTIONS' && m !== 'TRACE');
      const csrfToken = needsCsrf ? resolveCsrfToken() : '';

      if (needsCsrf && !csrfToken) {
        const msg = 'CSRF токен не найден. Обновите страницу и попробуйте снова.';
        onStatus?.(msg, true, { status: 0, data: null });
        return { ok: false, status: 0, data: null, userMessage: msg };
      }

      const opts = {
        method: m,
        headers: {
          ...(needsCsrf ? { 'X-CSRFToken': csrfToken } : {}),
          ...headers,
        },
        credentials: 'same-origin',
      };

      if (body !== null) {
        if (typeof body === 'string') {
          opts.body = body;
        } else {
          opts.headers['Content-Type'] = opts.headers['Content-Type'] || 'application/json';
          opts.body = JSON.stringify(body);
        }
      }

      const res = await fetch(url, opts);
      return await handleResponse(res, { onStatus, contextText });
    } finally {
      (lockEls || []).forEach(el => lock(el, false));
    }
  }

  document.querySelectorAll('[data-copy]').forEach(btn => {
    btn.addEventListener('click', () => {
      const sel = btn.getAttribute('data-copy');
      const el = document.querySelector(sel);
      if (!el) return;

      navigator.clipboard.writeText(el.textContent.trim()).then(() => {
        const oldText = btn.textContent;
        btn.textContent = 'Скопировано';
        setTimeout(() => { btn.textContent = oldText || 'Скопировать'; }, 1500);
      });
    });
  });

  document.querySelectorAll('.btn-gold-plus[data-open]').forEach(btn => {
    btn.addEventListener('click', () => {
      const id = btn.getAttribute('data-open');
      const box = document.getElementById(id);
      if (box) box.hidden = !box.hidden;
    });
  });

  document.querySelectorAll('[data-wr-status]').forEach(el => {
    const s = (el.getAttribute('data-wr-status') || '').trim();
    const map = {
      PENDING_REVIEW: ['На рассмотрении', '#6b7280'],
      APPROVED: ['Одобрено', '#2563eb'],
      SENT: ['Отправлено', '#f59e0b'],
      CONFIRMED: ['Подтверждено', '#16a34a'],
      REJECTED: ['Отклонено', '#dc2626'],
      FAILED: ['Ошибка', '#b91c1c'],
      CANCELED: ['Отменено', '#374151'],
    };
    const [label, color] = map[s] || [s, '#6b7280'];

    el.textContent = label;
    el.title = s;
    el.style.display = 'inline-block';
    el.style.padding = '3px 8px';
    el.style.borderRadius = '999px';
    el.style.fontSize = '12px';
    el.style.border = '1px solid rgba(255,255,255,.12)';
    el.style.background = 'rgba(255,255,255,.06)';
    el.style.color = color;
  });

  const tonDepositAmount = document.getElementById('ton-deposit-amount');
  const tonDepositStart = document.getElementById('btn-ton-deposit-start');
  const tonDepositOpen = document.getElementById('btn-ton-deposit-open');
  const tonDepositVerify = document.getElementById('btn-ton-deposit-verify');
  const tonDepositStatus = document.getElementById('ton-deposit-status');
  const tonDepositDetails = document.getElementById('ton-deposit-details');
  const tonDepositPayTo = document.getElementById('ton-deposit-payto');
  const tonDepositAmountDisplay = document.getElementById('ton-deposit-amount-display');
  const tonDepositComment = document.getElementById('ton-deposit-comment');
  const tonDepositExpires = document.getElementById('ton-deposit-expires');
  const tonDepositLastCheck = document.getElementById('ton-deposit-last-check');

  let tonDepositIntentId = 0;
  let tonDepositCommentValue = '';
  let tonDepositVerifyCooldownUntil = 0;

  function setTonDepositStatus(text, isError = false) {
    if (!tonDepositStatus) return;
    tonDepositStatus.textContent = text || '';
    tonDepositStatus.style.color = isError ? '#ff7b7b' : '';
  }

  function setTonDepositLastCheck() {
    if (!tonDepositLastCheck) return;
    tonDepositLastCheck.textContent = 'Последняя проверка: ' + new Date().toLocaleString('ru-RU');
  }

  function resetTonDepositUi(keepStatus = false) {
    tonDepositIntentId = 0;
    tonDepositCommentValue = '';

    if (tonDepositOpen) {
      tonDepositOpen.href = '#';
      tonDepositOpen.style.display = 'none';
    }
    if (tonDepositVerify) {
      tonDepositVerify.disabled = true;
    }
    if (tonDepositDetails) {
      tonDepositDetails.hidden = true;
    }
    if (tonDepositPayTo) tonDepositPayTo.textContent = '—';
    if (tonDepositAmountDisplay) tonDepositAmountDisplay.textContent = '—';
    if (tonDepositComment) tonDepositComment.textContent = '—';
    if (tonDepositExpires) tonDepositExpires.textContent = '—';
    if (tonDepositLastCheck) tonDepositLastCheck.textContent = '';
    if (!keepStatus) setTonDepositStatus('');
  }

  tonDepositStart?.addEventListener('click', async () => {
    const amountRaw = String(tonDepositAmount?.value || '').trim().replace(',', '.');
    const amountNum = Number(amountRaw);

    if (!Number.isFinite(amountNum) || amountNum <= 0) {
      setTonDepositStatus('Укажите корректную сумму TON.', true);
      tonDepositAmount?.focus();
      return;
    }

    if (!window.TON_DEPOSIT_START_URL) {
      setTonDepositStatus('TON_DEPOSIT_START_URL не задан в шаблоне.', true);
      return;
    }

    setTonDepositStatus('Готовим пополнение TON...');

    const resp = await requestJson(window.TON_DEPOSIT_START_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ amount: amountRaw }).toString(),
      lockEls: [tonDepositStart],
      onStatus: (m, isErr) => { setTonDepositStatus(m, isErr); },
      contextText: 'TON deposit start'
    });

    if (!resp.ok || !resp.data?.ok) {
      return;
    }

    const data = resp.data;
    tonDepositIntentId = Number(data.intentId || 0);
    tonDepositCommentValue = String(data.comment || '').trim();

    if (tonDepositPayTo) tonDepositPayTo.textContent = data.payTo || '—';
    if (tonDepositAmountDisplay) tonDepositAmountDisplay.textContent = `${data.amountDisplay || amountRaw} TON`;
    if (tonDepositComment) tonDepositComment.textContent = tonDepositCommentValue || '—';
    if (tonDepositExpires) {
      tonDepositExpires.textContent = data.expiresAt
        ? new Date(data.expiresAt).toLocaleString('ru-RU')
        : '—';
    }

    if (tonDepositDetails) tonDepositDetails.hidden = false;

    if (tonDepositOpen) {
      tonDepositOpen.href = data.deepLink || '#';
      tonDepositOpen.style.display = data.deepLink ? '' : 'none';
    }

    if (tonDepositVerify) tonDepositVerify.disabled = false;

    setTonDepositStatus('Инструкция создана. Откройте кошелёк, отправьте TON с этим комментарием и затем нажмите «Проверить зачисление».');
  });

  tonDepositVerify?.addEventListener('click', async () => {
    if (!tonDepositIntentId && !tonDepositCommentValue) {
      setTonDepositStatus('Сначала создайте пополнение TON.', true);
      return;
    }

    if (!window.TON_DEPOSIT_VERIFY_URL) {
      setTonDepositStatus('TON_DEPOSIT_VERIFY_URL не задан в шаблоне.', true);
      return;
    }

    const now = Date.now();
    if (now < tonDepositVerifyCooldownUntil) {
      setTonDepositStatus('Проверка слишком частая. Подождите несколько секунд.', true);
      return;
    }
    tonDepositVerifyCooldownUntil = now + 8000;

    setTonDepositStatus('Проверяем зачисление TON...');

    const body = new URLSearchParams();
    if (tonDepositIntentId) body.set('intent_id', String(tonDepositIntentId));
    if (tonDepositCommentValue) body.set('comment', tonDepositCommentValue);

    const resp = await requestJson(window.TON_DEPOSIT_VERIFY_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: body.toString(),
      lockEls: [tonDepositVerify],
      onStatus: (m, isErr) => { setTonDepositStatus(m, isErr); },
      contextText: 'TON deposit verify'
    });

    setTonDepositLastCheck();

    if (!resp.ok) {
      return;
    }

    const data = resp.data || {};
    if (data.credited) {
      setTonDepositStatus('TON депозит зачислен на внутренний кошелёк.');
      setTimeout(() => window.location.reload(), 1200);
      return;
    }

    if (data.pending) {
      setTonDepositStatus(data.error || 'Транзакция пока не найдена. Проверьте перевод чуть позже.');
      return;
    }

    setTonDepositStatus(data.error || 'Не удалось подтвердить депозит.', true);
  });

  tonDepositOpen?.addEventListener('click', () => {
    setTonDepositStatus('После отправки TON вернитесь на страницу и нажмите «Проверить зачисление».');
  });


  const usdtDepositAmount = document.getElementById('usdt-deposit-amount');
  const usdtDepositStart = document.getElementById('btn-usdt-deposit-start');
  const usdtDepositVerify = document.getElementById('btn-usdt-deposit-verify');
  const usdtDepositStatus = document.getElementById('usdt-deposit-status');
  const usdtDepositDetails = document.getElementById('usdt-deposit-details');
  const usdtDepositPayTo = document.getElementById('usdt-deposit-payto');
  const usdtDepositAmountDisplay = document.getElementById('usdt-deposit-amount-display');
  const usdtDepositComment = document.getElementById('usdt-deposit-comment');
  const usdtDepositExpires = document.getElementById('usdt-deposit-expires');
  const usdtDepositLastCheck = document.getElementById('usdt-deposit-last-check');

  let usdtDepositIntentId = 0;
  let usdtDepositCommentValue = '';
  let usdtDepositVerifyCooldownUntil = 0;

  function setUsdtDepositStatus(text, isError = false) {
    if (!usdtDepositStatus) return;
    usdtDepositStatus.textContent = text || '';
    usdtDepositStatus.style.color = isError ? '#ff7b7b' : '';
  }

  function setUsdtDepositLastCheck() {
    if (!usdtDepositLastCheck) return;
    usdtDepositLastCheck.textContent = 'Последняя проверка: ' + new Date().toLocaleString('ru-RU');
  }

  function resetUsdtDepositUi(keepStatus = false) {
    usdtDepositIntentId = 0;
    usdtDepositCommentValue = '';

    if (usdtDepositVerify) usdtDepositVerify.disabled = true;
    if (usdtDepositDetails) usdtDepositDetails.hidden = true;
    if (usdtDepositPayTo) usdtDepositPayTo.textContent = '—';
    if (usdtDepositAmountDisplay) usdtDepositAmountDisplay.textContent = '—';
    if (usdtDepositComment) usdtDepositComment.textContent = '—';
    if (usdtDepositExpires) usdtDepositExpires.textContent = '—';
    if (usdtDepositLastCheck) usdtDepositLastCheck.textContent = '';
    if (!keepStatus) setUsdtDepositStatus('');
  }

  usdtDepositStart?.addEventListener('click', async () => {
    const amountRaw = String(usdtDepositAmount?.value || '').trim().replace(',', '.');
    const amountNum = Number(amountRaw);

    if (!Number.isFinite(amountNum) || amountNum <= 0) {
      setUsdtDepositStatus('Укажите корректную сумму USDT.', true);
      usdtDepositAmount?.focus();
      return;
    }

    if (!window.USDT_DEPOSIT_START_URL) {
      setUsdtDepositStatus('USDT_DEPOSIT_START_URL не задан в шаблоне.', true);
      return;
    }

    setUsdtDepositStatus('Готовим пополнение USDT...');

    const resp = await requestJson(window.USDT_DEPOSIT_START_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ amount: amountRaw }).toString(),
      lockEls: [usdtDepositStart],
      onStatus: (m, isErr) => { setUsdtDepositStatus(m, isErr); },
      contextText: 'USDT deposit start'
    });

    if (!resp.ok || !resp.data?.ok) {
      return;
    }

    const data = resp.data;
    usdtDepositIntentId = Number(data.intentId || data.id || 0);
    usdtDepositCommentValue = String(data.comment || '').trim();

    if (usdtDepositPayTo) usdtDepositPayTo.textContent = data.payTo || '—';
    if (usdtDepositAmountDisplay) usdtDepositAmountDisplay.textContent = `${data.amountDisplay || amountRaw} USDT`;
    if (usdtDepositComment) usdtDepositComment.textContent = usdtDepositCommentValue || '—';
    if (usdtDepositExpires) {
      usdtDepositExpires.textContent = data.expiresAt
        ? new Date(data.expiresAt).toLocaleString('ru-RU')
        : '—';
    }

    if (usdtDepositDetails) usdtDepositDetails.hidden = false;
    if (usdtDepositVerify) usdtDepositVerify.disabled = false;

    setUsdtDepositStatus('Инструкция создана. Отправьте USDT (Jetton on TON) на указанный адрес с этим комментарием, затем нажмите «Проверить зачисление».');
  });

  usdtDepositVerify?.addEventListener('click', async () => {
    if (!usdtDepositIntentId && !usdtDepositCommentValue) {
      setUsdtDepositStatus('Сначала создайте пополнение USDT.', true);
      return;
    }

    if (!window.USDT_DEPOSIT_VERIFY_URL) {
      setUsdtDepositStatus('USDT_DEPOSIT_VERIFY_URL не задан в шаблоне.', true);
      return;
    }

    const now = Date.now();
    if (now < usdtDepositVerifyCooldownUntil) {
      setUsdtDepositStatus('Проверка слишком частая. Подождите несколько секунд.', true);
      return;
    }
    usdtDepositVerifyCooldownUntil = now + 8000;

    setUsdtDepositStatus('Проверяем зачисление USDT...');

    const body = new URLSearchParams();
    if (usdtDepositIntentId) body.set('intent_id', String(usdtDepositIntentId));
    if (usdtDepositCommentValue) body.set('comment', usdtDepositCommentValue);

    const resp = await requestJson(window.USDT_DEPOSIT_VERIFY_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: body.toString(),
      lockEls: [usdtDepositVerify],
      onStatus: (m, isErr) => { setUsdtDepositStatus(m, isErr); },
      contextText: 'USDT deposit verify'
    });

    setUsdtDepositLastCheck();

    if (!resp.ok) {
      return;
    }

    const data = resp.data || {};
    if (data.credited) {
      setUsdtDepositStatus('USDT депозит зачислен на внутренний кошелёк.');
      setTimeout(() => window.location.reload(), 1200);
      return;
    }

    if (data.pending) {
      setUsdtDepositStatus(data.error || 'Транзакция пока не найдена. Проверьте перевод чуть позже.');
      return;
    }

    setUsdtDepositStatus(data.error || 'Не удалось подтвердить депозит.', true);
  });


  const wForm = document.getElementById('withdraw-form');
  const wCurrency = document.getElementById('withdraw-currency');
  const wAmount = document.getElementById('withdraw-amount');
  const wAddr = document.getElementById('withdraw-address');
  const wOtp = document.getElementById('withdraw-otp');
  const wStart = document.getElementById('btn-withdraw-2fa-start');
  const wVerify = document.getElementById('btn-withdraw-2fa-verify');
  const wSubmit = document.getElementById('btn-withdraw-submit');
  const wTimer = document.getElementById('withdraw-2fa-timer');
  const wMsg = document.getElementById('withdraw-status');
  const currentTonAddressEl = document.getElementById('current-ton-wallet-address');

  const requires2fa = !!wOtp;

  let w2faOk = false;
  let wCooldownUntil = 0;
  let wCooldownTick = null;

  function wSetStatus(text, isError = false) {
    if (!wMsg) return;
    wMsg.textContent = text || '';
    wMsg.style.color = isError ? '#ff7b7b' : '';
  }

  function normAmount(s) {
    return String(s || '').trim().replace(',', '.');
  }

  function isOtpValid(s) {
    return /^\d{6}$/.test(String(s || '').trim());
  }

  function setDisabled(el, v) {
    if (!el) return;
    el.disabled = !!v;
  }

  function getLinkedTonAddress() {
    const value = String(currentTonAddressEl?.textContent || '').trim();
    return value && value !== '—' ? value : '';
  }

  function syncWithdrawAddressPrefill() {
    if (!wAddr) return;
    if (String(wAddr.value || '').trim()) return;

    const linked = getLinkedTonAddress();
    if (linked) {
      wAddr.value = linked;
    }
  }

  function updateWithdrawButtons() {
    if (!requires2fa) return;

    const otp = String(wOtp?.value || '').trim();
    setDisabled(wVerify, !isOtpValid(otp));
    setDisabled(wSubmit, !(w2faOk || isOtpValid(otp)));
  }

  function startCooldown(seconds) {
    wCooldownUntil = Date.now() + seconds * 1000;
    setDisabled(wStart, true);

    if (wCooldownTick) clearInterval(wCooldownTick);
    wCooldownTick = setInterval(() => {
      const leftMs = wCooldownUntil - Date.now();
      const left = Math.max(0, Math.ceil(leftMs / 1000));

      if (wTimer) wTimer.textContent = left > 0 ? `Повторная отправка через ${left}с` : '';
      setDisabled(wStart, left > 0);

      if (left <= 0) {
        clearInterval(wCooldownTick);
        wCooldownTick = null;
      }
    }, 250);
  }

  wCurrency?.addEventListener('change', () => {
    syncWithdrawAddressPrefill();
  });

  wOtp?.addEventListener('input', () => {
    if (w2faOk) w2faOk = false;
    updateWithdrawButtons();
  });

  async function verifyWithdrawOtp(otp) {
    const clean = String(otp || '').trim();

    if (!isOtpValid(clean)) {
      wSetStatus('OTP должен быть из 6 цифр.', true);
      return false;
    }
    if (!window.WITHDRAW_2FA_VERIFY_URL) {
      wSetStatus('WITHDRAW_2FA_VERIFY_URL не задан в шаблоне.', true);
      return false;
    }

    const payload = new URLSearchParams({
      code: clean,
      currency: String(wCurrency?.value || '').trim(),
      to_address: String(wAddr?.value || '').trim(),
      amount: normAmount(wAmount?.value || ''),
    }).toString();

    const resp = await requestJson(window.WITHDRAW_2FA_VERIFY_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: payload,
      lockEls: [wVerify],
      onStatus: (m, isErr) => { wSetStatus(m, isErr); },
      contextText: '2FA verify',
    });

    if (!resp.ok) return false;

    const data = resp.data;
    if (!data?.ok) {
      wSetStatus('Неверный или истёкший OTP. Нажмите «Получить код» и попробуйте снова.', true);
      return false;
    }
    return true;
  }

  wStart?.addEventListener('click', async () => {
    try {
      if (!window.WITHDRAW_2FA_START_URL) {
        wSetStatus('WITHDRAW_2FA_START_URL не задан в шаблоне.', true);
        return;
      }
      if (Date.now() < wCooldownUntil) return;

      setDisabled(wStart, true);
      wSetStatus('Отправляем код на email...');

      const resp = await requestJson(window.WITHDRAW_2FA_START_URL, {
        method: 'POST',
        lockEls: [wStart],
        onStatus: (m, isErr) => { wSetStatus(m, isErr); },
        contextText: '2FA start',
      });

      if (!resp.ok) {
        updateWithdrawButtons();
        return;
      }

      const data = resp.data;
      if (!data?.ok) {
        wSetStatus('Не удалось отправить код. Попробуйте ещё раз.', true);
        return;
      }

      wSetStatus('Код отправлен. Введите OTP и нажмите «Проверить код».');
      wOtp?.focus();

      startCooldown(90);
      updateWithdrawButtons();
    } catch (e) {
      wSetStatus('Ошибка сети при отправке кода.', true);
      setDisabled(wStart, false);
    }
  });

  wVerify?.addEventListener('click', async () => {
    const otp = String(wOtp?.value || '').trim();

    try {
      wSetStatus('Проверяем OTP...');

      const ok = await verifyWithdrawOtp(otp);
      if (!ok) {
        w2faOk = false;
        updateWithdrawButtons();
        return;
      }

      w2faOk = true;
      wSetStatus('2FA подтверждена. Теперь можно отправить заявку.');
      if (wOtp) wOtp.value = '';
      updateWithdrawButtons();
    } catch (err) {
      w2faOk = false;
      wSetStatus('Ошибка сети при проверке OTP.', true);
      updateWithdrawButtons();
    }
  });

  wForm?.addEventListener('submit', async (e) => {
    syncWithdrawAddressPrefill();

    const amountRaw = normAmount(wAmount?.value);
    const amountNum = Number(amountRaw);
    const addr = String(wAddr?.value || '').trim();
    const otp = String(wOtp?.value || '').trim();

    if (!Number.isFinite(amountNum) || amountNum <= 0) {
      e.preventDefault();
      wSetStatus('Укажите сумму больше 0.', true);
      wAmount?.focus();
      return;
    }
    if (!addr) {
      e.preventDefault();
      wSetStatus('Укажите адрес получателя.', true);
      wAddr?.focus();
      return;
    }

    if (requires2fa) {
      if (!w2faOk && !otp) {
        e.preventDefault();
        wSetStatus('Сначала нажмите «Получить код», затем введите OTP и нажмите «Проверить код».', true);
        return;
      }
      if (otp && !isOtpValid(otp)) {
        e.preventDefault();
        wSetStatus('OTP должен быть из 6 цифр.', true);
        wOtp?.focus();
        return;
      }

      if (!w2faOk && otp && window.WITHDRAW_2FA_VERIFY_URL) {
        e.preventDefault();
        try {
          wSetStatus('Проверяем OTP...');

          const ok = await verifyWithdrawOtp(otp);
          if (!ok) {
            w2faOk = false;
            updateWithdrawButtons();
            return;
          }

          w2faOk = true;
          wSetStatus('2FA подтверждена. Отправляем заявку...');
          if (wOtp) wOtp.value = '';
          updateWithdrawButtons();

          setDisabled(wSubmit, true);
          setDisabled(wStart, true);
          setDisabled(wVerify, true);

          wForm.submit();
          return;
        } catch (err) {
          w2faOk = false;
          wSetStatus('Ошибка сети при проверке OTP.', true);
          updateWithdrawButtons();
          return;
        }
      }
    }

    wSetStatus('Отправляем заявку...');
  });

  syncWithdrawAddressPrefill();
  updateWithdrawButtons();
})();