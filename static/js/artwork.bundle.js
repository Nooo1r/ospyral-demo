
(function() {
    const canvas = document.getElementById('tpField');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    let stars = [];
    const DPR = window.devicePixelRatio || 1;

    function resize() {
      canvas.width  = Math.floor(window.innerWidth * DPR);
      canvas.height = Math.floor(window.innerHeight * DPR);
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.scale(DPR, DPR);

      spawnStars();
    }

    function spawnStars() {
        stars = [];
        const count = Math.floor((window.innerWidth * window.innerHeight) / 10000);
        for (let i = 0; i < count; i++) {
            stars.push({
                x: Math.random() * window.innerWidth,
                y: Math.random() * window.innerHeight,
                size: Math.random() * 1.5 + 0.5,
                speed: Math.random() * 0.05 + 0.02,
                opacity: Math.random()
            });
        }
    }

(function(){
  const input = document.getElementById('id_original_image') 
    || document.querySelector('#coverDrop input[type="file"]')
    || document.querySelector('input[type="file"][name="original_image"]');

  const cropWrap = document.getElementById('coverCrop');
  const img = document.getElementById('coverCropImg');
  const box = document.getElementById('coverCropBox');
  const stage = document.getElementById('coverCropStage');
  const preview = document.getElementById('coverCropPreview');
  const btnApply = document.getElementById('coverCropApply');
  const btnRemove = document.getElementById('coverCropRemove');

  const previewTitle  = cropWrap ? cropWrap.querySelector('.cover-crop__preview-title') : null;
  const previewSquare = cropWrap ? cropWrap.querySelector('.cover-crop__preview-square') : null;
  const actionsRow    = cropWrap ? cropWrap.querySelector('.cover-crop__actions') : null;

  function setCoverUI(hasImage){
    const hide = !hasImage;

    if (previewTitle)  previewTitle.hidden  = hide;
    if (previewSquare) previewSquare.hidden = hide;
    if (actionsRow)    actionsRow.hidden    = hide;

    if (btnApply)  btnApply.hidden  = hide;
    if (btnRemove) btnRemove.hidden = hide;
  }

  const cropX = document.getElementById('cropX');
  const cropY = document.getElementById('cropY');
  const cropSize = document.getElementById('cropSize');
  const cropDW = document.getElementById('cropDW');
  const cropDH = document.getElementById('cropDH');

  if(!input || !cropWrap || !img || !box || !stage || !preview) return;

  let imgLoaded = false;

  let rect = { x: 0, y: 0, s: 200 };

  function clampRect(){
    const r = stage.getBoundingClientRect();
    rect.s = Math.max(80, Math.min(rect.s, Math.min(r.width, r.height)));
    rect.x = Math.max(0, Math.min(rect.x, r.width - rect.s));
    rect.y = Math.max(0, Math.min(rect.y, r.height - rect.s));
  }

  function applyRect(){
    clampRect();
    box.style.left = rect.x + 'px';
    box.style.top = rect.y + 'px';
    box.style.width = rect.s + 'px';
    box.style.height = rect.s + 'px';

    cropX.value = Math.round(rect.x);
    cropY.value = Math.round(rect.y);
    cropSize.value = Math.round(rect.s);

    const r = stage.getBoundingClientRect();
    cropDW.value = Math.round(r.width);
    cropDH.value = Math.round(r.height);

    updatePreview();
  }

  function updatePreview(){
    if(!imgLoaded) return;

    const out = 256;
    const canvas = document.createElement('canvas');
    canvas.width = out;
    canvas.height = out;
    const ctx = canvas.getContext('2d');

    const displayedW = stage.getBoundingClientRect().width;
    const scale = img.naturalWidth / displayedW;

    const sx = rect.x * scale;
    const sy = rect.y * scale;
    const ss = rect.s * scale;

    ctx.drawImage(img, sx, sy, ss, ss, 0, 0, out, out);
    preview.src = canvas.toDataURL('image/jpeg', 0.9);
  }

  function initRectCentered(){
    const r = stage.getBoundingClientRect();
    const s = Math.min(r.width, r.height) * 0.6;
    rect.s = Math.max(160, Math.floor(s));
    rect.x = Math.floor((r.width - rect.s) / 2);
    rect.y = Math.floor((r.height - rect.s) / 2);
    applyRect();
  }

  function clearFile(){
    input.value = '';
    imgLoaded = false;
    setLocked(false);

    if (lastUrl) URL.revokeObjectURL(lastUrl);
    lastUrl = null;

    cropWrap.hidden = true;
    img.removeAttribute('src');
    preview.removeAttribute('src');

    cropX.value = '';
    cropY.value = '';
    cropSize.value = '';
    cropDW.value = '';
    cropDH.value = '';

    if (btnApply) btnApply.hidden = true;
    if (btnRemove) btnRemove.hidden = true;
  }

  function loadFile(file){
    if (!file) return clearFile();
    if (!file.type.startsWith('image/')) return clearFile();

    if (lastUrl) URL.revokeObjectURL(lastUrl);
    lastUrl = URL.createObjectURL(file);

    imgLoaded = false;
    img.onload = () => {
      imgLoaded = true;

      cropWrap.hidden = false;
      setCoverUI(true);

      setLocked(false);
      requestAnimationFrame(initRectCentered);
    };
    img.src = lastUrl;
  }

  if (btnApply){
    btnApply.addEventListener('click', ()=>{
      if (!imgLoaded) return;
      setLocked(!locked);
    });
  }

  if (btnRemove){
    btnRemove.addEventListener('click', ()=>{
      clearFile();
    });
  }

  const drop = document.getElementById('coverDrop');
  if (drop){
    ['dragenter','dragover'].forEach(ev=>{
      drop.addEventListener(ev, e=>{ e.preventDefault(); drop.classList.add('dragover'); });
    });
    ['dragleave','drop'].forEach(ev=>{
      drop.addEventListener(ev, e=>{ e.preventDefault(); drop.classList.remove('dragover'); });
    });
    drop.addEventListener('drop', e=>{
      const f = e.dataTransfer.files && e.dataTransfer.files[0];
      if(!f) return;
      const dt = new DataTransfer();
      dt.items.add(f);
      input.files = dt.files;
      loadFile(f);
    });
  }

  input.addEventListener('change', (e)=>{
    const f = e.target.files && e.target.files[0];
    loadFile(f);
  });

  let drag = null;
  function onPointerDown(e){
    if(!imgLoaded || locked) return;
    const t = e.target;

    const isHandle = t.classList && t.classList.contains('handle');
    const mode = isHandle ? 'resize' : 'move';

    drag = {
      mode,
      startX: e.clientX,
      startY: e.clientY,
      startRect: { ...rect },
      handle: isHandle ? t.className : null
    };
    box.setPointerCapture(e.pointerId);
  }

  function onPointerMove(e){
    if(!drag || locked) return;
    const dx = e.clientX - drag.startX;
    const dy = e.clientY - drag.startY;

    if(drag.mode === 'move'){
      rect.x = drag.startRect.x + dx;
      rect.y = drag.startRect.y + dy;
      applyRect();
      return;
    }

    let delta = 0;
    const h = drag.handle || '';
    if(h.includes('se')) delta = Math.max(dx, dy);
    if(h.includes('sw')) delta = Math.max(-dx, dy);
    if(h.includes('ne')) delta = Math.max(dx, -dy);
    if(h.includes('nw')) delta = Math.max(-dx, -dy);

    const newS = drag.startRect.s + delta;
    if(h.includes('se')){
      rect.s = newS;
      rect.x = drag.startRect.x;
      rect.y = drag.startRect.y;
    } else if(h.includes('sw')){
      rect.s = newS;
      rect.x = drag.startRect.x + (drag.startRect.s - newS);
      rect.y = drag.startRect.y;
    } else if(h.includes('ne')){
      rect.s = newS;
      rect.x = drag.startRect.x;
      rect.y = drag.startRect.y + (drag.startRect.s - newS);
    } else {
      rect.s = newS;
      rect.x = drag.startRect.x + (drag.startRect.s - newS);
      rect.y = drag.startRect.y + (drag.startRect.s - newS);
    }

    applyRect();
  }

  function onPointerUp(){
    drag = null;
  }

  box.addEventListener('pointerdown', onPointerDown);
  box.addEventListener('pointermove', onPointerMove);
  box.addEventListener('pointerup', onPointerUp);
  box.addEventListener('pointercancel', onPointerUp);

  window.addEventListener('resize', ()=>{
    if(!imgLoaded) return;
    applyRect();
  });

  let lastUrl = null;
  let locked = false;

  cropWrap.hidden = true;
  setCoverUI(false);

  const initFile = input.files && input.files[0];
  if (initFile) loadFile(initFile);

  function setLocked(v){
    locked = !!v;
    cropWrap.classList.toggle('is-locked', locked);
    if (btnApply){
      btnApply.textContent = locked ? 'Изменить кадр' : 'Зафиксировать кадр';
    }
  }
})();

    let last = 0;
    function animate(t) {
        if (t - last < 33) return requestAnimationFrame(animate);
        last = t;

        ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
        ctx.fillStyle = "#fff";

        stars.forEach(s => {
            s.y -= s.speed;
            if (s.y < 0) s.y = window.innerHeight;

            ctx.globalAlpha = s.opacity * (0.5 + Math.sin(Date.now() * 0.001 + s.x) * 0.5);
            ctx.beginPath();
            ctx.arc(s.x, s.y, s.size, 0, Math.PI * 2);
            ctx.fill();
        });

        requestAnimationFrame(animate);
    }

    window.addEventListener('resize', resize);
    resize();
    animate();
})();

(function () {
  const $  = (s, r=document) => r.querySelector(s);
  const $$ = (s, r=document) => Array.from(r.querySelectorAll(s));

  if (window.Dropzone) {
    window.Dropzone.autoDiscover = false;
  }

  function getCookie(name) {
    const m = document.cookie.match('(^|;)\\s*' + name + '\\s*=\\s*([^;]+)');
    return m ? m.pop() : '';
  }


  const isCreate = !!document.querySelector('form.add-product-form');
  const isPages  = !!document.getElementById('dropzone-form');
  const isDetail = !!document.querySelector('.artwork-detail-wrapper');


  if (isCreate) {
    document.addEventListener('DOMContentLoaded', () => {
      
      (function() {
        const nsfw = document.getElementById('id_nsfw');
        const wrap = document.querySelector('.currency-segment.js-currency');
        if (!nsfw || !wrap) return;

        const radios = wrap.querySelectorAll('input[type="radio"][name="currency"]');
        const OSP_VALUE = 'OSP';

        function lockCurrencyForNsfw() {
          const isNsfw = nsfw.checked;
          if (!radios.length) return;

          if (isNsfw) {
            radios.forEach(r => {
              const isOsp = (r.value === OSP_VALUE);
              r.disabled = !isOsp;
              if (isOsp) {
                if (!r.checked) {
                  r.checked = true;
                  r.dispatchEvent(new Event('change', { bubbles: true }));
                }
                const lbl = r.closest('label.seg');
                if (lbl) {
                  wrap.querySelectorAll('.seg').forEach(s => s.classList.remove('active'));
                  lbl.classList.add('active');
                }
              } else {
                r.checked = false;
              }
            });
          } else {
            radios.forEach(r => {
              r.disabled = false;
            });
          }
        }

        nsfw.addEventListener('change', lockCurrencyForNsfw, { passive: true });
        lockCurrencyForNsfw();
      })();

      (function(){
        const form = document.querySelector('form.add-product-form');
        if (!form) return;

        const KEY = 'ospyral_artwork_create_draft_v1';
        let dirty = false;

        form.addEventListener('input', ()=>{ dirty = true; }, {passive:true});
        form.addEventListener('change', ()=>{ dirty = true; }, {passive:true});

        function snapshot(){
          const fd = new FormData(form);
          const obj = {};
          for (const [k,v] of fd.entries()){
            if (k === 'csrfmiddlewaretoken') continue;
            if (k === 'original_image') continue;
            obj[k] = v;
          }
          obj.crop_x = document.getElementById('cropX')?.value || '';
          obj.crop_y = document.getElementById('cropY')?.value || '';
          obj.crop_size = document.getElementById('cropSize')?.value || '';
          obj.crop_display_w = document.getElementById('cropDW')?.value || '';
          obj.crop_display_h = document.getElementById('cropDH')?.value || '';
          return obj;
        }

        function saveDraft(){
          try{ localStorage.setItem(KEY, JSON.stringify(snapshot())); }catch(_){}
        }

        const t = setInterval(()=>{ if(dirty) saveDraft(); }, 1500);

        try{
          const raw = localStorage.getItem(KEY);
          if (raw){
            const data = JSON.parse(raw);
            Object.entries(data).forEach(([k,v])=>{
              const el = form.querySelector(`[name="${CSS.escape(k)}"]`);
              if(!el) return;
              if (el.type === 'checkbox') el.checked = (v === 'on' || v === true);
              else el.value = v;
              el.dispatchEvent(new Event('change', {bubbles:true}));
            });
          }
        }catch(_){}

        window.addEventListener('beforeunload', (e)=>{
          if(!dirty) return;
          e.preventDefault();
          e.returnValue = '';
        });

        form.addEventListener('submit', ()=>{
          clearInterval(t);
          try{ localStorage.removeItem(KEY); }catch(_){}
          dirty = false;
        });
      })();


      (function(){
        const wrap = document.querySelector('.currency-segment.js-currency');
        if (!wrap) return;
        if (!wrap.querySelector('.seg.active')) {
          const checked = wrap.querySelector('input[type="radio"]:checked');
          const lbl = checked ? checked.closest('label.seg') : null;
          if (lbl) lbl.classList.add('active');
        }
        wrap.addEventListener('click', e=>{
          const lbl = e.target.closest('label.seg');
          if(!lbl || !wrap.contains(lbl)) return;
          const input = lbl.querySelector('input[type="radio"]');
          if(input){ input.checked = true; input.dispatchEvent(new Event('change', {bubbles:true})); }
          wrap.querySelectorAll('.seg').forEach(s=>s.classList.remove('active'));
          lbl.classList.add('active');
        });
        wrap.addEventListener('change', (e) => {
          if (e.target.matches('input[type="radio"]')) {
            wrap.querySelectorAll('.seg').forEach(l => l.classList.remove('active'));
            const seg = e.target.closest('.seg');
            if (seg) seg.classList.add('active');
          }
        });
      })();

      (function(){
        const el = document.getElementById('id_available_copies');
        if(!el) return;
        const MAX_DIGITS = 4, MIN = 1, MAX = 4000;
        function sanitize(v){
          v = (v ?? '').toString().replace(/\D/g, '');
          if (v.length > MAX_DIGITS) v = v.slice(0, MAX_DIGITS);
          return v;
        }
        function clamp(){
          if (!el.value) return;
          let n = parseInt(el.value, 10);
          if (!Number.isFinite(n)) { el.value = ''; return; }
          if (n < MIN) n = MIN;
          if (n > MAX) n = MAX;
          el.value = String(n);
        }
        el.addEventListener('wheel', e => e.preventDefault(), { passive: false });
        el.addEventListener('input', () => {
          const before = el.value, after = sanitize(before);
          if (before !== after) el.value = after;
        });
        el.addEventListener('change', clamp);
        el.addEventListener('blur', clamp);
        el.value = sanitize(el.value);
      })();

      (function(){
        const el = document.getElementById('id_price');
        if(!el) return;
        const MAX_INT_DIGITS = 8, DECIMALS = 2;
        function sanitize(v){
          if (v == null) return '';
          v = (''+v).replace(',', '.').replace(/[^\d.]/g, '');
          const firstDot = v.indexOf('.');
          if (firstDot !== -1) v = v.slice(0, firstDot + 1) + v.slice(firstDot + 1).replace(/\./g, '');
          let [intPart = '', decPart = ''] = v.split('.');
          intPart = intPart.replace(/^0+(?=\d)/, '');
          if (intPart.length > MAX_INT_DIGITS) intPart = intPart.slice(0, MAX_INT_DIGITS);
          if (decPart) decPart = decPart.slice(0, DECIMALS);
          return decPart.length ? `${intPart || '0'}.${decPart}` : (intPart || '');
        }
        function onInput(){
          const pos = el.selectionStart;
          const before = el.value, after = sanitize(before);
          if (before !== after){
            el.value = after;
            try { el.setSelectionRange(Math.min(pos, after.length), Math.min(pos, after.length)); } catch(_){}
          }
        }
        function onBlur(){
          if (!el.value) return;
          const n = Number(el.value);
          if (!Number.isFinite(n)) { el.value = ''; return; }
          el.value = n.toFixed(DECIMALS);
        }
        el.addEventListener('wheel', e => e.preventDefault(), {passive:false});
        el.addEventListener('input', onInput);
        el.addEventListener('change', onInput);
        el.addEventListener('paste', () => setTimeout(onInput, 0));
        el.addEventListener('blur', onBlur);
        onInput();
      })();

      (function(){
        function bindCounter(inputId, max){
          const el = document.getElementById(inputId);
          if(!el) return;
          const counter = document.querySelector('.counter[data-for="'+inputId+'"]');
          const upd = ()=>{ if(counter){ counter.textContent = (el.value||'').length + '/' + max; } };
          el.addEventListener('input', upd); upd();
        }
        bindCounter('id_title', 28);
        bindCounter('id_description', 300);
      })();



      (function(){
        const field = document.getElementById('id_keywords');
        const pills = document.getElementById('tagPills');
        if(!field || !pills) return;
        const uniq = arr => [...new Set(arr)];
        const draw = ()=>{
          const tags = (field.value.match(/#([\p{L}\p{N}_-]+)/gu) || []).map(t=>t.toLowerCase());
          const unique = uniq(tags).slice(0, 10);
          pills.innerHTML = '';
          unique.forEach(t=>{
            const d = document.createElement('span');
            d.className = 'tag-pill';
            d.textContent = t;
            pills.appendChild(d);
          });
        };
        field.addEventListener('input', draw); draw();
      })();

      (function () {
        const form = document.querySelector('form.add-product-form') 
                  || document.querySelector('form.artwork-create-form')
                  || document.querySelector('form');

        if (!form) return;

        const resp = document.getElementById('id_author_confirms_responsibility');
        const orig = document.getElementById('id_author_confirms_originality');

        if (!resp && !orig) return;

        form.addEventListener('submit', function (e) {
          if ((resp && !resp.checked) || (orig && !orig.checked)) {
            e.preventDefault();
            alert(
              'Чтобы продолжить создание альбома, подтвердите ответственность ' +
              'за контент и его оригинальность.'
            );
          }
        });
      })();
    });
  }

  if (isDetail) {
    document.addEventListener('DOMContentLoaded', () => {
      (function () {
        const gallery = document.querySelector('.page-gallery');
        const buttons = document.querySelectorAll('.segmented .seg');
        if (!gallery || !buttons.length) return;
        function setMode(mode) {
          gallery.setAttribute('data-mode', mode);
          buttons.forEach(b => {
            const on = b.dataset.view === mode;
            b.classList.toggle('active', on);
            b.setAttribute('aria-pressed', String(on));
          });
        }
        buttons.forEach(btn => btn.addEventListener('click', () => setMode(btn.dataset.view)));
        setMode('auto');
      })();

      document.addEventListener('contextmenu', (e) => {
        if (e.target.matches('.page-card img')) e.preventDefault();
      }, { capture: true });
      document.addEventListener('dragstart', (e) => {
        if (e.target.matches('.page-card img')) e.preventDefault();
      }, { capture: true });
    });
  }

  if (isPages) {
    document.addEventListener('DOMContentLoaded', () => {
      const form          = document.getElementById('dropzone-form');
      const thumbnailsDiv = document.getElementById('thumbnails');
      const continueBtn   = document.getElementById('continue-btn');
      const continueHint  = document.getElementById('continue-hint');
      const pagesCountEl  = document.getElementById('pages-count');
      const barWrap       = document.getElementById('upload-progress');
      const bar           = barWrap ? barWrap.querySelector('.bar')   : null;
      const label         = barWrap ? barWrap.querySelector('.label') : null;
      const csrfToken     = (form && form.querySelector('input[name="csrfmiddlewaretoken"]'))?.value || getCookie('csrftoken');

      if (!form || !thumbnailsDiv || typeof Dropzone === 'undefined') return;

      Dropzone.autoDiscover = false;

      if (form.dropzone) return;

      const MAX_PAGES = Number(thumbnailsDiv.dataset.maxPages || 10);

      const reorderURL = form.dataset.reorderUrl || (() => {
        const u = new URL(form.action, location.origin);
        const parts = u.pathname.split('/').filter(Boolean);
        const id = parts[1];
        return `/artwork/${id}/pages/reorder/`;
      })();

      const deleteTpl = form.dataset.deleteUrlTemplate || '/artwork/pages/{id}/delete/';
      const censorTpl = form.dataset.censorUrlTemplate || '/artwork/pages/{id}/censor/';
      const warn      = document.getElementById('image-limit-warning');

      function urlFromTpl(tpl, id){
        if (tpl.includes('{id}')) return tpl.replace('{id}', String(id));
        return tpl.replace('/0/', `/${id}/`);
      }

      function showProgress(p) {
        if (!barWrap) return;
        barWrap.hidden = false;
        if (bar) bar.style.width = `${p}%`;
        if (label) label.textContent = `${Math.round(p)}%`;
        if (p >= 100) {
          setTimeout(() => {
            barWrap.hidden = true;
            if (bar) bar.style.width = '0%';
            if (label) label.textContent = '0%';
          }, 500);
        }
      }

      function getThumbs() {
        return [...thumbnailsDiv.querySelectorAll('.thumb')];
      }

      function countThumbs() {
        return getThumbs().length;
      }

      function updateCounter() {
        if (pagesCountEl) pagesCountEl.textContent = String(countThumbs());
      }

      function setContinueState({ busy = false } = {}) {
        const hasPages = countThumbs() > 0;
        const disabled = !hasPages || !!busy;
        if (continueBtn) continueBtn.disabled = disabled;

        if (continueHint) {
          continueHint.textContent = !hasPages
            ? 'Добавьте хотя бы одну страницу, чтобы продолжить'
            : (busy ? 'Дождитесь окончания загрузки…' : 'Можно продолжить к просмотру альбома');
        }
      }

      function renderEmptySlots() {
        thumbnailsDiv.querySelectorAll('.page-slot').forEach(el => el.remove());

        const current = countThumbs();
        const free = Math.max(0, MAX_PAGES - current);

        for (let i = 0; i < free; i++) {
          const slot = document.createElement('button');
          slot.type = 'button';
          slot.className = 'page-slot';
          slot.setAttribute('aria-label', 'Добавить изображение');
          slot.innerHTML = `
            <div class="page-slot__inner">
              <div class="page-slot__plus">+</div>
              <div class="page-slot__title">Добавить страницу</div>
              <div class="page-slot__sub">Свободный слот</div>
            </div>
          `;
          slot.addEventListener('click', () => {
            if (dz && typeof dz.hiddenFileInput?.click === 'function') {
              dz.hiddenFileInput.click();
            }
          });
          thumbnailsDiv.appendChild(slot);
        }

        updateCounter();
        setContinueState({ busy: dz.getQueuedFiles().length || dz.getUploadingFiles().length });
        if (warn) warn.hidden = countThumbs() < MAX_PAGES;
      }

      function createThumbHTML(pageId, imageUrl, orderLabel, isCensored = false) {
        const statusClass = isCensored ? 'thumb-status thumb-status--censored' : 'thumb-status thumb-status--normal';
        const statusIcon = isCensored ? '◐' : '✓';
        const statusText = isCensored ? 'Есть цензура' : 'Оригинал';

        return `
          <div class="thumb-media">
            <img src="${imageUrl}" class="thumb-img" alt="Страница ${orderLabel}">
          </div>

          <div class="thumb-topline">
            <span class="thumb-index">Страница ${orderLabel}</span>
            <span class="${statusClass}">
              <span class="thumb-status__icon">${statusIcon}</span>
              <span class="thumb-status__text">${statusText}</span>
            </span>
          </div>

          <div class="thumb-controls">
            <button class="btn-censor" type="button">Цензура</button>
            <button class="btn-delete" type="button">Удалить</button>
          </div>
        `;
      }

      function refreshPageLabels() {
        getThumbs().forEach((el, idx) => {
          el.dataset.order = String(idx);
          const badge = el.querySelector('.thumb-index');
          const img = el.querySelector('.thumb-img');
          const label = `Страница ${idx + 1}`;
          if (badge) badge.textContent = label;
          if (img) img.alt = label;
        });
      }

      function makeDraggable(el) {
        el.setAttribute('draggable', 'true');
      }

      function bindThumb(div) {
        const imgEl = div.querySelector('img.thumb-img');

        div.querySelector('.btn-censor')?.addEventListener('click', () => {
          activePageId = div.dataset.pageId;
          openModal(imgEl.src, div);
        });

        div.querySelector('.btn-delete')?.addEventListener('click', () => {
          if (!confirm('Удалить эту страницу?')) return;

          fetch(urlFromTpl(deleteTpl, div.dataset.pageId), {
            method: 'POST',
            headers: { 'X-CSRFToken': csrfToken }
          })
          .then(r => r.json())
          .then(data => {
            if (data.success) {
              div.remove();
              refreshPageLabels();
              renderEmptySlots();
            }
          });
        });
      }

      function addThumbnail(pageId, imageUrl, isCensored = false) {
        const div = document.createElement('div');
        div.className = 'thumb';
        div.dataset.pageId = pageId;
        div.dataset.order = countThumbs();

        div.innerHTML = createThumbHTML(pageId, imageUrl, countThumbs() + 1, isCensored);

        const firstSlot = thumbnailsDiv.querySelector('.page-slot');
        if (firstSlot) {
          thumbnailsDiv.insertBefore(div, firstSlot);
        } else {
          thumbnailsDiv.appendChild(div);
        }

        bindThumb(div);
        makeDraggable(div);
        refreshPageLabels();
        renderEmptySlots();
      }

      const dz = new Dropzone(form, {
        url: form.action,
        paramName: 'image',
        maxFilesize: 5,
        acceptedFiles: '.jpg,.jpeg,.png',
        headers: { 'X-CSRFToken': csrfToken },
        addRemoveLinks: false,
        parallelUploads: 2,
        uploadMultiple: false,
        clickable: true,
        maxFiles: MAX_PAGES
      });

      dz.on('addedfile', (file) => {
        if (countThumbs() + dz.getQueuedFiles().length + dz.getUploadingFiles().length > MAX_PAGES) {
          dz.removeFile(file);
          if (warn) warn.hidden = false;
          return;
        }
        if (warn) warn.hidden = true;
        setContinueState({ busy: true });
      });

      dz.on('uploadprogress', (_file, progress) => showProgress(progress));

      dz.on('success', (file, response) => {
        if (response && response.success) {
          file.pageId = response.page_id;
          addThumbnail(response.page_id, response.url, false);
        } else {
          dz.removeFile(file);
        }
      });

      dz.on('queuecomplete', () => {
        setContinueState({ busy: false });
        renderEmptySlots();
      });

      dz.on('error', (_file, msg, xhr) => {
        let text = 'Ошибка загрузки.';

        if (typeof msg === 'string' && msg.trim()) {
          text = msg;
        } else if (xhr && xhr.responseText) {
          text = xhr.responseText;
        }

        console.error('Dropzone upload error:', {
          message: msg,
          status: xhr?.status,
          responseText: xhr?.responseText
        });

        alert(text);
        setContinueState({ busy: false });
        renderEmptySlots();
      });

      if (continueBtn) {
        continueBtn.addEventListener('click', () => {
          if (continueBtn.disabled) return;
          try {
            const url = new URL(form.action, window.location.origin);
            const parts = url.pathname.split('/').filter(Boolean);
            const artworkId = parts[1] || '';
            window.location.href = `/artwork/${artworkId}/`;
          } catch {
            window.location.href = '/portfolio';
          }
        });
      }

      (function enableReorder(){
        const grid = thumbnailsDiv;
        if (!grid) return;

        let dragEl = null;

        grid.addEventListener('dragstart', (e) => {
          const t = e.target.closest('.thumb');
          if (!t) return;
          dragEl = t;
          t.classList.add('dragging');
          e.dataTransfer.effectAllowed = 'move';
        });

        grid.addEventListener('dragend', (e) => {
          const t = e.target.closest('.thumb');
          if (t) t.classList.remove('dragging');

          grid.querySelectorAll('.thumb').forEach(el => el.classList.remove('drop-target'));
          dragEl = null;

          refreshPageLabels();
          saveOrder();
        });

        grid.addEventListener('dragover', (e) => {
          e.preventDefault();
          const over = e.target.closest('.thumb');
          if (!dragEl || !over || over === dragEl) return;

          over.classList.add('drop-target');
          const rect = over.getBoundingClientRect();
          const before = (e.clientX - rect.left) / rect.width < 0.5;
          grid.insertBefore(dragEl, before ? over : over.nextSibling);
        });

        grid.addEventListener('dragleave', (e) => {
          const over = e.target.closest('.thumb');
          if (over) over.classList.remove('drop-target');
        });

        function saveOrder() {
          const ids = [...grid.querySelectorAll('.thumb')].map(el => el.dataset.pageId);
          fetch(reorderURL, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'X-CSRFToken': csrfToken
            },
            body: JSON.stringify({ order: ids })
          }).catch(() => {});
        }
      })();

      const modal     = document.getElementById('censor-modal');
      const cancelBtn = document.getElementById('cancel-censor');
      const saveBtn   = document.getElementById('save-censor');
      const undoBtn   = document.getElementById('undo-censor');
      const brushType = document.getElementById('brush-type');
      const viewport  = document.getElementById('canvas-viewport');
      const stage     = document.getElementById('stage');
      const zoomOut   = document.getElementById('zoom-out');
      const zoomIn    = document.getElementById('zoom-in');
      const zoomLbl   = document.getElementById('zoom-label');
      const canvas    = document.getElementById('censor-canvas');
      const overlay   = document.getElementById('overlay-canvas');
      const container = document.getElementById('canvas-container');

      let ctx, overlayCtx, offCanvas, offCtx;
      let isSelecting = false, startX = 0, startY = 0, undoStack = [];
      let isPanning = false, panStartX = 0, panStartY = 0, panScrollLeft = 0, panScrollTop = 0;
      let currentBrush = 'pixel';
      let activePageId = null;
      let activeThumbEl = null;
      let zoom = 1;

      function lockBody(lock){ document.documentElement.style.overflow = lock ? 'hidden' : ''; }

      function setupHiDPI(c, w, h){
        const ratio = Math.max(window.devicePixelRatio || 1, 1);
        c.width  = Math.floor(w * ratio);
        c.height = Math.floor(h * ratio);
        c.style.width  = w + 'px';
        c.style.height = h + 'px';
        const cctx = c.getContext('2d');
        cctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        return cctx;
      }

      function setZoom(z){
        const ZMIN = 0.2, ZMAX = 6;
        zoom = Math.max(ZMIN, Math.min(ZMAX, z));
        if (stage) stage.style.setProperty('--zoom', zoom);
        if (zoomLbl) zoomLbl.textContent = Math.round(zoom * 100) + '%';
      }

      function clearOverlay(){
        if (!overlayCtx) return;
        overlayCtx.save();
        overlayCtx.setTransform(1,0,0,1,0,0);
        overlayCtx.clearRect(0, 0, overlay.width, overlay.height);
        overlayCtx.restore();
      }

      function dpr(){
        const cssW = parseFloat(canvas.style.width || canvas.width);
        return cssW ? (canvas.width / cssW) : (window.devicePixelRatio || 1);
      }

      function logicalSize(){
        return {
          w: parseFloat(canvas.style.width)  || canvas.width  / dpr(),
          h: parseFloat(canvas.style.height) || canvas.height / dpr()
        };
      }

      function getPos(e){
        const r = overlay.getBoundingClientRect();
        const x = (e.clientX - r.left) / zoom;
        const y = (e.clientY - r.top) / zoom;
        return { x, y };
      }

      function openModal(imageUrl, thumbEl){
        if (!modal) return;

        activeThumbEl = thumbEl || null;
        modal.hidden = false;
        lockBody(true);

        const img = new Image();
        img.crossOrigin = 'anonymous';
        img.src = imageUrl;

        img.onload = () => {
          const maxW = Math.min(window.innerWidth * .98, 1400);
          const maxH = Math.min(window.innerHeight * .88, 900);
          const scale = Math.min(maxW / img.width, maxH / img.height, 1);
          const w = Math.floor(img.width * scale);
          const h = Math.floor(img.height * scale);

          if (container) {
            container.style.width = w + 'px';
            container.style.height = h + 'px';
          }

          ctx        = setupHiDPI(canvas,  w, h);
          overlayCtx = setupHiDPI(overlay, w, h);

          offCanvas = document.createElement('canvas');
          offCanvas.width = w;
          offCanvas.height = h;
          offCtx = offCanvas.getContext('2d');
          offCtx.drawImage(img, 0, 0, w, h);

          ctx.clearRect(0, 0, w, h);
          ctx.drawImage(img, 0, 0, w, h);
          overlayCtx.clearRect(0, 0, w, h);

          undoStack = [canvas.toDataURL()];

          canvas.addEventListener('mousedown', startSelect);
          canvas.addEventListener('mousemove', updateSelection);
          canvas.addEventListener('mouseup', finishSelect);
        };

        currentBrush = brushType ? brushType.value : 'pixel';
        if (brushType) {
          brushType.onchange = () => currentBrush = brushType.value;
        }

        document.addEventListener('keydown', escHandler);
        setZoom(1);
        if (viewport) {
          viewport.scrollTop = 0;
          viewport.scrollLeft = 0;
        }
      }

      function escHandler(e){
        if (e.key === 'Escape' && !modal.hidden) closeModal();
      }

      function closeModal(){
        if (!modal) return;
        modal.hidden = true;
        lockBody(false);

        canvas.removeEventListener('mousedown', startSelect);
        canvas.removeEventListener('mousemove', updateSelection);
        canvas.removeEventListener('mouseup', finishSelect);
        document.removeEventListener('keydown', escHandler);

        ctx = overlayCtx = offCtx = null;
        isSelecting = false;
        isPanning = false;
      }

      function isLeftButton(e){
        return e.button === 0 || (typeof e.buttons === 'number' && (e.buttons & 1) === 1);
      }

      function isRightButton(e){
        return e.button === 2 || (typeof e.buttons === 'number' && (e.buttons & 2) === 2);
      }

      function startSelect(e){
        if (isRightButton(e)) {
          e.preventDefault();
          isPanning = true;
          panStartX = e.clientX;
          panStartY = e.clientY;
          panScrollLeft = viewport ? viewport.scrollLeft : 0;
          panScrollTop = viewport ? viewport.scrollTop : 0;
          clearOverlay();
          return;
        }

        if (!isLeftButton(e)) return;

        e.preventDefault();
        isSelecting = true;
        const p = getPos(e);
        startX = p.x;
        startY = p.y;
      }

      function updateSelection(e){
        if (isPanning) {
          e.preventDefault();
          if (viewport) {
            viewport.scrollLeft = panScrollLeft - (e.clientX - panStartX);
            viewport.scrollTop  = panScrollTop  - (e.clientY - panStartY);
          }
          return;
        }

        if (!isSelecting) return;

        const p = getPos(e);
        const x = Math.min(startX, p.x);
        const y = Math.min(startY, p.y);
        const w = Math.abs(p.x - startX);
        const h = Math.abs(p.y - startY);

        clearOverlay();
        overlayCtx.setLineDash([6, 4]);
        overlayCtx.lineWidth = 2;
        overlayCtx.strokeStyle = 'rgba(255,255,0,.9)';
        overlayCtx.strokeRect(x + .5, y + .5, w, h);
      }

      function finishSelect(e){
        if (isPanning) {
          e.preventDefault();
          isPanning = false;
          return;
        }

        if (!isSelecting) return;
        isSelecting = false;

        const p2 = getPos(e);
        let x = Math.min(startX, p2.x);
        let y = Math.min(startY, p2.y);
        let w = Math.abs(p2.x - startX);
        let h = Math.abs(p2.y - startY);

        if (w < 2 || h < 2) {
          clearOverlay();
          return;
        }

        const { w: W, h: H } = logicalSize();
        x = Math.max(0, x);
        y = Math.max(0, y);
        if (x + w > W) w = W - x;
        if (y + h > H) h = H - y;

        if (currentBrush === 'pixel') {
          const scale = dpr();
          const sx = Math.round(x * scale);
          const sy = Math.round(y * scale);
          const sw = Math.round(w * scale);
          const sh = Math.round(h * scale);

          const temp = document.createElement('canvas');
          temp.width = sw;
          temp.height = sh;
          const tctx = temp.getContext('2d');
          tctx.drawImage(canvas, sx, sy, sw, sh, 0, 0, sw, sh);

          const blur = Math.max(2, Math.floor(Math.min(sw, sh) / 16));
          tctx.filter = `blur(${blur}px)`;
          tctx.drawImage(temp, 0, 0);

          ctx.drawImage(temp, 0, 0, sw, sh, x, y, w, h);
        } else {
          ctx.fillStyle = '#000';
          ctx.fillRect(x, y, w, h);
        }

        clearOverlay();
        undoStack.push(canvas.toDataURL());
      }

      viewport?.addEventListener('wheel', (e) => {
        e.preventDefault();

        const rect = viewport.getBoundingClientRect();
        const mx = e.clientX - rect.left + viewport.scrollLeft;
        const my = e.clientY - rect.top + viewport.scrollTop;

        const oldZoom = zoom;
        const factor  = (e.deltaY < 0) ? 1.15 : (1 / 1.15);
        setZoom(zoom * factor);

        const nx = (mx / oldZoom) * zoom;
        const ny = (my / oldZoom) * zoom;
        viewport.scrollLeft = nx - (e.clientX - rect.left);
        viewport.scrollTop  = ny - (e.clientY - rect.top);
      }, { passive: false });

      viewport?.addEventListener('contextmenu', (e) => {
        e.preventDefault();
      });

      zoomOut?.addEventListener('click', () => setZoom(zoom / 1.15));
      zoomIn?.addEventListener('click', () => setZoom(zoom * 1.15));

      undoBtn?.addEventListener('click', () => {
        if (undoStack.length <= 1) return;
        undoStack.pop();
        const img = new Image();
        img.src = undoStack.at(-1);
        img.onload = () => {
          ctx.clearRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(img, 0, 0);
        };
      });

      cancelBtn?.addEventListener('click', closeModal);

      saveBtn?.addEventListener('click', () => {
        const dataURL = canvas.toDataURL();

        fetch(urlFromTpl(censorTpl, activePageId), {
          method: 'POST',
          headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
            'X-CSRFToken': csrfToken
          },
          body: `editedImage=${encodeURIComponent(dataURL)}`
        })
        .then(r => r.json())
        .then(data => {
          if (data.success && activeThumbEl) {
            const img = activeThumbEl.querySelector('img.thumb-img');
            if (img) img.src = data.url;

            const oldStatus = activeThumbEl.querySelector('.thumb-status');
            if (oldStatus) {
              oldStatus.outerHTML = `
                <span class="thumb-status thumb-status--censored">
                  <span class="thumb-status__icon">◐</span>
                  <span class="thumb-status__text">Есть цензура</span>
                </span>
              `;
            }
          }
          closeModal();
        })
        .catch(() => closeModal());
      });

      getThumbs().forEach(el => {
        bindThumb(el);
        makeDraggable(el);
      });

      refreshPageLabels();
      renderEmptySlots();

      window.openModal = openModal;
    });
  }
})();
