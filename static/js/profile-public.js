(function () {
  function onReady(fn) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fn, { once: true });
    } else {
      fn();
    }
  }

  function initProfileTheme() {
    const wrapper = document.querySelector('.profile-wrapper');
    const bgColor =
      wrapper?.dataset?.profileBgColor || document.body?.dataset?.profileBgColor || '';

    if (/^#[0-9a-fA-F]{6}$/.test(bgColor || '')) {
      document.documentElement.style.setProperty('--profile-bg-color', bgColor);
    }
  }

  function initRatings() {
    document.querySelectorAll('.vp-stars').forEach((el) => {
      const dataScore = parseFloat(el.dataset.score || '');
      const cssRating = parseFloat(
        getComputedStyle(el).getPropertyValue('--rating') || ''
      );

      const score = Number.isFinite(dataScore)
        ? dataScore
        : Number.isFinite(cssRating)
          ? cssRating
          : null;

      if (score !== null) {
        el.style.setProperty('--rating', String(score));
      }
    });
  }

  function initProfileTabs() {
    const buttons = Array.from(document.querySelectorAll('[data-profile-tab]'));
    const panes = Array.from(document.querySelectorAll('[data-profile-pane]'));

    if (!buttons.length || !panes.length) return;

    const hasTab = (name) => buttons.some((btn) => btn.dataset.profileTab === name);

    const activateTab = (name) => {
      buttons.forEach((btn) => {
        const active = btn.dataset.profileTab === name;
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-selected', active ? 'true' : 'false');
      });

      panes.forEach((pane) => {
        const active = pane.dataset.profilePane === name;
        pane.hidden = !active;
        pane.classList.toggle('is-active', active);
      });
    };

    buttons.forEach((btn) => {
      btn.addEventListener('click', () => {
        activateTab(btn.dataset.profileTab);
      });
    });

    const hash = window.location.hash.replace('#profile-tab-', '');
    if (hash && hasTab(hash)) {
      activateTab(hash);
    } else {
      activateTab('products');
    }

    window.addEventListener('hashchange', () => {
      const nextHash = window.location.hash.replace('#profile-tab-', '');
      if (nextHash && hasTab(nextHash)) {
        activateTab(nextHash);
      }
    });
  }

  function initProductFilters() {
    const grid = document.querySelector('.art-grid');
    if (!grid) return;

    const q = (sel, root = document) => root.querySelector(sel);
    const qq = (sel, root = document) => Array.from(root.querySelectorAll(sel));

    const tabButtons = qq('.pp-tab');
    const searchInput = q('#pp-search-input');
    const sortSelect = q('#pp-sort');
    const statusSelect = q('#pp-status');
    const cards = qq('.tp-card, .pp-card, .art-card', grid);

    if (!cards.length) return;

    function getCardType(card) {
      if (card.dataset.type) return card.dataset.type;
      if (card.classList.contains('art-card')) return 'art';
      return 'text';
    }

    function setTabFilter(key) {
      cards.forEach((card) => {
        const type = getCardType(card);

        const show =
          key === 'all' ||
          (key === 'texts' && type === 'text') ||
          (key === 'artworks' && type === 'art') ||
          (key === 'lessons' && type === 'lesson');

        card.dataset.tabVisible = show ? '1' : '0';
      });
    }

    function sortValue(card, mode) {
      const num = (v) => Number(v) || 0;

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
    }

    function applyFilters() {
      const term = (searchInput?.value || '').trim().toLowerCase();
      const status = statusSelect?.value || '';
      const mode = sortSelect?.value || '-updated';

      const visible = [];

      cards.forEach((card) => {
        const byTab = card.dataset.tabVisible !== '0';
        const title = (card.dataset.title || '').toLowerCase();
        const cardStatus = card.dataset.status || '';

        const match =
          byTab &&
          (!term || title.includes(term)) &&
          (!status || cardStatus === status);

        card.style.display = match ? '' : 'none';
        if (match) visible.push(card);
      });

      visible.sort((a, b) => {
        const ka = sortValue(a, mode);
        const kb = sortValue(b, mode);

        if (ka < kb) return -1;
        if (ka > kb) return 1;
        return 0;
      });

      visible.forEach((card) => grid.appendChild(card));
    }

    function activateProductTab(key) {
      tabButtons.forEach((btn) => {
        const active = btn.dataset.tab === key;
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-selected', active ? 'true' : 'false');
      });

      setTabFilter(key);
      applyFilters();
    }

    tabButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        activateProductTab(btn.dataset.tab);
      });
    });

    [searchInput, sortSelect, statusSelect].forEach((el) => {
      if (!el) return;
      el.addEventListener('input', applyFilters);
      el.addEventListener('change', applyFilters);
    });

    activateProductTab('all');
  }

  onReady(() => {
    initProfileTheme();
    initRatings();
    initProfileTabs();
    initProductFilters();
  });
})();

document.addEventListener('DOMContentLoaded', () => {
  const modal = document.getElementById('gift-send-modal');
  if (!modal) return;

  const openBtn = document.querySelector('[data-open-gift-send-modal]');
  const closeBtns = modal.querySelectorAll('[data-close-gift-send-modal]');
  const items = modal.querySelectorAll('[data-gift-send-item]');
  const hiddenInput = document.getElementById('gift-template-id');

  const selectedTitle = document.getElementById('gift-selected-title');
  const selectedRarity = document.getElementById('gift-selected-rarity');
  const selectedAmount = document.getElementById('gift-selected-amount');
  const selectedThumb = document.getElementById('gift-selected-thumb');

  function openModal() {
    modal.hidden = false;
    document.body.style.overflow = 'hidden';
  }

  function closeModal() {
    modal.hidden = true;
    document.body.style.overflow = '';
  }

  function renderSelectedCard({ title, rarity, rarityCode, amount, img }) {
    selectedTitle.textContent = title;
    selectedRarity.textContent = rarity;
    selectedRarity.className = `gift-send-rarity rarity-${rarityCode}`;
    selectedAmount.textContent = `×${amount}`;

    if (img) {
      selectedThumb.innerHTML = `<img src="${img}" alt="${title}" id="gift-selected-img">`;
    } else {
      selectedThumb.innerHTML = `<span class="gift-send-selected__placeholder" id="gift-selected-placeholder">🎁</span>`;
    }
  }

  openBtn?.addEventListener('click', openModal);
  closeBtns.forEach(btn => btn.addEventListener('click', closeModal));

  modal.addEventListener('click', (e) => {
    if (e.target === modal) closeModal();
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !modal.hidden) {
      closeModal();
    }
  });

  items.forEach(item => {
    item.addEventListener('click', () => {
      items.forEach(x => x.classList.remove('is-selected'));
      item.classList.add('is-selected');

      const data = {
        title: item.dataset.title || 'Подарок',
        rarity: item.dataset.rarity || 'Подарок',
        rarityCode: item.dataset.rarityCode || 'common',
        amount: item.dataset.amount || '1',
        img: item.dataset.img || ''
      };

      hiddenInput.value = item.dataset.templateId || '';
      renderSelectedCard(data);
      closeModal();
    });
  });
});
