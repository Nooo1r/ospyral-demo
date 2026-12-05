(function () {
  const common = window.WalletsCommon;
  if (!common) return;

  const { requestJson } = common;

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

  if (!usdtDepositStart && !usdtDepositVerify) return;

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
})();