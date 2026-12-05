(function () {
  const cfg = window.WALLETS_CONFIG || {};

  const openBtn = document.getElementById('btn-tonconnect-open');
  const unlinkBtn = document.getElementById('btn-tonconnect-unlink');
  const statusEl = document.getElementById('tonconnect-status');

  if (!openBtn && !unlinkBtn && !statusEl) return;

  function setStatus(text, isError = false) {
    if (!statusEl) return;
    statusEl.textContent = text || '';
    statusEl.style.color = isError ? '#ff7b7b' : '';
  }

  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return '';
  }

  function resolveCsrfToken() {
    if (window.CSRF) return window.CSRF;
    if (cfg.csrfToken) return cfg.csrfToken;

    const hidden = document.getElementById('ton-link-csrf')?.value || '';
    if (hidden) return hidden;

    const formToken = document.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';
    if (formToken) return formToken;

    return getCookie('csrftoken') || '';
  }

  async function readResponse(res) {
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) {
      try {
        return await res.json();
      } catch {
        return null;
      }
    }
    try {
      return await res.text();
    } catch {
      return null;
    }
  }

  async function postJson(url, body, lockEls = []) {
    lockEls.forEach(el => { if (el) el.disabled = true; });

    try {
      const csrfToken = resolveCsrfToken();
      const res = await fetch(url, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken,
        },
        body: JSON.stringify(body || {}),
      });

      const data = await readResponse(res);
      return { ok: res.ok, status: res.status, data };
    } finally {
      lockEls.forEach(el => { if (el) el.disabled = false; });
    }
  }

  if (!window.TON_CONNECT_UI || !window.TON_CONNECT_UI.TonConnectUI) {
    setStatus('TON Connect UI не загрузился.', true);
    return;
  }

  if (!cfg.tonConnectManifestUrl || !cfg.tonConnectPayloadUrl || !cfg.tonConnectVerifyUrl) {
    setStatus('TON Connect URLs не заданы в шаблоне.', true);
    return;
  }

  const tonConnectUI = new window.TON_CONNECT_UI.TonConnectUI({
    manifestUrl: cfg.tonConnectManifestUrl,
  });

  tonConnectUI.uiOptions = {
    language: 'ru',
  };

  window.OSPYRAL_TON_CONNECT_UI = tonConnectUI;

  let verifyInFlight = false;

  async function prepareTonProof() {
    tonConnectUI.setConnectRequestParameters({ state: 'loading' });
    setStatus('Готовим TON Connect...');

    const resp = await postJson(cfg.tonConnectPayloadUrl, {}, [openBtn]);
    if (!resp.ok || !resp.data?.ok || !resp.data?.payload) {
      tonConnectUI.setConnectRequestParameters(null);
      setStatus(
        resp.data?.error || 'Не удалось подготовить TON Connect payload.',
        true
      );
      return false;
    }

    tonConnectUI.setConnectRequestParameters({
      state: 'ready',
      value: {
        tonProof: resp.data.payload,
      },
    });

    return true;
  }

  openBtn?.addEventListener('click', async () => {
    try {
      const ok = await prepareTonProof();
      if (!ok) return;

      await tonConnectUI.openModal();
    } catch (e) {
      tonConnectUI.setConnectRequestParameters(null);
      setStatus('Не удалось открыть TON Connect: ' + (e?.message || e), true);
    }
  });

  unlinkBtn?.addEventListener('click', async () => {
    if (!cfg.tonConnectUnlinkUrl) {
      setStatus('URL отвязки TON-кошелька не задан.', true);
      return;
    }

    const resp = await postJson(cfg.tonConnectUnlinkUrl, {}, [unlinkBtn]);
    if (!resp.ok || !resp.data?.ok) {
      setStatus(resp.data?.error || 'Не удалось отвязать TON-адрес.', true);
      return;
    }

    try {
      if (tonConnectUI.connected) {
        await tonConnectUI.disconnect();
      }
    } catch (_) {}

    window.location.reload();
  });

  tonConnectUI.onStatusChange(
    async (wallet) => {
      if (!wallet) {
        setStatus('TON Connect не активен.');
        return;
      }

      const tonProofItem = wallet.connectItems?.tonProof;
      if (!tonProofItem || !('proof' in tonProofItem)) {
        setStatus('TON Connect сессия активна.');
        return;
      }

      if (verifyInFlight) return;
      verifyInFlight = true;

      try {
        setStatus('Проверяем ton_proof на сервере...');

        const account = wallet.account || {};

        const payload = {
          address: account.address || '',
          network: account.chain || '',
          publicKey: account.publicKey || '',
          walletStateInit: account.walletStateInit || account.stateInit || '',
          proof: tonProofItem.proof,
        };

        const resp = await postJson(cfg.tonConnectVerifyUrl, payload);
        if (!resp.ok || !resp.data?.ok) {
          setStatus(resp.data?.error || 'TON Connect proof не прошёл проверку.', true);

          try {
            await tonConnectUI.disconnect();
          } catch (_) {}

          return;
        }

        const address = resp.data.address || payload.address || '';
        setStatus('TON-кошелёк подключён: ' + address);

        const addrEl = document.getElementById('current-ton-wallet-address');
        if (addrEl) addrEl.textContent = address;

        const stateEl = document.getElementById('current-ton-wallet-state');
        if (stateEl) stateEl.textContent = 'Адрес подтверждён через TON Connect';

        setTimeout(() => window.location.reload(), 1200);
      } finally {
        verifyInFlight = false;
      }
    },
    (err) => {
      setStatus('TON Connect ошибка: ' + (err?.message || err), true);
    }
  );
})();

