(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const sidebar  = document.getElementById('sidebar');
    const toggle   = document.getElementById('menu-toggle');
    const logo     = document.querySelector('.rotating-icon');
    const backdrop = document.getElementById('sidebar-backdrop');

    if (!toggle || !sidebar || !backdrop) return;

    const PROX_X = 110;
    const PROX_Y = 70;
    const EDGE_TAP_PX = 24;
    const SWIPE_OPEN_DX = 48;
    const SWIPE_CLOSE_DX = 56;

    let open = false;

    function syncState() {
      sidebar.classList.toggle('active', open);
      backdrop.hidden = !open;
      backdrop.setAttribute('aria-hidden', open ? 'false' : 'true');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      document.documentElement.classList.toggle('sidebar-open', open);
      document.body.classList.toggle('sidebar-open', open);

      if (open) {
        toggle.classList.add('menu-toggle--visible');
      } else {
        toggle.classList.remove('menu-toggle--visible');
      }
    }

    function spinLogo() {
      if (!logo) return;
      logo.classList.remove('spin-once');
      void logo.offsetWidth;
      logo.classList.add('spin-once');
    }

    function setOpen(next) {
      if (open === next) return;
      open = next;
      syncState();
      if (open) spinLogo();
    }

    function toggleSidebar() {
      setOpen(!open);
    }

    toggle.addEventListener('click', toggleSidebar);
    backdrop.addEventListener('click', () => setOpen(false));

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && open) {
        setOpen(false);
      }
    });

    document.addEventListener('mousemove', (e) => {
      if (open) return;

      const nearRight = (window.innerWidth - e.clientX) <= PROX_X;
      const nearTop = e.clientY <= PROX_Y;

      if (nearRight && nearTop) {
        toggle.classList.add('menu-toggle--visible');
      } else {
        toggle.classList.remove('menu-toggle--visible');
      }
    });

    const touchState = {
      active: false,
      startX: 0,
      startY: 0,
      moved: false,
    };

    document.addEventListener('touchstart', (e) => {
      const t = e.touches && e.touches[0];
      if (!t) return;

      const startNearEdge = (window.innerWidth - t.clientX) <= EDGE_TAP_PX;
      const insideSidebar = sidebar.contains(e.target);
      const onToggle = toggle.contains(e.target);

      if ((open && insideSidebar) || onToggle || startNearEdge) {
        touchState.active = true;
        touchState.startX = t.clientX;
        touchState.startY = t.clientY;
        touchState.moved = false;
      } else {
        touchState.active = false;
      }
    }, { passive: true });

    document.addEventListener('touchmove', (e) => {
      if (!touchState.active) return;

      const t = e.touches && e.touches[0];
      if (!t) return;

      const dx = touchState.startX - t.clientX;
      const dy = Math.abs(t.clientY - touchState.startY);

      if (Math.abs(dx) > 6 || dy > 6) touchState.moved = true;
      if (Math.abs(dx) > dy) e.preventDefault();

      if (!open && dx >= SWIPE_OPEN_DX) {
        setOpen(true);
        touchState.active = false;
      }

      if (open && dx <= -SWIPE_CLOSE_DX) {
        setOpen(false);
        touchState.active = false;
      }
    }, { passive: false });

    document.addEventListener('touchend', () => {
      touchState.active = false;
      touchState.moved = false;
    });

    toggle.addEventListener('mouseenter', () => {
      toggle.classList.add('menu-toggle--visible');
    });

    toggle.addEventListener('mouseleave', () => {
      if (!open) toggle.classList.remove('menu-toggle--visible');
    });

    toggle.addEventListener('focus', () => {
      toggle.classList.add('menu-toggle--visible');
    });

    toggle.addEventListener('blur', () => {
      if (!open) toggle.classList.remove('menu-toggle--visible');
    });

    syncState();
  });
})();
