(() => {
  const mqlReduce = window.matchMedia?.('(prefers-reduced-motion: reduce)');
  if (mqlReduce?.matches) return;

  const canvas = document.getElementById('constellation-bg');
  if (!canvas) return;

  const ctx = canvas.getContext('2d', { alpha: true });

  const isCoarse = window.matchMedia?.('(pointer: coarse)')?.matches;
  const isSmall  = window.matchMedia?.('(max-width: 820px)')?.matches;
  const ECO = document.body?.getAttribute('data-eco') === '1';

  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const rand  = (min, max) => min + Math.random() * (max - min);

  const CFG = {
    rSmallMin: 0.03,
    rSmallMax: 0.04,

    rMedMin: 0.55,
    rMedMax: 0.85,

    rBigMin: 0.85,
    rBigMax: 1.15,

    pSmall: 0.72,
    pMed:   0.23,
    pBig:   0.05,


    lifeMin: ECO ? 5200 : 7200,
    lifeMax: ECO ? 9200 : 12800,

    maxStars: ECO ? (isSmall ? 50 : 75) : (isSmall ? 70 : 110),

    spawnEveryMs: ECO ? (isSmall ? 220 : 180) : (isSmall ? 190 : 140),

    linkDist: isSmall ? 120 : 150,
    linkCap:  ECO ? 90 : 140,

    fadeRadius: isSmall ? 120 : 160,

    fps: (isCoarse || isSmall) ? 30 : 40,

    dprCap: (isCoarse || isSmall) ? 1.0 : 1.5,
  };

  let W = 0, H = 0, dpr = 1;
  let hidden = false;

  const mouse = { x: 0, y: 0, on: false };


  const stars = [];

  function resize() {
    W = Math.max(1, Math.floor(window.innerWidth));
    H = Math.max(1, Math.floor(window.innerHeight));

    dpr = Math.min(CFG.dprCap, window.devicePixelRatio || 1);

    canvas.width  = Math.floor(W * dpr);
    canvas.height = Math.floor(H * dpr);
    canvas.style.width = W + 'px';
    canvas.style.height = H + 'px';

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function spawnStar(now) {
    if (stars.length >= CFG.maxStars) return;

    const pad = 14;
    const x = rand(pad, W - pad);
    const y = rand(pad, H - pad);

    stars.push({
      x, y,
      r: (() => {
        const t = Math.random();
        if (t < CFG.pSmall) return rand(CFG.rSmallMin, CFG.rSmallMax);
        if (t < CFG.pSmall + CFG.pMed) return rand(CFG.rMedMin, CFG.rMedMax);
        return rand(CFG.rBigMin, CFG.rBigMax);
      })(),
      t0: now,
      life: rand(CFG.lifeMin, CFG.lifeMax),
      tw: rand(0, Math.PI * 2),
      heat: 0,
      a: 0,
      dead: false,
    });
  }

  function updateStar(s, now) {
    const age = now - s.t0;

    const inT = clamp(age / 420, 0, 1);

    const outStart = s.life * 0.55;
    const outT = 1 - clamp((age - outStart) / (s.life - outStart), 0, 1);

    let a = 0.95 * inT * outT;

    if (mouse.on) {
      const d = Math.hypot(s.x - mouse.x, s.y - mouse.y);
      if (d < CFG.fadeRadius) {
        const k = 1 - (d / CFG.fadeRadius);

        s.heat = clamp(s.heat + 0.018 * k, 0, 0.75);

        a *= (1 - 0.75 * k);
      } else {
        s.heat *= 0.985;
      }
    } else {
      s.heat *= 0.985;
    }


    s.life -= (0.8 + 5.2 * s.heat);

    const pulse = 0.88 + 0.12 * Math.sin(now * 0.0032 + s.tw);
    s.a = a * pulse;

    if (age >= s.life || s.life < 1400) s.dead = true;
  }

  function drawStar(s) {
    const a = s.a;
    if (a <= 0.01) return;

    ctx.globalAlpha = clamp(a * 1.05, 0, 1);
    ctx.fillStyle = 'rgba(255,255,255,1)';
    ctx.beginPath();
    ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
    ctx.fill();

    ctx.globalAlpha = clamp(a * 0.52, 0, 1);
    const g = ctx.createRadialGradient(s.x, s.y, 0, s.x, s.y, 8 + s.r * 6);
    g.addColorStop(0,    'rgba(255,212,94,0.95)');
    g.addColorStop(0.55, 'rgba(212,175,55,0.35)');
    g.addColorStop(1,    'rgba(212,175,55,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(s.x, s.y, 10 + s.r * 6, 0, Math.PI * 2);
    ctx.fill();

    ctx.globalAlpha = 1;
  }

  function drawLinks() {
    let links = 0;

    for (let i = 0; i < stars.length; i++) {
      const a = stars[i];
      if (a.a < 0.12) continue;

      for (let j = i + 1; j < stars.length; j++) {
        const b = stars[j];
        if (b.a < 0.12) continue;

        const dx = a.x - b.x, dy = a.y - b.y;
        const d = Math.hypot(dx, dy);
        if (d > CFG.linkDist) continue;

        const k = 1 - (d / CFG.linkDist);

        const alpha = 0.14 * k * Math.min(a.a, b.a);

        ctx.globalAlpha = alpha;
        ctx.strokeStyle = 'rgba(255,212,94,0.65)';
        ctx.lineWidth = 1;

        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();

        links++;
        if (links >= CFG.linkCap) { ctx.globalAlpha = 1; return; }
      }
    }

    ctx.globalAlpha = 1;
  }

  window.addEventListener('pointermove', (e) => {
    mouse.x = e.clientX;
    mouse.y = e.clientY;
    mouse.on = true;
  }, { passive: true });

  window.addEventListener('pointerleave', () => {
    mouse.on = false;
  }, { passive: true });

  let resizeTO = null;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTO);
    resizeTO = setTimeout(resize, 120);
  }, { passive: true });

  document.addEventListener('visibilitychange', () => {
    hidden = document.hidden;
  });

  resize();

  let last = 0;
  let acc = 0;
  const frameDelta = 1000 / CFG.fps;

  function loop(ts) {
    requestAnimationFrame(loop);
    if (hidden) return;

    if (ts - last < frameDelta) return;
    last = ts;

    const now = performance.now();

    acc += frameDelta;
    while (acc >= CFG.spawnEveryMs) {
      spawnStar(now);
      acc -= CFG.spawnEveryMs;
    }

    ctx.clearRect(0, 0, W, H);

    for (const s of stars) updateStar(s, now);
    for (let i = stars.length - 1; i >= 0; i--) {
      if (stars[i].dead) stars.splice(i, 1);
    }

    drawLinks();
    for (const s of stars) drawStar(s);
  }

  requestAnimationFrame(loop);
})();