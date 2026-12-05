(function () {
  const root = document.getElementById('viewerRoot');
  if (!root) return;

  const imagesNode = document.getElementById('viewer-images');
  const images = imagesNode ? JSON.parse(imagesNode.textContent) : [];

  const topbar   = document.getElementById('topbar');
  const stage    = document.getElementById('stage');
  const imgEl    = document.getElementById('img');

  const curEl    = document.getElementById('cur');
  const totalEl  = document.getElementById('total');

  const prevBtn    = document.getElementById('prevBtn');
  const nextBtn    = document.getElementById('nextBtn');
  const containBtn = document.getElementById('containBtn');
  const fitBtn     = document.getElementById('fitBtn');
  const fit1Btn    = document.getElementById('fit1Btn');
  const zoomInBtn  = document.getElementById('zoomIn');
  const zoomOutBtn = document.getElementById('zoomOut');
  const closeBtn   = document.getElementById('closeBtn');

  const total = images.length;
  let page = total
    ? Math.max(1, Math.min(parseInt(root.dataset.start || '1', 10), total))
    : 0;

  if (totalEl) totalEl.textContent = String(total);
  if (curEl) curEl.textContent = String(total ? page : 0);

  if (!total) {
    imgEl.removeAttribute('src');
    imgEl.alt = 'Нет изображений';
    disableAllControls();
    return;
  }

  let scale = 1;
  let tx = 0;
  let ty = 0;

  const FitMode = {
    CONTAIN: 'contain',
    FIT_WIDTH: 'fit_width',
    ONE: 'one'
  };
  let fitMode = FitMode.CONTAIN;

  function disableAllControls() {
    [
      prevBtn, nextBtn, containBtn, fitBtn, fit1Btn,
      zoomInBtn, zoomOutBtn, closeBtn
    ].forEach(btn => {
      if (btn) btn.disabled = true;
    });
  }

  function updateTopbarHeight() {
    const h = topbar ? topbar.offsetHeight : 58;
    document.documentElement.style.setProperty('--topbar-h', `${h}px`);
  }

  function updateNav() {
    if (curEl) curEl.textContent = String(page);
    if (prevBtn) prevBtn.disabled = page <= 1;
    if (nextBtn) nextBtn.disabled = page >= images.length;
  }

  function stageCenter() {
    return {
      x: stage.clientWidth / 2,
      y: stage.clientHeight / 2
    };
  }

  function imageSize() {
    return {
      w: imgEl.naturalWidth || 1,
      h: imgEl.naturalHeight || 1
    };
  }

  function imageDrawRect() {
    const c = stageCenter();
    const { w, h } = imageSize();

    return {
      left: c.x + tx - (w * scale) / 2,
      top:  c.y + ty - (h * scale) / 2,
      width: w * scale,
      height: h * scale,
    };
  }

  function apply() {
    const r = imageDrawRect();
    imgEl.style.transform = `translate(${r.left}px, ${r.top}px) scale(${scale})`;
  }

  function clampPan() {
    const { w, h } = imageSize();
    const scaledW = w * scale;
    const scaledH = h * scale;

    if (scaledW <= stage.clientWidth) {
      tx = 0;
    } else {
      const maxX = (scaledW - stage.clientWidth) / 2 + 40;
      tx = Math.max(-maxX, Math.min(maxX, tx));
    }

    if (scaledH <= stage.clientHeight) {
      ty = 0;
    } else {
      const maxY = (scaledH - stage.clientHeight) / 2 + 40;
      ty = Math.max(-maxY, Math.min(maxY, ty));
    }
  }

  function clientToImageLocal(clientX, clientY) {
    const rect = stage.getBoundingClientRect();
    const draw = imageDrawRect();

    const xOnStage = clientX - rect.left;
    const yOnStage = clientY - rect.top;

    return {
      x: (xOnStage - draw.left) / scale,
      y: (yOnStage - draw.top) / scale
    };
  }

  function zoomAt(clientX, clientY, direction) {
    if (!imgEl.naturalWidth || !imgEl.naturalHeight) return;

    const before = clientToImageLocal(clientX, clientY);
    const rect = stage.getBoundingClientRect();
    const c = stageCenter();

    const factor = direction > 0 ? 0.9 : 1.1;
    const newScale = Math.max(0.08, Math.min(8, scale * factor));
    if (newScale === scale) return;

    const xOnStage = clientX - rect.left;
    const yOnStage = clientY - rect.top;

    scale = newScale;

    const { w, h } = imageSize();

    tx = xOnStage - c.x + (before.x * scale) - (w * scale) / 2;
    ty = yOnStage - c.y + (before.y * scale) - (h * scale) / 2;

    clampPan();
    apply();
    fitMode = FitMode.ONE;
  }

  function fitContain() {
    const { w, h } = imageSize();
    const sw = Math.max(1, stage.clientWidth);
    const sh = Math.max(1, stage.clientHeight);

    scale = Math.min(sw / w, sh / h) * 0.96;
    tx = 0;
    ty = 0;
    fitMode = FitMode.CONTAIN;
    clampPan();
    apply();
  }

  function fitWidth() {
    const { w } = imageSize();
    const sw = Math.max(1, stage.clientWidth);

    scale = (sw / w) * 0.98;
    tx = 0;
    ty = 0;
    fitMode = FitMode.FIT_WIDTH;
    clampPan();
    apply();
  }

  function setOneToOne() {
    scale = 1;
    tx = 0;
    ty = 0;
    fitMode = FitMode.ONE;
    clampPan();
    apply();
  }

  function showImageError() {
    imgEl.removeAttribute('src');
    imgEl.alt = 'Ошибка загрузки изображения';
    stage.style.background = 'rgba(255,255,255,.02)';
  }

  function clearImageErrorState() {
    stage.style.background = '';
  }

  function loadPage(n) {
    if (!images.length) return;
    if (n < 1 || n > images.length) return;

    page = n;
    updateNav();

    const item = images[page - 1];
    if (!item || !item.url) return;

    imgEl.classList.remove('is-ready');
    imgEl.removeAttribute('src');

    imgEl.onload = () => {
      if (fitMode === FitMode.ONE) setOneToOne();
      else if (fitMode === FitMode.FIT_WIDTH) fitWidth();
      else fitContain();

      requestAnimationFrame(() => {
        imgEl.classList.add('is-ready');
      });
    };

    imgEl.onerror = () => {
      imgEl.classList.remove('is-ready');
      console.error('Не удалось загрузить изображение:', item.url);
    };

    imgEl.src = item.url;
  }

  function closeViewer() {
    if (window.history.length > 1) {
      window.history.back();
      return;
    }

    if (document.referrer) {
      try {
        const refUrl = new URL(document.referrer, window.location.origin);
        if (refUrl.origin === window.location.origin) {
          window.location.href = refUrl.href;
          return;
        }
      } catch (_) {}
    }

    window.close();
  }

  stage.addEventListener('wheel', (e) => {
    e.preventDefault();
    zoomAt(e.clientX, e.clientY, e.deltaY);
  }, { passive: false });

  let dragging = false;
  let dragButton = null;
  let sx = 0;
  let sy = 0;
  let suppressContextMenu = false;

  stage.addEventListener('mousedown', (e) => {
    if (e.button !== 0 && e.button !== 2 && e.button !== 1) return;

    dragging = true;
    dragButton = e.button;
    sx = e.clientX;
    sy = e.clientY;
    stage.classList.add('is-dragging');

    if (e.button === 2) {
      suppressContextMenu = true;
    }

    e.preventDefault();
  });

  window.addEventListener('mouseup', () => {
    dragging = false;
    dragButton = null;
    stage.classList.remove('is-dragging');

    setTimeout(() => {
      suppressContextMenu = false;
    }, 0);
  });

  window.addEventListener('mousemove', (e) => {
    if (!dragging) return;

    tx += (e.clientX - sx);
    ty += (e.clientY - sy);
    sx = e.clientX;
    sy = e.clientY;

    clampPan();
    apply();
  });

  stage.addEventListener('contextmenu', (e) => {
    if (suppressContextMenu) e.preventDefault();
  });

  stage.addEventListener('dblclick', (e) => {
    if (fitMode === FitMode.ONE && scale > 1.6) {
      fitContain();
    } else {
      zoomAt(e.clientX, e.clientY, -1);
      zoomAt(e.clientX, e.clientY, -1);
    }
  });

  window.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowLeft' && page > 1) {
      e.preventDefault();
      loadPage(page - 1);
      return;
    }

    if (e.key === 'ArrowRight' && page < images.length) {
      e.preventDefault();
      loadPage(page + 1);
      return;
    }

    if (e.key === '1') {
      e.preventDefault();
      setOneToOne();
      return;
    }

    if (e.key.toLowerCase() === 'f') {
      e.preventDefault();
      fitWidth();
      return;
    }

    if (e.key.toLowerCase() === 'c') {
      e.preventDefault();
      fitContain();
      return;
    }

    if (e.key === 'Escape') {
      e.preventDefault();
      closeViewer();
    }
  });

  prevBtn?.addEventListener('click', () => page > 1 && loadPage(page - 1));
  nextBtn?.addEventListener('click', () => page < images.length && loadPage(page + 1));
  containBtn?.addEventListener('click', fitContain);
  fitBtn?.addEventListener('click', fitWidth);
  fit1Btn?.addEventListener('click', setOneToOne);

  zoomInBtn?.addEventListener('click', () => {
    const rect = stage.getBoundingClientRect();
    zoomAt(rect.left + stage.clientWidth / 2, rect.top + stage.clientHeight / 2, -1);
  });

  zoomOutBtn?.addEventListener('click', () => {
    const rect = stage.getBoundingClientRect();
    zoomAt(rect.left + stage.clientWidth / 2, rect.top + stage.clientHeight / 2, +1);
  });

  closeBtn?.addEventListener('click', closeViewer);

  imgEl.addEventListener('dragstart', (e) => e.preventDefault());

  let touchMode = {
    active: false,
    pinch: false,
    lastD: 0,
    startX: 0,
    startY: 0
  };

  stage.addEventListener('touchstart', (e) => {
    if (e.touches.length === 1) {
      touchMode.active = true;
      touchMode.pinch = false;
      touchMode.startX = e.touches[0].clientX;
      touchMode.startY = e.touches[0].clientY;
      touchMode.lastD = 0;
    } else if (e.touches.length === 2) {
      const dx = e.touches[0].clientX - e.touches[1].clientX;
      const dy = e.touches[0].clientY - e.touches[1].clientY;
      touchMode.active = true;
      touchMode.pinch = true;
      touchMode.lastD = Math.hypot(dx, dy);
    }
  }, { passive: true });

  stage.addEventListener('touchmove', (e) => {
    if (!touchMode.active) return;

    if (e.touches.length === 2) {
      e.preventDefault();

      const dx = e.touches[0].clientX - e.touches[1].clientX;
      const dy = e.touches[0].clientY - e.touches[1].clientY;
      const d = Math.hypot(dx, dy);

      const cx = (e.touches[0].clientX + e.touches[1].clientX) / 2;
      const cy = (e.touches[0].clientY + e.touches[1].clientY) / 2;

      if (!touchMode.pinch) {
        touchMode.pinch = true;
        touchMode.lastD = d;
        return;
      }

      zoomAt(cx, cy, touchMode.lastD - d);
      touchMode.lastD = d;
      return;
    }

    if (e.touches.length === 1) {
      const x = e.touches[0].clientX;
      const y = e.touches[0].clientY;

      tx += (x - touchMode.startX);
      ty += (y - touchMode.startY);

      touchMode.startX = x;
      touchMode.startY = y;

      clampPan();
      apply();
    }
  }, { passive: false });

  stage.addEventListener('touchend', (e) => {
    if (e.touches.length === 1) {
      touchMode.active = true;
      touchMode.pinch = false;
      touchMode.startX = e.touches[0].clientX;
      touchMode.startY = e.touches[0].clientY;
      touchMode.lastD = 0;
      return;
    }

    if (e.touches.length === 0) {
      touchMode.active = false;
      touchMode.pinch = false;
      touchMode.lastD = 0;
      touchMode.startX = 0;
      touchMode.startY = 0;
    }
  });

  window.addEventListener('resize', () => {
    updateTopbarHeight();

    if (fitMode === FitMode.CONTAIN) fitContain();
    else if (fitMode === FitMode.FIT_WIDTH) fitWidth();
    else {
      clampPan();
      apply();
    }
  });

  updateTopbarHeight();
  updateNav();
  loadPage(page);
})();