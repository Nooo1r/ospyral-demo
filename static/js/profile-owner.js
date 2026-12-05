(function () {
  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.vp-stars[data-score]').forEach((el) => {
      const s = parseFloat(el.dataset.score || '0');
      if (!Number.isNaN(s)) {
        el.style.setProperty('--rating', s.toFixed(1));
      }
    });
  });
})();

(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const grid = document.querySelector('.art-grid');
    if (!grid) return;

    const $ = (s, r = document) => r.querySelector(s);
    const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

    const tabs = $$('.pp-tab');
    const search = $('#pp-search-input');
    const selStatus = $('#pp-status');
    const selSort = $('#pp-sort');
    const cards = $$('.pp-card, .art-card', grid);

    function setTabFlag(key) {
      cards.forEach((c) => {
        const t = c.dataset.type || (c.classList.contains('art-card') ? 'art' : 'text');
        const show =
          key === 'all' ||
          (key === 'texts' && t === 'text') ||
          (key === 'artworks' && t === 'art') ||
          (key === 'lessons' && t === 'lesson');

        c.dataset._tabShow = show ? '1' : '0';
      });
    }

    function applyFilters() {
      const q = (search?.value || '').trim().toLowerCase();
      const st = selStatus?.value || '';
      const mode = selSort?.value || '-updated';

      const visible = [];

      cards.forEach((card) => {
        const byTab = card.dataset._tabShow !== '0';
        const title = (card.dataset.title || '').toLowerCase();
        const status = card.dataset.status || '';
        const match = byTab && (!q || title.includes(q)) && (!st || status === st);

        card.style.display = match ? '' : 'none';
        if (match) visible.push(card);
      });

      const num = (v) => Number(v) || 0;

      const getKey = (card) => {
        switch (mode) {
          case 'title':
            return (card.dataset.title || '').toLowerCase();
          case '-sales':
            return -num(card.dataset.sales);
          case 'price':
            return num(card.dataset.price);
          case '-price':
            return -num(card.dataset.price);
          case '-updated':
          default:
            return -(new Date(card.dataset.updated || 0).getTime() || 0);
        }
      };

      visible.sort((a, b) => {
        const ka = getKey(a);
        const kb = getKey(b);
        if (ka < kb) return -1;
        if (ka > kb) return 1;
        return 0;
      });

      visible.forEach((card) => grid.appendChild(card));
    }

    function switchTab(key) {
      tabs.forEach((btn) => {
        const isActive = btn.dataset.tab === key;
        btn.classList.toggle('is-active', isActive);
        btn.setAttribute('aria-selected', String(isActive));
      });

      setTabFlag(key);
      applyFilters();
    }

    tabs.forEach((btn) => {
      btn.addEventListener('click', () => switchTab(btn.dataset.tab));
    });

    [search, selStatus, selSort].forEach((el) => {
      el && el.addEventListener('input', applyFilters);
      el && el.addEventListener('change', applyFilters);
    });

    switchTab('all');
  });
})();

(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const tabButtons = document.querySelectorAll('[data-profile-tab]');
    const tabPanes = document.querySelectorAll('[data-profile-pane]');

    if (!tabButtons.length || !tabPanes.length) return;

    const activateTab = (name) => {
      tabButtons.forEach((btn) => {
        const isActive = btn.dataset.profileTab === name;
        btn.classList.toggle('is-active', isActive);
        btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
      });

      tabPanes.forEach((pane) => {
        const isActive = pane.dataset.profilePane === name;
        pane.hidden = !isActive;
        pane.classList.toggle('is-active', isActive);
      });

      try {
        localStorage.setItem('profile-active-tab', name);
      } catch (_) {}
    };

    tabButtons.forEach((btn) => {
      btn.addEventListener('click', () => activateTab(btn.dataset.profileTab));
    });

    try {
      const savedTab = localStorage.getItem('profile-active-tab');
      if (savedTab && [...tabButtons].some((btn) => btn.dataset.profileTab === savedTab)) {
        activateTab(savedTab);
      } else {
        activateTab('products');
      }
    } catch (_) {
      activateTab('products');
    }
  });
})();

(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const root = document.documentElement;
    const body = document.body;
    const wrapper = document.querySelector('.profile-wrapper');
    const heroCard = document.querySelector('.profile-hero-card');
    const colorInputs = Array.from(document.querySelectorAll('input[name="theme-bg_color"]'));
    
    colorInputs.forEach(input => {
      input.addEventListener('change', () => {
        if (input.checked && /^#[0-9a-fA-F]{6}$/.test(input.value || '')) {
          root.style.setProperty('--profile-bg-color', input.value);
        }
      });
    });

    if (!wrapper || !heroCard) return;

    const initialBgColor =
      wrapper?.dataset.profileBgColor || body?.dataset.profileBgColor || '';
    if (/^#[0-9a-fA-F]{6}$/.test(initialBgColor || '')) {
      root.style.setProperty('--profile-bg-color', initialBgColor);
    }

    const themeInputs = Array.from(document.querySelectorAll('input[name="theme-active_theme"]'));
    const bgInputs = Array.from(document.querySelectorAll('input[name="theme-active_background"]'));
    
    const profileBg = document.querySelector('.profile-background');

    function mapThemeToBackground(themeClass) {
      if (themeClass === 'theme--vip-gold') return 'bg--vip-gold';
      if (themeClass === 'theme--vip-star') return 'bg--vip-star';
      if (themeClass === 'theme--vip-galaxy') return 'bg--vip-galaxy';
      return '';
    }

    function getThemeClass(input) {
      const label = document.querySelector(`label[for="${input.id}"]`);
      if (!label) return '';

      const classes = Array.from(label.classList);
      return classes.find(cls => cls.startsWith('theme--')) || '';
    }

    function applyThemePreview() {
      const checked = themeInputs.find(i => i.checked);
      if (!checked) return;

      Array.from(wrapper.classList).forEach(cls => {
        if (cls.startsWith('theme--')) {
          wrapper.classList.remove(cls);
        }
      });

      if (profileBg) {
        Array.from(profileBg.classList).forEach(cls => {
          if (cls.startsWith('bg--vip-')) {
            profileBg.classList.remove(cls);
          }
        });
      }

      const themeClass = getThemeClass(checked);
      if (themeClass) {
        wrapper.classList.add(themeClass);

        const bgClass = mapThemeToBackground(themeClass);
        if (bgClass && profileBg) {
          profileBg.classList.add(bgClass);
        }
      }
      if (typeof window.initVipBackgrounds === 'function') {
        window.initVipBackgrounds();
      }

    }

    
    function getBackgroundClass(input) {
      const label = input.closest('label');
      const preview = label ? label.querySelector('.profile-bg-card__preview') : null;
      if (!preview) return '';

      const classes = Array.from(preview.classList);
      return classes.find(cls => cls.startsWith('bg--')) || '';
    }

    function applyBackgroundPreview() {
      const checkedTheme = themeInputs.find(i => i.checked);
      const themeClass = checkedTheme ? getThemeClass(checkedTheme) : '';
      const vipBgClass = mapThemeToBackground(themeClass);

      if (vipBgClass && profileBg) {
        Array.from(profileBg.classList).forEach(cls => {
          if (cls.startsWith('bg--')) {
            profileBg.classList.remove(cls);
          }
        });
        profileBg.classList.add(vipBgClass);
        return;
      }

      const checked = bgInputs.find(i => i.checked);
      if (!checked) return;

      Array.from(heroCard.classList).forEach(cls => {
        if (cls.startsWith('bg--')) {
          heroCard.classList.remove(cls);
        }
      });

      heroCard.style.removeProperty('--profile-card-bg-image');

      const bgClass = getBackgroundClass(checked);
      if (bgClass) {
        heroCard.classList.add(bgClass);
      }

      const label = checked.closest('label');
      const preview = label ? label.querySelector('.profile-bg-card__preview') : null;
      const inlineBg = preview ? preview.style.backgroundImage : '';
      if (inlineBg) {
        heroCard.style.backgroundImage = inlineBg;
      } else {
        heroCard.style.removeProperty('background-image');
      }
    }

    themeInputs.forEach(input => {
      input.addEventListener('change', applyThemePreview);
    });

    bgInputs.forEach(input => {
      input.addEventListener('change', applyBackgroundPreview);
    });

    applyThemePreview();
    applyBackgroundPreview();
  });
})();

(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const editBtn = document.getElementById('edit-profile-btn');
    const editPanel = document.getElementById('profile-edit');
    const closeBtn = document.getElementById('close-edit-btn');

    if (!editBtn || !editPanel) return;

    const openEditor = () => {
      editPanel.hidden = false;
      editPanel.classList.add('is-open');
      document.body.classList.add('profile-edit-open');
    };

    const closeEditor = () => {
      editPanel.classList.remove('is-open');
      editPanel.hidden = true;
      document.body.classList.remove('profile-edit-open');
    };

    editBtn.addEventListener('click', openEditor);
    closeBtn && closeBtn.addEventListener('click', closeEditor);

    editPanel.addEventListener('click', (e) => {
      if (e.target === editPanel) {
        closeEditor();
      }
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !editPanel.hidden) {
        closeEditor();
      }
    });
  });
})();

(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const $ = (s, r = document) => r.querySelector(s);

    const dlg = $('#avatar-modal');
    const btnOpen = $('#open-avatar-modal');
    const btnClose = dlg ? dlg.querySelector('.avatar-close') : null;
    const btnCancel = $('#avatar-cancel');
    const btnUpload = $('#avatar-upload');
    const btnDeleteAvatar = $('#delete-avatar-btn');
    const btnRemoveTemp = $('#avatar-remove-temp');

    const input = $('#avatar-file');
    const drop = $('#avatarDrop');
    const cropWrap = $('#avatarCrop');
    const stage = $('#avatarCropStage');
    const cropImg = $('#avatarCropImg');
    const cropBox = $('#avatarCropBox');
    const preview = $('#avatar-preview');

    const cropXInput = $('#avatarCropX');
    const cropYInput = $('#avatarCropY');
    const cropSizeInput = $('#avatarCropSize');
    const cropDWInput = $('#avatarCropDW');
    const cropDHInput = $('#avatarCropDH');

    const avatarImg = document.querySelector('.profile-avatar');
    const editorAvatar = document.querySelector('.profile-avatar-editor__img');

    if (!dlg || !btnOpen || !input || !drop || !cropWrap || !stage || !cropImg || !cropBox || !preview) {
      return;
    }

    function getCsrfToken() {
      const tokenInput = document.querySelector('input[name="csrfmiddlewaretoken"]');
      return tokenInput ? tokenInput.value : null;
    }

    let currentFile = null;
    let objectUrl = null;
    let dragging = false;
    let resizing = false;
    let resizeHandle = null;

    let startX = 0;
    let startY = 0;
    let startLeft = 0;
    let startTop = 0;
    let startSize = 0;

    function revokeObjectUrl() {
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
        objectUrl = null;
      }
    }

    function resetCropState() {
      currentFile = null;
      dragging = false;
      resizing = false;
      resizeHandle = null;

      if (input) input.value = '';

      revokeObjectUrl();

      cropImg.removeAttribute('src');
      preview.removeAttribute('src');

      cropWrap.hidden = true;
      drop.classList.remove('is-dragover');

      cropBox.style.left = '0px';
      cropBox.style.top = '0px';
      cropBox.style.width = '0px';
      cropBox.style.height = '0px';

      if (cropXInput) cropXInput.value = '';
      if (cropYInput) cropYInput.value = '';
      if (cropSizeInput) cropSizeInput.value = '';
      if (cropDWInput) cropDWInput.value = '';
      if (cropDHInput) cropDHInput.value = '';
    }

    function closeDlg() {
      if (typeof dlg.close === 'function') dlg.close();
      resetCropState();
    }

    function clamp(value, min, max) {
      return Math.min(Math.max(value, min), max);
    }

    function getImageRect() {
      const stageW = stage.clientWidth || 1;
      const stageH = stage.clientHeight || 1;
      const naturalW = cropImg.naturalWidth || 1;
      const naturalH = cropImg.naturalHeight || 1;

      const imageRatio = naturalW / naturalH;
      const stageRatio = stageW / stageH;

      let drawW, drawH, offsetX, offsetY;

      if (imageRatio > stageRatio) {
        drawW = stageW;
        drawH = stageW / imageRatio;
        offsetX = 0;
        offsetY = (stageH - drawH) / 2;
      } else {
        drawH = stageH;
        drawW = stageH * imageRatio;
        offsetY = 0;
        offsetX = (stageW - drawW) / 2;
      }

      return {
        x: offsetX,
        y: offsetY,
        width: drawW,
        height: drawH,
      };
    }

    function updateHiddenCropFields() {
      const imageRect = getImageRect();

      const left = parseFloat(cropBox.style.left || '0') || 0;
      const top = parseFloat(cropBox.style.top || '0') || 0;
      const size = parseFloat(cropBox.style.width || '0') || 0;

      const cropX = left - imageRect.x;
      const cropY = top - imageRect.y;

      if (cropXInput) cropXInput.value = String(Math.round(cropX));
      if (cropYInput) cropYInput.value = String(Math.round(cropY));
      if (cropSizeInput) cropSizeInput.value = String(Math.round(size));
      if (cropDWInput) cropDWInput.value = String(Math.round(imageRect.width));
      if (cropDHInput) cropDHInput.value = String(Math.round(imageRect.height));
    }

    function updatePreview() {
      if (!cropImg.src) {
        preview.removeAttribute('src');
        preview.style.transform = '';
        preview.style.width = '';
        preview.style.height = '';
        return;
      }

      const naturalW = cropImg.naturalWidth || 1;
      const naturalH = cropImg.naturalHeight || 1;
      const imageRect = getImageRect();

      const left = parseFloat(cropBox.style.left || '0') || 0;
      const top = parseFloat(cropBox.style.top || '0') || 0;
      const size = parseFloat(cropBox.style.width || '0') || 1;

      const cropX = left - imageRect.x;
      const cropY = top - imageRect.y;

      const scaleX = naturalW / imageRect.width;
      const scaleY = naturalH / imageRect.height;

      const cropRealW = size * scaleX;
      const cropRealH = size * scaleY;
      const cropRealX = cropX * scaleX;
      const cropRealY = cropY * scaleY;

      const previewSize =
        preview.parentElement ? preview.parentElement.clientWidth || 200 : 200;

      const shownW = naturalW * (previewSize / cropRealW);
      const shownH = naturalH * (previewSize / cropRealH);
      const offsetX = cropRealX * (previewSize / cropRealW);
      const offsetY = cropRealY * (previewSize / cropRealH);

      preview.src = cropImg.src;
      preview.style.width = `${shownW}px`;
      preview.style.height = `${shownH}px`;
      preview.style.maxWidth = 'none';
      preview.style.maxHeight = 'none';
      preview.style.transform = `translate(${-offsetX}px, ${-offsetY}px)`;
      preview.style.transformOrigin = 'top left';

      updateHiddenCropFields();
    }

    function setCropBox(left, top, size) {
      const imageRect = getImageRect();

      const maxSize = Math.min(imageRect.width, imageRect.height);
      const finalSize = clamp(size, 80, maxSize);

      const finalLeft = clamp(left, imageRect.x, imageRect.x + imageRect.width - finalSize);
      const finalTop = clamp(top, imageRect.y, imageRect.y + imageRect.height - finalSize);

      cropBox.style.left = `${finalLeft}px`;
      cropBox.style.top = `${finalTop}px`;
      cropBox.style.width = `${finalSize}px`;
      cropBox.style.height = `${finalSize}px`;

      updatePreview();
    }


    function initCropBox() {
      const imageRect = getImageRect();
      const size = Math.floor(Math.min(imageRect.width, imageRect.height) * 0.62);
      const left = Math.floor(imageRect.x + (imageRect.width - size) / 2);
      const top = Math.floor(imageRect.y + (imageRect.height - size) / 2);
      setCropBox(left, top, size);
    }

    function loadFile(file) {
      if (!file) return;

      const allowedTypes = ['image/png', 'image/jpeg', 'image/webp'];
      if (file.type && !allowedTypes.includes(file.type)) {
        alert('Допустимы только PNG, JPG, JPEG, WEBP');
        return;
      }

      currentFile = file;
      revokeObjectUrl();
      objectUrl = URL.createObjectURL(file);

      cropImg.onload = () => {
        cropWrap.hidden = false;
        initCropBox();
      };

      cropImg.src = objectUrl;
    }

    btnOpen.addEventListener('click', () => {
      if (typeof dlg.showModal === 'function') dlg.showModal();
    });

    btnClose && btnClose.addEventListener('click', closeDlg);
    btnCancel && btnCancel.addEventListener('click', closeDlg);
    btnRemoveTemp && btnRemoveTemp.addEventListener('click', resetCropState);

    input.addEventListener('change', () => {
      const f = input.files && input.files[0];
      if (f) loadFile(f);
    });

    ['dragenter', 'dragover'].forEach((eventName) => {
      drop.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        drop.classList.add('is-dragover');
      });
    });

    ['dragleave', 'dragend', 'drop'].forEach((eventName) => {
      drop.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        drop.classList.remove('is-dragover');
      });
    });

    drop.addEventListener('drop', (e) => {
      const f = e.dataTransfer && e.dataTransfer.files ? e.dataTransfer.files[0] : null;
      if (f) loadFile(f);
    });

    drop.addEventListener('click', (e) => {
      if (e.target === input) return;
      input.click();
    });

    cropBox.addEventListener('mousedown', (e) => {
      const handle = e.target.closest('.handle');
      const rect = cropBox.getBoundingClientRect();

      startX = e.clientX;
      startY = e.clientY;
      startLeft = parseFloat(cropBox.style.left || '0') || 0;
      startTop = parseFloat(cropBox.style.top || '0') || 0;
      startSize = rect.width;

      if (handle) {
        resizing = true;
        resizeHandle = [...handle.classList].find((c) => c.startsWith('handle-')) || null;
      } else {
        dragging = true;
      }

      e.preventDefault();
    });

    document.addEventListener('mousemove', (e) => {
      if (!dragging && !resizing) return;

      const dx = e.clientX - startX;
      const dy = e.clientY - startY;

      if (dragging) {
        setCropBox(startLeft + dx, startTop + dy, startSize);
        return;
      }

      if (resizing) {
        let newLeft = startLeft;
        let newTop = startTop;
        let newSize = startSize;

        if (resizeHandle === 'handle-se') {
          newSize = startSize + Math.max(dx, dy);
        } else if (resizeHandle === 'handle-sw') {
          newSize = startSize + Math.max(-dx, dy);
          newLeft = startLeft + (startSize - newSize);
        } else if (resizeHandle === 'handle-ne') {
          newSize = startSize + Math.max(dx, -dy);
          newTop = startTop + (startSize - newSize);
        } else if (resizeHandle === 'handle-nw') {
          newSize = startSize + Math.max(-dx, -dy);
          newLeft = startLeft + (startSize - newSize);
          newTop = startTop + (startSize - newSize);
        }

        const imageRect = getImageRect();

        const maxAllowed = Math.min(
          imageRect.x + imageRect.width - newLeft,
          imageRect.y + imageRect.height - newTop,
          imageRect.width,
          imageRect.height
        );

        newSize = clamp(newSize, 80, maxAllowed);

        if (resizeHandle === 'handle-sw' || resizeHandle === 'handle-nw') {
          newLeft = startLeft + (startSize - newSize);
        }
        if (resizeHandle === 'handle-ne' || resizeHandle === 'handle-nw') {
          newTop = startTop + (startSize - newSize);
        }

        setCropBox(newLeft, newTop, newSize);
      }
    });

    document.addEventListener('mouseup', () => {
      dragging = false;
      resizing = false;
      resizeHandle = null;
    });

    window.addEventListener('resize', () => {
      if (!cropWrap.hidden && cropImg.src) {
        initCropBox();
      }
    });

    btnDeleteAvatar && btnDeleteAvatar.addEventListener('click', async () => {
      const deleteUrl = btnDeleteAvatar.dataset.deleteUrl || null;
      if (!deleteUrl) {
        alert('Не найден URL удаления аватара');
        return;
      }

      const csrfToken = getCsrfToken();
      if (!csrfToken) {
        alert('CSRF token не найден в DOM');
        return;
      }

      if (!confirm('Удалить аватар и вернуть стандартный?')) return;

      let res = null;
      try {
        res = await fetch(deleteUrl, {
          method: 'POST',
          credentials: 'same-origin',
          headers: {
            'X-CSRFToken': csrfToken,
            'X-Requested-With': 'XMLHttpRequest',
          },
        });
      } catch (err) {
        console.error('Delete avatar network error:', err);
        alert('Сеть недоступна');
        return;
      }

      let data = null;
      const rawText = await res.text();

      try {
        data = JSON.parse(rawText);
      } catch (_) {
        data = null;
      }

      if (!res.ok || !data || !data.ok) {
        console.error('Delete avatar failed:', res.status, rawText);
        alert((data && data.error) || 'Не удалось удалить аватар');
        return;
      }

      if (data.url) {
        avatarImg && avatarImg.setAttribute('src', data.url);
        editorAvatar && editorAvatar.setAttribute('src', data.url);
        preview && preview.setAttribute('src', data.url);
      } else {
        avatarImg && avatarImg.removeAttribute('src');
        editorAvatar && editorAvatar.removeAttribute('src');
        preview && preview.removeAttribute('src');
      }

      closeDlg();
    });

    btnUpload && btnUpload.addEventListener('click', async () => {
      if (!currentFile) {
        alert('Выберите изображение');
        return;
      }

      const uploadUrl = dlg.dataset.uploadUrl || null;
      if (!uploadUrl) {
        alert('Не найден URL загрузки аватара');
        return;
      }

      const csrfToken = getCsrfToken();
      if (!csrfToken) {
        alert('CSRF token не найден в DOM');
        return;
      }

      updateHiddenCropFields();

      const fd = new FormData();
      fd.append('avatar', currentFile);
      fd.append('crop_x', cropXInput ? cropXInput.value : '');
      fd.append('crop_y', cropYInput ? cropYInput.value : '');
      fd.append('crop_size', cropSizeInput ? cropSizeInput.value : '');
      fd.append('crop_display_w', cropDWInput ? cropDWInput.value : '');
      fd.append('crop_display_h', cropDHInput ? cropDHInput.value : '');

      let res = null;
      try {
        res = await fetch(uploadUrl, {
          method: 'POST',
          credentials: 'same-origin',
          headers: {
            'X-CSRFToken': csrfToken,
            'X-Requested-With': 'XMLHttpRequest',
          },
          body: fd,
        });
      } catch (err) {
        console.error('Upload network error:', err);
        alert('Сеть недоступна');
        return;
      }

      let data = null;
      const rawText = await res.text();

      try {
        data = JSON.parse(rawText);
      } catch (_) {
        data = null;
      }

      if (!res.ok) {
        console.error('Upload failed:', res.status, rawText);
        alert((data && data.error) || `Ошибка загрузки (${res.status})`);
        return;
      }

      if (!data || !data.ok) {
        alert((data && data.error) || 'Ошибка загрузки');
        return;
      }

      if (data.url) {
        avatarImg && avatarImg.setAttribute('src', data.url);
        editorAvatar && editorAvatar.setAttribute('src', data.url);
      }

      closeDlg();
    });
  });
})();