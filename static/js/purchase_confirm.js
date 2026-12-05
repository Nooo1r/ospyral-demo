(function () {
  const agree = document.querySelector('input[name="agree"]');
  const submit = document.getElementById('confirmSubmit');
  const form = document.getElementById('purchaseForm');

  const root = document.getElementById('purchaseConfirm');
  const payCurrency = document.getElementById('payCurrency');
  const quoteComment = document.getElementById('quoteComment');

  const payUSDT = document.getElementById('payUSDT');
  const payTON = document.getElementById('payTON');

  const tonQuoteWrap = document.getElementById('tonQuoteWrap');
  const btnQuote = document.getElementById('btn-ton-quote');
  const quoteBox = document.getElementById('ton-quote-box');
  const tonAmount = document.getElementById('ton-amount');
  const tonExp = document.getElementById('ton-exp');
  const payMsg = document.getElementById('pay-msg');

  const preNote = document.getElementById('purchasePreNote');
  const errBox = document.getElementById('purchaseError');
  const errText = document.getElementById('purchaseErrorText');

  const result = document.getElementById('purchaseResult');
  const rOrderNo = document.getElementById('rOrderNo');
  const rPaymentRef = document.getElementById('rPaymentRef');

  const rEscrowWrap = document.getElementById('rEscrowWrap');
  const rEscrowStatus = document.getElementById('rEscrowStatus');
  const rAutoRelease = document.getElementById('rAutoRelease');

  const rChainWrap = document.getElementById('rChainWrap');
  const rExternalOrder = document.getElementById('rExternalOrder');

  const rDepositTxRow = document.getElementById('rDepositTxRow');
  const rDepositTx = document.getElementById('rDepositTx');

  const rReleaseTxRow = document.getElementById('rReleaseTxRow');
  const rReleaseTx = document.getElementById('rReleaseTx');

  const rRefundTxRow = document.getElementById('rRefundTxRow');
  const rRefundTx = document.getElementById('rRefundTx');

  const rGoOrder = document.getElementById('rGoOrder');

  let quoteExpiresAtMs = null;

  function getCSRFToken() {
    const name = "csrftoken=";
    const parts = document.cookie.split(";").map(s => s.trim());
    for (const p of parts) {
      if (p.startsWith(name)) return p.slice(name.length);
    }
    return "";
  }

  function setMsg(text, kind) {
    if (!payMsg) return;
    payMsg.textContent = text || "";
    payMsg.classList.remove("error", "ok");
    if (kind) payMsg.classList.add(kind);
  }

  function showError(message) {
    if (!errBox || !errText) {
      setMsg(message || "Ошибка", "error");
      return;
    }
    errText.textContent = message || "Ошибка";
    errBox.style.display = "block";
  }

  function hideError() {
    if (errBox) errBox.style.display = "none";
    if (errText) errText.textContent = "";
  }

  function fmtDate(iso) {
    try {
      return new Date(iso).toLocaleString();
    } catch {
      return iso;
    }
  }

  function isTonSelected() {
    return (payCurrency && payCurrency.value === "TON");
  }

  function hasValidTonQuote() {
    if (!isTonSelected()) return true;
    if (!quoteComment || !quoteComment.value) return false;
    if (!quoteExpiresAtMs) return false;
    return Date.now() < quoteExpiresAtMs;
  }

  function syncSubmitState() {
    if (!submit) return;
    const okAgree = agree ? agree.checked : true;
    const okQuote = hasValidTonQuote();
    const busy = submit.dataset && submit.dataset.busy === "1";
    submit.disabled = busy || !(okAgree && okQuote);
  }

  function setBusy(isBusy) {
    if (!submit) return;
    submit.dataset.busy = isBusy ? "1" : "0";
    submit.disabled = !!isBusy;
  }

  function setActive(btn, active) {
    if (!btn) return;
    btn.classList.toggle("active", !!active);
  }

  async function postJSON(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": getCSRFToken(),
      },
      credentials: "same-origin",
      body: JSON.stringify(body || {}),
    });
    const data = await res.json().catch(() => ({}));
    return { res, data };
  }

  async function requestTonQuote() {
    if (!btnQuote) return;
    const kind = btnQuote.dataset.kind;
    const productId = btnQuote.dataset.productId;

    hideError();
    setMsg("", null);
    quoteBox && (quoteBox.style.display = "none");

    const url = `/api/quote/ton/${kind}/${productId}/`;
    const { res, data } = await postJSON(url, {});

    if (!res.ok || !data.ok) {
      setMsg(data.error || "Не удалось получить котировку TON", "error");
      if (quoteComment) quoteComment.value = "";
      quoteExpiresAtMs = null;
      syncSubmitState();
      return;
    }

    if (quoteComment) quoteComment.value = data.comment;
    quoteExpiresAtMs = new Date(data.expires_at).getTime();

    if (tonAmount) tonAmount.textContent = data.amount_ton;
    if (tonExp) tonExp.textContent = fmtDate(data.expires_at);
    if (quoteBox) quoteBox.style.display = "block";

    setMsg("Котировка получена. Нажмите «Подтвердить».", "ok");
    syncSubmitState();
  }

  function renderPurchaseResult(payload) {
    if (!result) return;

    if (form) form.style.display = "none";
    if (preNote) preNote.style.display = "none";
    hideError();
    setMsg("", null);

    result.style.display = "block";

    if (rOrderNo) rOrderNo.textContent = payload.public_order_no || "—";
    if (rPaymentRef) rPaymentRef.textContent = payload.payment_ref || "—";

    if (payload.escrow && rEscrowWrap) {
      rEscrowWrap.style.display = "block";
      if (rEscrowStatus) rEscrowStatus.textContent = payload.escrow.status || "—";
      if (rAutoRelease) rAutoRelease.textContent = payload.escrow.auto_release_at
        ? fmtDate(payload.escrow.auto_release_at)
        : "—";
    } else if (rEscrowWrap) {
      rEscrowWrap.style.display = "none";
    }

    const hasChain =
      !!payload.external_order_id ||
      !!payload.deposit_tx ||
      !!payload.release_tx ||
      !!payload.refund_tx;

    if (rChainWrap) rChainWrap.style.display = hasChain ? "block" : "none";
    if (rExternalOrder) rExternalOrder.textContent = payload.external_order_id || "—";

    if (rDepositTxRow) rDepositTxRow.style.display = payload.deposit_tx ? "flex" : "none";
    if (rDepositTx) rDepositTx.textContent = payload.deposit_tx || "—";

    if (rReleaseTxRow) rReleaseTxRow.style.display = payload.release_tx ? "flex" : "none";
    if (rReleaseTx) rReleaseTx.textContent = payload.release_tx || "—";

    if (rRefundTxRow) rRefundTxRow.style.display = payload.refund_tx ? "flex" : "none";
    if (rRefundTx) rRefundTx.textContent = payload.refund_tx || "—";

    if (rGoOrder) {
      rGoOrder.style.display = payload.order_id ? "inline-flex" : "none";
      rGoOrder.href = payload.order_id ? `/orders/${payload.order_id}/` : "#";
    }
  }

  async function onSubmitPurchase(e) {
    e.preventDefault();
    if (!root) return;

    hideError();

    const okAgree = agree ? agree.checked : true;
    if (!okAgree) {
      showError("Подтвердите согласие с правилами.");
      return;
    }
    if (!hasValidTonQuote()) {
      showError("Для оплаты в TON сначала зафиксируйте котировку («Рассчитать в TON»).");
      return;
    }

    const kind = root.dataset.kind;
    const productId = root.dataset.productId;

    if (!kind || !productId) {
      showError("Не удалось определить продукт для покупки.");
      return;
    }

    setBusy(true);

    const url = `/api/purchase/${kind}/${productId}/`;
    const body = {
      currency: payCurrency ? payCurrency.value : null,
      quote_comment: quoteComment ? quoteComment.value : "",
    };

    try {
      const { res, data } = await postJSON(url, body);

      if (!res.ok || !data.ok) {
        showError(data.error || "Покупка не выполнена.");
        setBusy(false);
        syncSubmitState();
        return;
      }

      renderPurchaseResult(data);
      setBusy(false);
    } catch (err) {
      showError("Сеть/сервер недоступны. Попробуйте ещё раз.");
      setBusy(false);
      syncSubmitState();
    }
  }

  if (agree) {
    agree.addEventListener("change", syncSubmitState);
  }

  if (payUSDT && payTON && tonQuoteWrap && payCurrency) {
    payUSDT.addEventListener("click", () => {
      payCurrency.value = "USDT";
      setActive(payUSDT, true);
      setActive(payTON, false);
      tonQuoteWrap.style.display = "none";
      setMsg("", null);
      hideError();
      if (quoteComment) quoteComment.value = "";
      quoteExpiresAtMs = null;
      syncSubmitState();
    });

    payTON.addEventListener("click", () => {
      payCurrency.value = "TON";
      setActive(payUSDT, false);
      setActive(payTON, true);
      tonQuoteWrap.style.display = "block";
      hideError();
      setMsg("Нажмите «Рассчитать в TON», чтобы зафиксировать сумму.", null);
      syncSubmitState();
    });
  }

  if (btnQuote) {
    btnQuote.addEventListener("click", requestTonQuote);
  }

  if (payCurrency && payCurrency.value === "USDT" && payUSDT && payTON && tonQuoteWrap) {
    setActive(payUSDT, true);
    setActive(payTON, false);
    tonQuoteWrap.style.display = "none";
  }

  if (form) {
    form.addEventListener("submit", onSubmitPurchase);
  }

  syncSubmitState();
})();