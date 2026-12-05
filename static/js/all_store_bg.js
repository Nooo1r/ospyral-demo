document.addEventListener("DOMContentLoaded", () => {
  const canvas = document.getElementById("tpField");
  if (!canvas) return;

  const ctx = canvas.getContext("2d", { alpha: true });
  const DPR = Math.max(1, window.devicePixelRatio || 1);

  let stars = [];
  let w = 0, h = 0;

  function sizeCanvas() {
    const rect = canvas.getBoundingClientRect();
    w = Math.max(1, Math.round(rect.width));
    h = Math.max(1, Math.round(rect.height));

    canvas.width  = Math.round(w * DPR);
    canvas.height = Math.round(h * DPR);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    ctx.imageSmoothingEnabled = true;

    spawn();
  }

  function spawn() {
    const isCoarse = window.matchMedia("(pointer:coarse)").matches;
    const density = isCoarse ? 14000 : 9000;
    const count = Math.min(420, Math.max(140, Math.floor((w * h) / density)));

    stars = Array.from({ length: count }, () => {
      const z = Math.random() * 0.9 + 0.1;
      return {
        x: Math.random() * w,
        y: Math.random() * h,
        z,
        r: (Math.random() * 1.4 + 0.45) * (0.65 + z),
        vx: (Math.random() * 0.35 + 0.05) * (Math.random() < 0.5 ? -1 : 1),
        vy: (Math.random() * 0.35 + 0.05) * (Math.random() < 0.5 ? -1 : 1),
        tw: Math.random() * Math.PI * 2,
        tws: Math.random() * 0.015 + 0.006,
      };
    });
  }

  function step() {
    ctx.clearRect(0, 0, w, h);

    for (const s of stars) {
      s.x += s.vx * (0.55 * s.z);
      s.y += s.vy * (0.55 * s.z);

      if (s.x < -10) s.x = w + 10;
      if (s.x > w + 10) s.x = -10;
      if (s.y < -10) s.y = h + 10;
      if (s.y > h + 10) s.y = -10;

      s.tw += s.tws;
      const twinkle = 0.55 + Math.sin(s.tw) * 0.20;

      ctx.globalAlpha = twinkle * (0.25 + 0.75 * s.z);
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
      ctx.fillStyle = "#ffffff";
      ctx.fill();
    }

    requestAnimationFrame(step);
  }

  let raf = 0;
  const scheduleResize = () => {
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(sizeCanvas);
  };

  window.addEventListener("resize", scheduleResize, { passive: true });
  window.addEventListener("orientationchange", () => setTimeout(scheduleResize, 60), { passive: true });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) setTimeout(scheduleResize, 60);
  });

  sizeCanvas();
  step();
});