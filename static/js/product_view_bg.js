document.addEventListener("DOMContentLoaded", () => {
  const canvas = document.getElementById("tpField");
  if (!canvas) return;

  const ctx = canvas.getContext("2d", { alpha: true });
  const DPR = Math.max(1, window.devicePixelRatio || 1);

  let w = 0, h = 0;
  let stars = [];
  let glows = [];
  let raf = 0;

  function resize() {
    const rect = canvas.getBoundingClientRect();
    w = Math.max(1, Math.round(rect.width));
    h = Math.max(1, Math.round(rect.height));

    canvas.width = Math.round(w * DPR);
    canvas.height = Math.round(h * DPR);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);

    spawn();
  }

  function spawn() {
    const coarse = window.matchMedia("(pointer:coarse)").matches;

    const starDensity = coarse ? 15000 : 9500;
    const starCount = Math.min(520, Math.max(180, Math.floor((w * h) / starDensity)));

    const glowCount = coarse ? 8 : 14;

    stars = Array.from({ length: starCount }, () => {
      const z = 0.1 + Math.random() * 0.9;
      return {
        x: Math.random() * w,
        y: Math.random() * h,
        z,
        r: (0.35 + Math.random() * 1.35) * (0.7 + z),
        vx: (Math.random() * 0.22 + 0.03) * (Math.random() < 0.5 ? -1 : 1),
        vy: (Math.random() * 0.18 + 0.02) * (Math.random() < 0.5 ? -1 : 1),
        tw: Math.random() * Math.PI * 2,
        tws: 0.004 + Math.random() * 0.014,
        hue: Math.random() < 0.14 ? 215 + Math.random() * 25 : 0,
      };
    });

    glows = Array.from({ length: glowCount }, () => ({
      x: Math.random() * w,
      y: Math.random() * h,
      r: Math.random() * 180 + 90,
      vx: (Math.random() * 0.12 + 0.03) * (Math.random() < 0.5 ? -1 : 1),
      vy: (Math.random() * 0.10 + 0.02) * (Math.random() < 0.5 ? -1 : 1),
      a: Math.random() * 0.08 + 0.03,
      t: Math.random() * Math.PI * 2,
      ts: Math.random() * 0.004 + 0.0015,
      hue: Math.random() < 0.6 ? 220 : 245
    }));
  }

  function wrap(p, pad = 20) {
    if (p.x < -pad) p.x = w + pad;
    if (p.x > w + pad) p.x = -pad;
    if (p.y < -pad) p.y = h + pad;
    if (p.y > h + pad) p.y = -pad;
  }

  function drawBackgroundVignette() {
    const grad = ctx.createRadialGradient(w * 0.5, h * 0.45, 20, w * 0.5, h * 0.45, Math.max(w, h) * 0.8);
    grad.addColorStop(0, "rgba(10,16,30,0)");
    grad.addColorStop(1, "rgba(2,4,10,0.42)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
  }

  function drawGlows() {
    for (const g of glows) {
      g.x += g.vx;
      g.y += g.vy;
      g.t += g.ts;
      wrap(g, g.r);

      const alpha = g.a * (0.75 + Math.sin(g.t) * 0.25);

      const grad = ctx.createRadialGradient(g.x, g.y, 0, g.x, g.y, g.r);
      grad.addColorStop(0, `hsla(${g.hue}, 90%, 70%, ${alpha})`);
      grad.addColorStop(0.35, `hsla(${g.hue}, 95%, 60%, ${alpha * 0.35})`);
      grad.addColorStop(1, `hsla(${g.hue}, 100%, 55%, 0)`);

      ctx.globalCompositeOperation = "screen";
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(g.x, g.y, g.r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalCompositeOperation = "source-over";
  }

  function drawStars() {
    for (const s of stars) {
      s.x += s.vx * (0.45 + s.z * 0.65);
      s.y += s.vy * (0.45 + s.z * 0.65);
      s.tw += s.tws;
      wrap(s, 12);

      const twinkle = 0.55 + Math.sin(s.tw) * 0.22;
      const alpha = twinkle * (0.2 + 0.8 * s.z);

      ctx.globalAlpha = alpha;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);

      if (s.hue) {
        ctx.fillStyle = `hsl(${s.hue}, 100%, 88%)`;
      } else {
        ctx.fillStyle = "#ffffff";
      }
      ctx.fill();

      if (s.r > 1.35 && Math.random() < 0.08) {
        ctx.globalAlpha = alpha * 0.15;
        const g = ctx.createRadialGradient(s.x, s.y, 0, s.x, s.y, s.r * 7);
        g.addColorStop(0, "rgba(160,210,255,0.9)");
        g.addColorStop(1, "rgba(160,210,255,0)");
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r * 7, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    ctx.globalAlpha = 1;
  }

  function frame() {
    ctx.clearRect(0, 0, w, h);

    drawGlows();
    drawStars();
    drawBackgroundVignette();

    requestAnimationFrame(frame);
  }

  const onResize = () => {
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(resize);
  };

  window.addEventListener("resize", onResize, { passive: true });
  window.addEventListener("orientationchange", () => setTimeout(onResize, 80), { passive: true });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) setTimeout(onResize, 60);
  });

  resize();
  frame();
});