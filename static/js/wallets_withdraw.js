(function () {
  const common = window.WalletsCommon;
  if (!common) return;

  const { requestJson } = common;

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

  if (!wForm && !wStart && !wVerify) return;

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