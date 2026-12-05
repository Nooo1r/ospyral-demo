(function () {
  function $(sel) { return document.querySelector(sel); }

  (function () {
    const node = $('#escrow-countdown');
    if (!node) return;
    let sec = parseInt(node.dataset.seconds || '0', 10);
    const fmt = (s) => {
      const m = Math.floor(s / 60);
      const r = s % 60;
      return `${String(m).padStart(2,'0')}:${String(r).padStart(2,'0')}`;
    };
    node.textContent = fmt(sec);
    const t = setInterval(() => {
      sec = Math.max(0, sec - 1);
      node.textContent = fmt(sec);
      if (sec <= 0) clearInterval(t);
    }, 1000);
  })();

  const root = document.getElementById('artPublicRoot');
  if (!root) return;

  const PREPARE_URL = root.dataset.prepareUrl;
  const CONFIRM_URL = root.dataset.confirmUrl;
  const ESCROW_ADDRESS = root.dataset.escrowAddress;
  const CSRF = root.dataset.csrf || window.CSRF || null;

  (function () {
    const btns = ['#buyBtnUSDTArt', '#buyBtnUSDTArtM'].map($).filter(Boolean);
    if (btns.length === 0) return;
    btns.forEach((btn) => {
      btn.addEventListener('click', () => onchainBuy(+btn.dataset.productId).catch(err => {
        console.error(err); alert('Ошибка покупки: ' + (err?.message || err));
      }));
    });

    async function onchainBuy(PRODUCT_ID) {
      if (!window.ethereum) { alert('Нужен кошелёк (MetaMask)'); return; }
      const provider = new ethers.BrowserProvider(window.ethereum);
      const signer = await provider.getSigner();

      const f = new FormData();
      f.append('kind', 'art'); f.append('id', String(PRODUCT_ID));
      const prepResp = await fetch(PREPARE_URL, {
        method: 'POST', body: f, credentials: 'include',
        headers: CSRF ? { 'X-CSRFToken': CSRF } : {}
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
      const token = new ethers.Contract(prep.tokenAddress, erc20Abi, signer);
      const required = BigInt(prep.amountBaseUnits);
      const allowance = await token.allowance(owner, prep.escrowAddress);
      if (allowance < required) {
        const txA = await token.approve(prep.escrowAddress, required);
        await txA.wait();
      }

      const escrowAbi = ['function createOrder(bytes32 orderId,address token,uint256 amount) payable'];
      const escrow = new ethers.Contract(prep.escrowAddress, escrowAbi, signer);
      const tx = await escrow.createOrder(prep.orderId, prep.tokenAddress, required);
      const rc = await tx.wait();

      const f2 = new FormData();
      f2.append('kind','art'); f2.append('id', String(PRODUCT_ID));
      f2.append('orderId', prep.orderId); f2.append('txHash', rc.hash);
      await fetch(CONFIRM_URL, {
        method: 'POST', body: f2, credentials: 'include',
        headers: CSRF ? { 'X-CSRFToken': CSRF } : {}
      });

      alert('Платёж подтверждён. Средства будут переведены автору после релиза.');
      document.querySelector('.escrow-box')?.remove();
    }
  })();

  (function () {
    const btn = document.getElementById('releaseBtnArt');
    if (!btn) return;
    btn.addEventListener('click', () => releaseOnchain(btn.dataset.orderid).catch(err => {
      console.error(err); alert('Ошибка релиза: ' + (err?.message || err));
    }));

    async function releaseOnchain(orderId) {
      if (!window.ethereum) { alert('Нужен кошелёк (MetaMask)'); return; }
      const provider = new ethers.BrowserProvider(window.ethereum);
      const signer = await provider.getSigner();
      const escrowAbi = ['function release(bytes32 orderId) public'];
      const escrow = new ethers.Contract(ESCROW_ADDRESS, escrowAbi, signer);
      const tx = await escrow.release(orderId);
      const rc = await tx.wait();

      const f = new FormData();
      f.append('kind','art'); f.append('id', root.dataset.productId);
      f.append('orderId', orderId); f.append('txHash', rc.hash);
      await fetch(CONFIRM_URL, {
        method: 'POST', body: f, credentials: 'include',
        headers: CSRF ? { 'X-CSRFToken': CSRF } : {}
      });

      alert('Релиз отправлен. Статус обновится после подтверждения сети.');
      document.querySelector('.escrow-box')?.remove();
    }
  })();
})();
