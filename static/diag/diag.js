document.addEventListener('DOMContentLoaded', () => {
  try {
    // Отметим, что JS жив
    document.documentElement.classList.add('diag-js-ok');

    // 1) Проверим доступность элементов фона
    const bgWrap = document.querySelector('.bg-wrap');
    const canvases = Array.from(document.querySelectorAll('canvas'));
    const hasVisibleCanvas = canvases.some(c => {
      const r = c.getBoundingClientRect();
      const area = Math.round(r.width * r.height);
      return area > 20000 && getComputedStyle(c).display !== 'none' && r.height > 100 && r.width > 100;
    });
    if (bgWrap && hasVisibleCanvas) {
      document.documentElement.classList.add('diag-canvas-ok');
    }

    // 2) Диагностика кнопки меню, если она есть на home
    const toggle = document.getElementById('menu-toggle');
    if (toggle) {
      toggle.addEventListener('click', () => console.log('[diag] #menu-toggle clicked'));
      // Если кнопка случайно уезжает за край — слегка «вытянем» наружу для проверки
      const cs = getComputedStyle(toggle);
      if (parseInt(cs.right, 10) < -10) {
        toggle.style.right = '12px';
      }
      toggle.style.opacity = '1';
      toggle.style.pointerEvents = 'auto';
    }

    // 3) Лог хедеров/флагов (полезно в DevTools на мобилке)
    console.log('[diag] UA:', navigator.userAgent);
    console.log('[diag] viewport:', window.innerWidth, 'x', window.innerHeight);
  } catch (e) {
    console.error('[diag] error:', e);
  }
});
