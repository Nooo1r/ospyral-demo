(function () {
  const initCosmic = () => {
    const c = document.getElementById('cosmic-bg');
    if (!c) return;

    const mediaReduce = window.matchMedia('(prefers-reduced-motion: reduce)');
    const reduce = mediaReduce.matches;
    const mobile = Math.max(screen.width, screen.height) < 820;

    if (reduce) {
      c.remove();
      return;
    }

    const DPR_CAP = mobile ? 1.0 : 1.5;
    const DPR = Math.min(DPR_CAP, window.devicePixelRatio || 1);
    const TARGET_FPS = mobile ? 24 : 30;
    const FRAME_DELTA = 1000 / TARGET_FPS;

    const ctx = c.getContext('2d', { alpha: true });
    let W = 0;
    let H = 0;
    let raf = 0;
    let last = 0;
    let stars = [];
    let drifts = [];
    let lines = [];

    function resize() {
      W = window.innerWidth;
      H = window.innerHeight;
      c.width = Math.floor(W * DPR);
      c.height = Math.floor(H * DPR);
      c.style.width = `${W}px`;
      c.style.height = `${H}px`;
      ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
      buildScene();
    }

    function rand(min, max) {
      return min + Math.random() * (max - min);
    }

    function buildScene() {
      const starCount = mobile ? 48 : 80;
      const driftCount = mobile ? 8 : 14;
      const lineCount = mobile ? 18 : 28;

      stars = Array.from({ length: starCount }, () => ({
        x: rand(0, W),
        y: rand(0, H),
        r: rand(0.7, 1.8),
        a: rand(0.2, 0.9),
        tw: rand(0.004, 0.012),
        ph: rand(0, Math.PI * 2),
      }));

      drifts = Array.from({ length: driftCount }, () => ({
        x: rand(0, W),
        y: rand(0, H),
        vx: rand(-0.04, 0.04),
        vy: rand(-0.02, 0.02),
        r: rand(18, 54),
        a: rand(0.03, 0.08),
      }));

      lines = Array.from({ length: lineCount }, () => {
        const a = stars[Math.floor(rand(0, stars.length))];
        const b = stars[Math.floor(rand(0, stars.length))];
        return { a, b };
      }).filter(seg => seg.a !== seg.b);
    }

    function tick(now) {
      raf = requestAnimationFrame(tick);
      if (now - last < FRAME_DELTA) return;
      last = now;

      ctx.clearRect(0, 0, W, H);

      for (const d of drifts) {
        d.x += d.vx;
        d.y += d.vy;
        if (d.x < -80) d.x = W + 80;
        if (d.x > W + 80) d.x = -80;
        if (d.y < -80) d.y = H + 80;
        if (d.y > H + 80) d.y = -80;

        const g = ctx.createRadialGradient(d.x, d.y, 0, d.x, d.y, d.r);
        g.addColorStop(0, `rgba(80,140,255,${d.a})`);
        g.addColorStop(1, 'rgba(80,140,255,0)');
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.save();
      ctx.strokeStyle = 'rgba(255,212,94,0.08)';
      ctx.lineWidth = 1;
      for (const seg of lines) {
        const dx = seg.a.x - seg.b.x;
        const dy = seg.a.y - seg.b.y;
        const dist = Math.hypot(dx, dy);
        if (dist > (mobile ? 150 : 210)) continue;

        ctx.beginPath();
        ctx.moveTo(seg.a.x, seg.a.y);
        ctx.lineTo(seg.b.x, seg.b.y);
        ctx.stroke();
      }
      ctx.restore();

      for (const s of stars) {
        const alpha = s.a + Math.sin(now * s.tw + s.ph) * 0.12;
        ctx.beginPath();
        ctx.fillStyle = `rgba(255,255,255,${Math.max(0.08, alpha)})`;
        ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    resize();
    raf = requestAnimationFrame(tick);

    let resizeTO = null;
    window.addEventListener('resize', () => {
      clearTimeout(resizeTO);
      resizeTO = setTimeout(resize, 120);
    }, { passive: true });

    mediaReduce.addEventListener?.('change', (e) => {
      if (e.matches) {
        cancelAnimationFrame(raf);
        c.remove();
      }
    });
  };

  document.addEventListener('DOMContentLoaded', initCosmic);
})();

(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const dot = document.querySelector('.cursor-bg-dot');
    if (!dot) return;

    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (reduce.matches) {
      dot.remove();
      return;
    }

    let x = window.innerWidth * 0.65;
    let y = window.innerHeight * 0.2;
    let tx = x;
    let ty = y;
    let idleTargetTs = performance.now();

    const FOLLOW_LERP = 0.12;
    const IDLE_LERP = 0.025;
    const SWITCH_DIST = 18;
    let mode = 'idle';

    function rand(min, max) {
      return min + Math.random() * (max - min);
    }

    function dist(ax, ay, bx, by) {
      return Math.hypot(ax - bx, ay - by);
    }

    function placeDot(px, py) {
      dot.style.transform = `translate(${px}px, ${py}px)`;
    }

    function pickIdleTarget() {
      tx = rand(window.innerWidth * 0.18, window.innerWidth * 0.82);
      ty = rand(window.innerHeight * 0.12, window.innerHeight * 0.78);
      idleTargetTs = performance.now();
    }

    document.addEventListener('mousemove', (e) => {
      mode = 'follow';
      tx = e.clientX;
      ty = e.clientY;
    }, { passive: true });

    document.addEventListener('mouseleave', () => {
      mode = 'idle';
      pickIdleTarget();
    });

    function animate(now) {
      let lerp = mode === 'follow' ? FOLLOW_LERP : IDLE_LERP;

      if (mode === 'idle') {
        if (dist(x, y, tx, ty) < SWITCH_DIST || now - idleTargetTs > 3500) {
          pickIdleTarget();
        }
        const wobble = 12;
        const t = now * 0.002;
        const wx = tx + Math.sin(t * 1.7) * wobble;
        const wy = ty + Math.cos(t * 1.3) * wobble;
        x += (wx - x) * lerp;
        y += (wy - y) * lerp;
      } else {
        x += (tx - x) * lerp;
        y += (ty - y) * lerp;
      }

      placeDot(x, y);
      requestAnimationFrame(animate);
    }

    placeDot(x, y);
    requestAnimationFrame(animate);
  });
})();

(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const layer = document.querySelector('.snow-layer');
    if (!layer) return;

    const mql = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
    if (mql && mql.matches) return;

    const isMobile = window.matchMedia('(max-width: 768px)').matches;
    const ecoMode = document.body.getAttribute('data-eco') === '1';

    const MAX_FLAKES = ecoMode
      ? (isMobile ? 20 : 40)
      : (isMobile ? 40 : 80);

    const BASE_INTERVAL = ecoMode
      ? (isMobile ? 400 : 300)
      : (isMobile ? 260 : 190);

    let activeFlakes = 0;
    let stopped = false;
    let lastTime = performance.now();
    let spawnAccumulator = 0;
    let nextSpawnDelay = BASE_INTERVAL;
    let spawnSlots = [];

    function rand(min, max) {
      return min + Math.random() * (max - min);
    }

    function rebuildSlots() {
      const slotCount = isMobile ? 8 : 14;
      const gutter = isMobile ? 4 : 2;
      spawnSlots = [];

      for (let i = 0; i < slotCount; i++) {
        const t = (i + 0.5) / slotCount;
        const left = gutter + t * (100 - gutter * 2);
        spawnSlots.push(left);
      }
    }

    function pickSlotLeftVW() {
      if (!spawnSlots.length) rebuildSlots();
      const idx = Math.floor(Math.random() * spawnSlots.length);
      const base = spawnSlots[idx];
      const jitter = rand(-2, 2);
      return base + jitter;
    }

    function setupNextDelay() {
      nextSpawnDelay = BASE_INTERVAL * rand(0.7, 1.3);
    }

    function spawnFlake() {
      if (stopped || activeFlakes >= MAX_FLAKES) return;

      const flake = document.createElement('div');
      const isBig = Math.random() < (ecoMode ? 0.12 : 0.2);

      flake.className = 'snowflake' + (isBig ? ' snowflake--big' : '');

      const size = isBig ? rand(4, 8) : rand(2, 4);
      flake.style.width = `${size}px`;
      flake.style.height = `${size}px`;
      flake.style.left = `${pickSlotLeftVW()}vw`;
      flake.style.setProperty('--fall-duration', `${rand(11, 20)}s`);
      flake.style.setProperty('--drift-x', `${rand(-35, 35)}px`);
      flake.style.opacity = rand(ecoMode ? 0.35 : 0.45, 0.95).toFixed(2);

      activeFlakes++;
      layer.appendChild(flake);

      flake.addEventListener('animationend', () => {
        flake.remove();
        activeFlakes = Math.max(0, activeFlakes - 1);
      });
    }

    function loop(now) {
      if (stopped) return;

      const dt = now - lastTime;
      lastTime = now;
      spawnAccumulator += dt;

      while (spawnAccumulator >= nextSpawnDelay) {
        spawnFlake();
        spawnAccumulator -= nextSpawnDelay;
        setupNextDelay();
      }

      requestAnimationFrame(loop);
    }

    rebuildSlots();
    setupNextDelay();
    requestAnimationFrame(loop);

    let resizeTO = null;
    window.addEventListener('resize', () => {
      clearTimeout(resizeTO);
      resizeTO = setTimeout(rebuildSlots, 150);
    }, { passive: true });

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        stopped = true;
      } else if (stopped) {
        stopped = false;
        lastTime = performance.now();
        requestAnimationFrame(loop);
      }
    });

    window.addEventListener('beforeunload', () => {
      stopped = true;
    }, { passive: true });
  });
})();