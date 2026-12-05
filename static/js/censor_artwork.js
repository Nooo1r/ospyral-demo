document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('form[method="post"]');
  const pagesContainer = document.getElementById('pages-container');
  const modal = document.getElementById('censor-modal');
  const baseCanvas = document.getElementById('censor-canvas');
  const brushTypeSel = document.getElementById('brush-type');
  const brushSizeRange = document.getElementById('brush-size');
  const btnUndo = document.getElementById('undo-censor');
  const btnSave = document.getElementById('save-censor');
  const btnCancel = document.getElementById('cancel-censor');
  const hidden = form?.querySelector('input[name="censored_areas"]');

  let baseCtx, overlay, overlayCtx, blurCanvas, blurCtx;
  let isDrawing = false, activePageId = null;
  const allAreas = {};
  const undoStack = [];

  function openEditor(imgUrl, originalUrl, pageId, imgType) {
    activePageId = pageId;
    modal.hidden = false;

    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      baseCanvas.width = img.width;
      baseCanvas.height = img.height;
      baseCtx = baseCanvas.getContext('2d');
      baseCtx.drawImage(img, 0, 0);

      overlay = document.getElementById('overlay-canvas') || document.createElement('canvas');
      overlay.id = 'overlay-canvas';
      overlay.width = baseCanvas.width;
      overlay.height = baseCanvas.height;
      overlay.style.position = 'absolute';
      overlay.style.top = '0'; overlay.style.left = '0';
      overlay.style.width = '100%'; overlay.style.height = '100%';
      baseCanvas.parentNode.style.position = 'relative';
      if (!overlay.parentNode) baseCanvas.parentNode.appendChild(overlay);
      overlayCtx = overlay.getContext('2d');
      overlayCtx.clearRect(0, 0, overlay.width, overlay.height);

      blurCanvas = document.createElement('canvas');
      blurCanvas.width = img.width; blurCanvas.height = img.height;
      blurCtx = blurCanvas.getContext('2d');
      blurCtx.filter = 'blur(15px)';
      const src = new Image();
      src.crossOrigin = 'anonymous';
      src.onload = () => { blurCtx.drawImage(src, 0, 0); bindDrawing(); pushUndo(); };
      src.src = (imgType === 'censored' && originalUrl) ? originalUrl : imgUrl;
    };
    img.src = imgUrl;
  }

  function pushUndo() {
    try {
      const snap = baseCtx.getImageData(0, 0, baseCanvas.width, baseCanvas.height);
      undoStack.push(snap);
      if (undoStack.length > 50) undoStack.shift();
    } catch(e) {}
  }

  btnUndo?.addEventListener('click', () => {
    if (!undoStack.length) return;
    undoStack.pop();
    const prev = undoStack[undoStack.length - 1];
    if (prev) baseCtx.putImageData(prev, 0, 0);
  });

  function bindDrawing() {
    function start(e){
      isDrawing = true;
      overlayCtx.lineJoin = 'round'; overlayCtx.lineCap = 'round';
      overlayCtx.strokeStyle = 'rgba(255,255,255,0.35)';
      overlayCtx.lineWidth = parseInt(brushSizeRange.value, 10);
      overlayCtx.beginPath();
      const {x,y} = xy(e); overlayCtx.moveTo(x,y);
      applyAt(x,y);
      pushUndo();
    }
    function move(e){
      if (!isDrawing) return;
      overlayCtx.lineTo(xy(e).x, xy(e).y);
      overlayCtx.stroke();
      const {x,y} = xy(e); applyAt(x,y);
    }
    function end(){ isDrawing = false; overlayCtx.closePath(); }

    overlay.onmousedown = start;
    overlay.onmousemove = move;
    overlay.onmouseup = end; overlay.onmouseleave = end;

    overlay.addEventListener('touchstart', (e)=>{ e.preventDefault(); start(e.touches[0]); }, {passive:false});
    overlay.addEventListener('touchmove',  (e)=>{ e.preventDefault(); move(e.touches[0]);  }, {passive:false});
    ['touchend','touchcancel'].forEach(ev => overlay.addEventListener(ev, end));
  }

  function xy(e){
    const r = overlay.getBoundingClientRect();
    return { x: Math.round((e.clientX - r.left) * (overlay.width / r.width)),
             y: Math.round((e.clientY - r.top ) * (overlay.height/ r.height)) };
  }

  function applyAt(x, y){
    const size = parseInt(brushSizeRange.value, 10);
    const left = x - size/2, top = y - size/2;

    const tool = brushTypeSel.value;
    if (tool === 'blur') {
      const region = blurCtx.getImageData(left, top, size, size);
      baseCtx.putImageData(region, left, top);
    } else {
      const px = Math.max(4, Math.floor(size/10));
      const tmp = blurCtx.getImageData(left, top, px, px);
      for (let iy=0; iy<size; iy+=px) {
        for (let ix=0; ix<size; ix+=px) {
          const sx = Math.floor((ix/size) * px);
          const sy = Math.floor((iy/size) * px);
          const off = (sy*px + sx) * 4;
          baseCtx.fillStyle = `rgba(${tmp.data[off]},${tmp.data[off+1]},${tmp.data[off+2]},1)`;
          baseCtx.fillRect(left+ix, top+iy, px, px);
        }
      }
    }
    if (!allAreas[activePageId]) allAreas[activePageId] = [];
    allAreas[activePageId].push({ tool, x:left, y:top, w:size, h:size });
  }

  btnSave?.addEventListener('click', () => {
    if (activePageId) {
      const tile = pagesContainer.querySelector(`.page-tile[data-page-id="${activePageId}"]`);
      const thumb = tile?.querySelector('img.page-thumb');
      if (thumb) thumb.src = baseCanvas.toDataURL('image/jpeg', 0.9);
    }
    modal.hidden = true;
  });

  btnCancel?.addEventListener('click', () => { modal.hidden = true; });

  pagesContainer?.querySelectorAll('.page-tile').forEach(tile => {
    const btn = tile.querySelector('.btn-censor');
    btn?.addEventListener('click', () => {
      const img = tile.querySelector('img.page-thumb');
      openEditor(
        img?.src,
        tile.dataset.originalUrl || '',
        tile.dataset.pageId,
        img?.getAttribute('data-img-type') || 'original'
      );
    });
  });

  form?.addEventListener('submit', () => {
    if (hidden) hidden.value = JSON.stringify(allAreas);
  });

  document.addEventListener('contextmenu', (e)=>{ if (e.target.matches('.page-thumb')) e.preventDefault(); }, {capture:true});
  document.addEventListener('dragstart', (e)=>{ if (e.target.matches('.page-thumb')) e.preventDefault(); }, {capture:true});
});
