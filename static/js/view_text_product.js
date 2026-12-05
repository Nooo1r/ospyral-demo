(function () {
  (function () {
    const el = document.querySelector('.vp-stars');
    if (!el) return;
    const score = parseFloat(el.dataset.score || '0');
    const full = '★'.repeat(Math.floor(score));
    const half = (score % 1 >= 0.5) ? '☆' : '';
    const rest = '☆'.repeat(5 - Math.ceil(score));
    el.textContent = full + half + rest;
  })();

  (function () {
    const bar = document.getElementById('vpProgress');
    if (!bar) return;
    function update() {
      const scrollTop = window.scrollY || document.documentElement.scrollTop;
      const docH = document.documentElement.scrollHeight - window.innerHeight;
      const p = docH > 0 ? (scrollTop / docH) * 100 : 0;
      bar.style.width = p + '%';
    }
    update();
    window.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
  })();

  const root = document.getElementById('vpRoot');

  const PREPARE_URL = root?.dataset?.prepareUrl || null;
  const CONFIRM_URL = root?.dataset?.confirmUrl || null;
  const ESCROW_ADDRESS = root?.dataset?.escrowAddress || null;

  (function () {
    const btns = [document.getElementById('buyBtnUSDT'), document.getElementById('buyBtnUSDTm')].filter(Boolean);
    if (btns.length === 0) return;

    btns.forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          const productId = Number(btn.dataset.productId || '0');
          if (!productId) return;

          if (!window.ethereum) {
            alert('Нужен кошелёк (MetaMask)');
            return;
          }

          const provider = new ethers.BrowserProvider(window.ethereum);
          const signer = await provider.getSigner();

          const form = new FormData();
          form.append('kind', 'text');
          form.append('id', productId);
          const prepResp = await fetch(PREPARE_URL, {
            method: 'POST',
            body: form,
            credentials: 'include',
            headers: { 'X-CSRFToken': window.CSRF },
          });
          if (!prepResp.ok) throw new Error('prepare failed');
          const prep = await prepResp.json();

          const net = await provider.getNetwork();
          if (Number(net.chainId) !== Number(prep.chainId)) {
            alert('Переключите сеть в кошельке (chainId: ' + prep.chainId + ')');
            return;
          }

          const erc20Abi = [
            'function allowance(address owner, address spender) view returns (uint256)',
            'function approve(address spender, uint256 amount) returns (bool)',
          ];
          const owner = await signer.getAddress();
          const erc20 = new ethers.Contract(prep.tokenAddress, erc20Abi, signer);
          const amount = BigInt(prep.amountBaseUnits);
          const allowance = await erc20.allowance(owner, prep.escrowAddress);
          if (allowance < amount) {
            const txA = await erc20.approve(prep.escrowAddress, amount);
            await txA.wait();
          }

          const escrowAbi = ['function createOrder(bytes32 orderId, address token, uint256 amount) payable'];
          const escrow = new ethers.Contract(prep.escrowAddress, escrowAbi, signer);
          const tx = await escrow.createOrder(prep.orderId, prep.tokenAddress, amount);
          const rc = await tx.wait();

          const form2 = new FormData();
          form2.append('kind', 'text');
          form2.append('id', productId);
          form2.append('orderId', prep.orderId);
          form2.append('txHash', rc.hash);
          await fetch(CONFIRM_URL, {
            method: 'POST',
            body: form2,
            credentials: 'include',
            headers: { 'X-CSRFToken': window.CSRF },
          });

          alert('Платёж отправлен. Статус обновится после подтверждения сети.');
          window.location.reload();
        } catch (err) {
          console.error(err);
          alert('Ошибка покупки: ' + (err?.message || err));
        }
      });
    });
  })();

  (function () {
    const btn = document.getElementById('releaseBtnText');
    if (!btn) return;
    btn.addEventListener('click', async () => {
      try {
        const orderId = btn.dataset.orderid;
        const productId = Number(btn.dataset.productId || '0');
        if (!orderId || !productId) return;

        if (!window.ethereum) {
          alert('Нужен кошелёк (MetaMask)');
          return;
        }
        const provider = new ethers.BrowserProvider(window.ethereum);
        const signer = await provider.getSigner();

        const escrowAbi = ['function release(bytes32 orderId) public'];
        const escrow = new ethers.Contract(ESCROW_ADDRESS, escrowAbi, signer);
        const tx = await escrow.release(orderId);
        const rc = await tx.wait();

        const f = new FormData();
        f.append('kind', 'text');
        f.append('id', String(productId));
        f.append('orderId', orderId);
        f.append('txHash', rc.hash);

        await fetch(CONFIRM_URL, {
          method: 'POST',
          body: f,
          credentials: 'include',
          headers: { 'X-CSRFToken': window.CSRF },
        });

        alert('Релиз отправлен, статус обновится после подтверждения сети.');
        window.location.reload();
      } catch (err) {
        console.error(err);
        alert('Ошибка релиза: ' + (err?.message || err));
      }
    });
  })();

  document.addEventListener("DOMContentLoaded", () => {
    const hiddenContent = document.getElementById("tp-hidden-content");
    if (!hiddenContent) return;

    const hiddenMeta = document.getElementById("tp-hidden-pages-meta");

    const PAGEBREAK_TOKEN = "---PAGEBREAK---";
    const SPLIT_RE = new RegExp(`\\s*${PAGEBREAK_TOKEN}\\s*`, "g");

    let pages = String(hiddenContent.value || "").split(SPLIT_RE);
    if (!pages.length) pages = [""];

    let pagesMeta = [];
    try {
      const rawMeta = hiddenMeta?.value?.trim();
      if (rawMeta) {
        const parsed = JSON.parse(rawMeta);
        if (Array.isArray(parsed)) pagesMeta = parsed;
      }
    } catch (e) {
      console.warn("Не удалось прочитать pages_meta:", e);
    }

    const inlineUI = {
      pageListEl: document.getElementById("tpReadPageList"),
      editorEl: document.getElementById("tpReadEditor"),
      prevBtn: document.getElementById("tpReadPrev"),
      nextBtn: document.getElementById("tpReadNext"),
      metaEl: document.getElementById("tpReadMeta"),
      statPageEl: document.getElementById("tpReadStatPage"),
      statCharsEl: document.getElementById("tpReadStatChars"),
      statTotalEl: document.getElementById("tpReadStatTotal"),
    };

    const modalUI = {
      pageListEl: document.getElementById("tpReadPageListModal"),
      editorEl: document.getElementById("tpReadEditorModal"),
      prevBtn: document.getElementById("tpReadPrevModal"),
      nextBtn: document.getElementById("tpReadNextModal"),
      metaEl: document.getElementById("tpReadMetaModal"),
      statPageEl: document.getElementById("tpReadStatPageModal"),
      statCharsEl: document.getElementById("tpReadStatCharsModal"),
      statTotalEl: document.getElementById("tpReadStatTotalModal"),
    };

    const readModal = document.getElementById("tpReadModal");
    const openReadModalBtn = document.getElementById("openReadModalBtn");
    const closeReadModalBtn = document.getElementById("tpReadClose");
    const readModalOverlay = readModal?.querySelector("[data-read-close='1']");

    function openReadModal() {
      if (!readModal) return;
      readModal.classList.add("is-open");
      readModal.setAttribute("aria-hidden", "false");
      document.body.classList.add("tp-read-lock");
      renderAll();
      setTimeout(() => modalUI.editorEl?.focus(), 0);
    }

    function closeReadModal() {
      if (!readModal) return;
      readModal.classList.remove("is-open");
      readModal.setAttribute("aria-hidden", "true");
      document.body.classList.remove("tp-read-lock");
    }

    openReadModalBtn?.addEventListener("click", openReadModal);
    closeReadModalBtn?.addEventListener("click", closeReadModal);
    readModalOverlay?.addEventListener("click", closeReadModal);


    if (!inlineUI.editorEl && !modalUI.editorEl) return;

    let current = 0;

    function getMeta(i) {
      const m = pagesMeta[i] || {};
      return {
        align: m.align || "left",
        fontSize: String(m.fontSize || "16"),
      };
    }

    function renderSidebarInto(ui) {
      if (!ui.pageListEl) return;
      ui.pageListEl.innerHTML = "";

      pages.forEach((txt, idx) => {
        const el = document.createElement("div");
        el.className = "tp-page" + (idx === current ? " is-active" : "");

        const title = document.createElement("div");
        title.className = "tp-page__title";
        title.textContent = `Страница ${idx + 1}`;

        const preview = document.createElement("div");
        preview.className = "tp-page__preview";
        preview.textContent = (txt || "").replace(/\s+/g, " ").slice(0, 80) || "— пусто —";

        el.appendChild(title);
        el.appendChild(preview);
        el.addEventListener("click", () => {
          current = idx;
          renderAll();
        });

        ui.pageListEl.appendChild(el);
      });
    }

    function renderInto(ui) {
      if (!ui.editorEl) return;

      const text = pages[current] || "";
      const meta = getMeta(current);
      const totalLen = pages.reduce((sum, p) => sum + (p ? p.length : 0), 0);

      ui.editorEl.value = text;
      ui.editorEl.style.textAlign = meta.align;
      ui.editorEl.style.fontSize = `${meta.fontSize}px`;
      ui.editorEl.scrollTop = 0;

      if (ui.metaEl) ui.metaEl.textContent = `Стр. ${current + 1} / ${pages.length}`;
      if (ui.statPageEl) ui.statPageEl.textContent = `Стр. ${current + 1} / ${pages.length}`;
      if (ui.statCharsEl) ui.statCharsEl.textContent = `${text.length}`;
      if (ui.statTotalEl) ui.statTotalEl.textContent = `Всего: ${totalLen}`;

      if (ui.prevBtn) ui.prevBtn.disabled = current === 0;
      if (ui.nextBtn) ui.nextBtn.disabled = current >= pages.length - 1;

      renderSidebarInto(ui);
    }

    function renderAll() {
      renderInto(inlineUI);
      renderInto(modalUI);
    }

  [inlineUI, modalUI].forEach((ui) => {
    ui.prevBtn?.addEventListener("click", () => {
      if (current > 0) {
        current -= 1;
        renderAll();
      }
    });

    ui.nextBtn?.addEventListener("click", () => {
      if (current < pages.length - 1) {
        current += 1;
        renderAll();
      }
    });
  });

  document.addEventListener("keydown", (e) => {
    const isOpen = readModal?.classList.contains("is-open");
    if (!isOpen) return;

    if (e.key === "Escape") {
      e.preventDefault();
      closeReadModal();
      return;
    }

    if (e.key === "ArrowLeft" && current > 0) {
      e.preventDefault();
      current -= 1;
      renderAll();
    }

    if (e.key === "ArrowRight" && current < pages.length - 1) {
      e.preventDefault();
      current += 1;
      renderAll();
    }
  });

    renderAll();
  });

})();
