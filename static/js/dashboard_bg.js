document.addEventListener("DOMContentLoaded", () => {
  const canvas = document.getElementById("dashboard-starfield");
  if (!canvas) return;

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const coarse = window.matchMedia("(pointer: coarse)").matches;

  const ctx = canvas.getContext("2d", { alpha: true });
  const DPR = Math.max(1, Math.min(2, window.devicePixelRatio || 1));

  let w = 0;
  let h = 0;
  let raf = 0;
  let stars = [];
  let mouse = { x: -9999, y: -9999, active: false };

  function resize() {
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    w = Math.max(1, Math.round(vw));
    h = Math.max(1, Math.round(vh));

    canvas.width = Math.round(w * DPR);
    canvas.height = Math.round(h * DPR);
    canvas.style.width = `${w}px`;
    canvas.style.height = `${h}px`;

    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    ctx.imageSmoothingEnabled = true;

    spawn();
  }

  function spawn() {
    const density = coarse ? 18000 : 12000;
    const count = Math.min(220, Math.max(90, Math.floor((w * h) / density)));

    stars = Array.from({ length: count }, () => {
      const layer = Math.random();
      const radius =
        layer > 0.82 ? (1.7 + Math.random() * 1.2) :
        layer > 0.45 ? (0.9 + Math.random() * 0.9) :
                       (0.45 + Math.random() * 0.45);

      return {
        x: Math.random() * w,
        y: Math.random() * h,
        r: radius,
        vx: (Math.random() * 0.10 + 0.015) * (Math.random() < 0.5 ? -1 : 1),
        vy: (Math.random() * 0.08 + 0.012) * (Math.random() < 0.5 ? -1 : 1),
        tw: Math.random() * Math.PI * 2,
        tws: 0.003 + Math.random() * 0.008,
        a: 0.35 + Math.random() * 0.55,
        depth: 0.35 + Math.random() * 0.9,
        glow: Math.random() > 0.78,
      };
    });
  }

  function wrap(s, pad = 18) {
    if (s.x < -pad) s.x = w + pad;
    if (s.x > w + pad) s.x = -pad;
    if (s.y < -pad) s.y = h + pad;
    if (s.y > h + pad) s.y = -pad;
  }

  function drawBackgroundWash() {
    const g1 = ctx.createRadialGradient(w * 0.82, h * 0.18, 0, w * 0.82, h * 0.18, w * 0.55);
    g1.addColorStop(0, "rgba(255, 215, 120, 0.08)");
    g1.addColorStop(0.45, "rgba(212, 175, 55, 0.035)");
    g1.addColorStop(1, "rgba(212, 175, 55, 0)");

    const g2 = ctx.createRadialGradient(w * 0.20, h * 0.76, 0, w * 0.20, h * 0.76, w * 0.46);
    g2.addColorStop(0, "rgba(255, 223, 140, 0.05)");
    g2.addColorStop(0.5, "rgba(212, 175, 55, 0.022)");
    g2.addColorStop(1, "rgba(212, 175, 55, 0)");

    ctx.fillStyle = g1;
    ctx.fillRect(0, 0, w, h);

    ctx.fillStyle = g2;
    ctx.fillRect(0, 0, w, h);
  }

  function drawStars() {
    for (const s of stars) {
      if (!reduceMotion) {
        s.x += s.vx * s.depth;
        s.y += s.vy * s.depth;
        s.tw += s.tws;
      }

      wrap(s);

      const twinkle = reduceMotion ? 0.92 : (0.82 + Math.sin(s.tw) * 0.18);
      const alpha = s.a * twinkle;

      if (s.glow) {
        const halo = ctx.createRadialGradient(s.x, s.y, 0, s.x, s.y, s.r * 8);
        halo.addColorStop(0, `rgba(255, 228, 150, ${alpha * 0.22})`);
        halo.addColorStop(0.45, `rgba(255, 205, 90, ${alpha * 0.08})`);
        halo.addColorStop(1, "rgba(255, 205, 90, 0)");
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r * 8, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.globalAlpha = alpha;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
      ctx.fillStyle = s.r > 1.6 ? "#ffe9a8" : "#ffd76a";
      ctx.fill();

      if (s.r > 1.45) {
        ctx.strokeStyle = `rgba(255, 222, 130, ${alpha * 0.22})`;
        ctx.lineWidth = 0.55;
        ctx.beginPath();
        ctx.moveTo(s.x - s.r * 2.2, s.y);
        ctx.lineTo(s.x + s.r * 2.2, s.y);
        ctx.moveTo(s.x, s.y - s.r * 2.2);
        ctx.lineTo(s.x, s.y + s.r * 2.2);
        ctx.stroke();
      }
    }

    ctx.globalAlpha = 1;
  }

  function drawLinks() {
    const threshold = coarse ? 105 : 128;

    const sorted = [...stars].sort((a, b) => a.x - b.x);

    ctx.lineWidth = 0.7;

    for (let i = 0; i < sorted.length; i++) {
      const a = sorted[i];

      for (let j = i + 1; j < sorted.length; j++) {
        const b = sorted[j];
        const dx = b.x - a.x;

        if (dx > threshold) break;

        const dy = b.y - a.y;
        const dist = Math.hypot(dx, dy);

        if (dist > threshold) continue;

        let influence = 0.18;

        if (mouse.active) {
          const da = Math.hypot(a.x - mouse.x, a.y - mouse.y);
          const db = Math.hypot(b.x - mouse.x, b.y - mouse.y);
          const nearMouse = Math.min(da, db);

          if (nearMouse < 180) {
            influence += (1 - nearMouse / 180) * 0.38;
          }
        }

        const alpha = (1 - dist / threshold) * influence;
        if (alpha <= 0.018) continue;

        ctx.strokeStyle = `rgba(255, 206, 92, ${alpha})`;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
    }
  }

  function drawMouseAura() {
    if (!mouse.active || coarse) return;

    const grad = ctx.createRadialGradient(mouse.x, mouse.y, 0, mouse.x, mouse.y, 180);
    grad.addColorStop(0, "rgba(255, 216, 120, 0.10)");
    grad.addColorStop(0.32, "rgba(255, 196, 82, 0.045)");
    grad.addColorStop(1, "rgba(255, 196, 82, 0)");

    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(mouse.x, mouse.y, 180, 0, Math.PI * 2);
    ctx.fill();
  }

  function frame() {
    ctx.clearRect(0, 0, w, h);

    drawBackgroundWash();
    drawLinks();
    drawStars();
    drawMouseAura();

    raf = requestAnimationFrame(frame);
  }

  const scheduleResize = () => {
    cancelAnimationFrame(raf);
    resize();
    frame();
  };

  window.addEventListener("resize", scheduleResize, { passive: true });
  window.addEventListener("orientationchange", scheduleResize, { passive: true });

  window.addEventListener("mousemove", (e) => {
    mouse.x = e.clientX;
    mouse.y = e.clientY;
    mouse.active = true;
  }, { passive: true });

  window.addEventListener("mouseleave", () => {
    mouse.active = false;
    mouse.x = -9999;
    mouse.y = -9999;
  });

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      scheduleResize();
    }
  });

  resize();
  frame();
});