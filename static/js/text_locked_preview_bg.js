(() => {
  const wrap = document.getElementById("tpLockedPreview");
  const canvas = document.getElementById("tpLockedStars");
  if (!wrap || !canvas) return;

  const ctx = canvas.getContext("2d", { alpha: true });
  let rect = null;
  let dpr = Math.max(1, window.devicePixelRatio || 1);
  let stars = [];
  let mouse = { x: -9999, y: -9999, active: false };

  function resize() {
    rect = wrap.getBoundingClientRect();
    dpr = Math.max(1, window.devicePixelRatio || 1);

    canvas.width = Math.floor(rect.width * dpr);
    canvas.height = Math.floor(rect.height * dpr);
    canvas.style.width = rect.width + "px";
    canvas.style.height = rect.height + "px";

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const count = Math.max(26, Math.floor((rect.width * rect.height) / 9500));
    stars = Array.from({ length: count }, () => ({
      x: Math.random() * rect.width,
      y: Math.random() * rect.height,
      r: Math.random() * 1.8 + 0.5,
      a: Math.random() * 0.55 + 0.2,
      tw: Math.random() * Math.PI * 2,
      vx: (Math.random() - 0.5) * 0.07,
      vy: (Math.random() - 0.5) * 0.07,
    }));
  }

  function tick() {
    if (!rect) return;
    ctx.clearRect(0, 0, rect.width, rect.height);

    const t = performance.now() * 0.001;

    for (const s of stars) {
      s.tw += 0.02;
      s.x += s.vx;
      s.y += s.vy;

      if (s.x < -2) s.x = rect.width + 2;
      if (s.x > rect.width + 2) s.x = -2;
      if (s.y < -2) s.y = rect.height + 2;
      if (s.y > rect.height + 2) s.y = -2;

      if (mouse.active) {
        const dx = s.x - mouse.x;
        const dy = s.y - mouse.y;
        const dist2 = dx * dx + dy * dy;
        const radius = 120;
        const radius2 = radius * radius;

        if (dist2 < radius2 && dist2 > 0.001) {
          const dist = Math.sqrt(dist2);
          const force = (1 - dist / radius) * 1.0;
          s.x += (dx / dist) * force * 2.4;
          s.y += (dy / dist) * force * 2.4;
        }
      }

      const pulse = (Math.sin(t * 1.6 + s.tw) + 1) * 0.5;
      const alpha = s.a * (0.65 + pulse * 0.55);

      ctx.beginPath();
      ctx.fillStyle = `rgba(110, 165, 255, ${alpha * 0.18})`;
      ctx.arc(s.x, s.y, s.r * 3.2, 0, Math.PI * 2);
      ctx.fill();

      ctx.beginPath();
      ctx.fillStyle = `rgba(235, 245, 255, ${alpha})`;
      ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
      ctx.fill();
    }

    requestAnimationFrame(tick);
  }

  wrap.addEventListener("mousemove", (e) => {
    const r = wrap.getBoundingClientRect();
    mouse.x = e.clientX - r.left;
    mouse.y = e.clientY - r.top;
    mouse.active = true;
  });

  wrap.addEventListener("mouseleave", () => {
    mouse.active = false;
    mouse.x = -9999;
    mouse.y = -9999;
  });

  const ro = new ResizeObserver(resize);
  ro.observe(wrap);

  resize();
  requestAnimationFrame(tick);
})();