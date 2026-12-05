document.addEventListener('DOMContentLoaded', () => {
  const toggleButton = document.getElementById('menu-toggle');
  const sidebar = document.getElementById('sidebar');
  const backdrop = document.getElementById('sidebar-backdrop');
  const logo = document.querySelector('.rotating-icon');

  const balOsp = document.getElementById('sb-bal-osp');
  const balTon = document.getElementById('sb-bal-ton');
  const balUsdt = document.getElementById('sb-bal-usdt');

  const logoutModal = document.getElementById('logoutModal');
  const logoutForm = document.getElementById('logout-form');
  const logoutConfirmBtn = document.getElementById('logoutConfirmBtn');
  const logoutOpenBtn = document.querySelector('[data-open-logout-modal]');

  let sidebarBalanceFetchInFlight = false;
  let sidebarLastFetchAt = 0;
  let lastFocusedBeforeModal = null;

  function formatNum(val, digits = 2) {
    const n = Number(val);
    if (!Number.isFinite(n)) return '—';
    return n.toFixed(digits);
  }

  async function refreshSidebarBalances(force = false) {
    if (!balOsp && !balTon && !balUsdt) return;

    const now = Date.now();
    if (!force && now - sidebarLastFetchAt < 1500) return;
    if (sidebarBalanceFetchInFlight) return;

    sidebarBalanceFetchInFlight = true;

    try {
      const res = await fetch('/api/sidebar-wallet-summary/', {
        method: 'GET',
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
        cache: 'no-store',
      });

      if (!res.ok) return;
      const data = await res.json();

      if (balOsp) balOsp.textContent = formatNum(data.osp, 2);
      if (balTon) balTon.textContent = formatNum(data.ton, 4);
      if (balUsdt) balUsdt.textContent = formatNum(data.usdt, 2);

      sidebarLastFetchAt = now;
    } catch (e) {
      console.warn('Sidebar balance refresh failed:', e);
    } finally {
      sidebarBalanceFetchInFlight = false;
    }
  }

  function spinLogo() {
    if (!logo) return;
    logo.classList.remove('spin-once');
    void logo.offsetWidth;
    logo.classList.add('spin-once');
  }

  function setSidebarOpen(nextExpanded) {
    if (!sidebar || !toggleButton) return;

    sidebar.classList.toggle('active', nextExpanded);
    toggleButton.setAttribute('aria-expanded', String(nextExpanded));

    if (backdrop) {
      backdrop.hidden = !nextExpanded;
    }

    if (nextExpanded) {
      refreshSidebarBalances(true);
      spinLogo();
    } else {
      toggleButton.style.right = '-60px';
    }
  }

  document.addEventListener('mousemove', (e) => {
    if (!toggleButton || !sidebar) return;
    const screenWidth = window.innerWidth;
    const mouseX = e.clientX;

    if (mouseX > screenWidth - 100) {
      toggleButton.style.right = '10px';
    } else if (!sidebar.classList.contains('active')) {
      toggleButton.style.right = '-60px';
    }
  });

  toggleButton?.addEventListener('click', (e) => {
    e.stopPropagation();
    const expanded = toggleButton.getAttribute('aria-expanded') === 'true';
    setSidebarOpen(!expanded);
  });

  backdrop?.addEventListener('click', () => {
    setSidebarOpen(false);
  });

  document.addEventListener('click', (e) => {
    if (!sidebar || !toggleButton) return;
    const isInside = sidebar.contains(e.target) || toggleButton.contains(e.target);
    if (!isInside && sidebar.classList.contains('active')) {
      setSidebarOpen(false);
    }
  });

  function openLogoutModal() {
    if (!logoutModal) return;
    lastFocusedBeforeModal = document.activeElement;
    logoutModal.setAttribute('aria-hidden', 'false');
    document.documentElement.classList.add('logout-modal-open');
    document.body.classList.add('logout-modal-open');
    setSidebarOpen(false);
    window.setTimeout(() => logoutConfirmBtn?.focus(), 0);
  }

  function closeLogoutModal() {
    if (!logoutModal) return;
    logoutModal.setAttribute('aria-hidden', 'true');
    document.documentElement.classList.remove('logout-modal-open');
    document.body.classList.remove('logout-modal-open');
    if (lastFocusedBeforeModal && typeof lastFocusedBeforeModal.focus === 'function') {
      lastFocusedBeforeModal.focus();
    }
  }

  logoutOpenBtn?.addEventListener('click', (e) => {
    e.preventDefault();
    openLogoutModal();
  });

  logoutModal?.addEventListener('click', (e) => {
    if (e.target.closest('[data-close-logout-modal]')) {
      closeLogoutModal();
    }
  });

  logoutConfirmBtn?.addEventListener('click', () => {
    if (!logoutForm) return;
    const nextInput = logoutForm.querySelector('input[name="next"]');
    if (nextInput) {
      nextInput.value = window.location.pathname + window.location.search + window.location.hash;
    }
    logoutForm.submit();
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (logoutModal && logoutModal.getAttribute('aria-hidden') === 'false') {
        closeLogoutModal();
        return;
      }

      if (sidebar?.classList.contains('active')) {
        setSidebarOpen(false);
      }
    }
  });

  window.addEventListener('pageshow', () => {
    refreshSidebarBalances(true);
  });

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') {
      refreshSidebarBalances(false);
    }
  });
});