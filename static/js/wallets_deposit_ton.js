(function () {
  const common = window.WalletsCommon;
  if (!common) return;

  const { requestJson } = common;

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

  if (!tonDepositStart && !tonDepositVerify) return;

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
})();