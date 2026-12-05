document.addEventListener('DOMContentLoaded', () => {
  const canvas = document.getElementById('stars');
  if (!canvas) return;

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const hasFinePointer = window.matchMedia('(pointer: fine)').matches;

  const ctx = canvas.getContext('2d');
  const DPR = Math.min(1.5, window.devicePixelRatio || 1);

  const linksCanvas = document.getElementById('links');
  const ltx = linksCanvas && hasFinePointer ? linksCanvas.getContext('2d') : null;

  let stars = [];
  let running = true;

  function sizeCanvas(c, context){
    const rect = c.getBoundingClientRect();
    c.width = Math.max(1, Math.round(rect.width * DPR));
    c.height = Math.max(1, Math.round(rect.height * DPR));
    context.setTransform(DPR, 0, 0, DPR, 0, 0);
  }

  function spawn(){
    const w = canvas.width / DPR, h = canvas.height / DPR;
    const isCoarse = window.matchMedia('(pointer: coarse)').matches;
    const divisor = isCoarse ? 22000 : 16000;
    const count = Math.floor((w * h) / divisor);
    stars = Array.from({ length: count }, () => ({
      x: Math.random() * w,
      y: Math.random() * h,
      z: Math.random() * 0.8 + 0.2,
      r: Math.random() * 1.3 + 0.4,
      vy: Math.random() * 0.06 + 0.015,
    }));
  }

  function draw(){
    const w = canvas.width / DPR, h = canvas.height / DPR;
    ctx.clearRect(0, 0, w, h);
    for (const s of stars){
      if (!reduceMotion){
        s.y += s.vy * s.z;
        if (s.y > h + 4) s.y = -4;
      }
      ctx.globalAlpha = 0.55 * s.z;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
      ctx.fillStyle = '#fff';
      ctx.fill();
    }
  }

  function drawLinks(){
    if (!ltx) return;
    const w = linksCanvas.width / DPR, h = linksCanvas.height / DPR;
    ltx.clearRect(0, 0, w, h);
    ltx.lineWidth = 1;
    ltx.strokeStyle = 'rgba(150, 170, 255, 0.16)';
    const thresh = 110;
    for (let i = 0; i < stars.length; i++){
      const a = stars[i];
      for (let j = i + 1; j < i + 8 && j < stars.length; j++){
        const b = stars[j];
        const dd = (a.x - b.x) ** 2 + (a.y - b.y) ** 2;
        if (dd < thresh * thresh){
          ltx.globalAlpha = 0.5 * (1 - Math.sqrt(dd) / thresh);
          ltx.beginPath();
          ltx.moveTo(a.x, a.y);
          ltx.lineTo(b.x, b.y);
          ltx.stroke();
        }
      }
    }
  }

  function loop(){
    if (!running) return;
    draw();
    drawLinks();
    if (!reduceMotion) requestAnimationFrame(loop);
  }

  let resizeRaf;
  function scheduleResize(){
    cancelAnimationFrame(resizeRaf);
    resizeRaf = requestAnimationFrame(() => {
      sizeCanvas(canvas, ctx);
      if (ltx) sizeCanvas(linksCanvas, ltx);
      spawn();
      if (reduceMotion){ draw(); drawLinks(); }
    });
  }

  window.addEventListener('resize', scheduleResize, { passive: true });
  window.addEventListener('orientationchange', () => setTimeout(scheduleResize, 60), { passive: true });

  document.addEventListener('visibilitychange', () => {
    running = !document.hidden;
    if (running && !reduceMotion) requestAnimationFrame(loop);
  });

  sizeCanvas(canvas, ctx);
  if (ltx) sizeCanvas(linksCanvas, ltx);
  spawn();
  if (reduceMotion){ draw(); drawLinks(); } else { loop(); }

  if (hasFinePointer){
    document.querySelectorAll('.magnet').forEach((m) => {
      m.addEventListener('mousemove', (e) => {
        const r = m.getBoundingClientRect();
        const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
        const dx = (e.clientX - cx) / (r.width / 2);
        const dy = (e.clientY - cy) / (r.height / 2);
        m.style.transform = `translate(${dx * 5}px, ${dy * 5}px)`;
      });
      m.addEventListener('mouseleave', () => { m.style.transform = 'translate(0,0)'; });
    });

    document.querySelectorAll('.tilt-card').forEach((card) => {
      card.addEventListener('mousemove', (e) => {
        const r = card.getBoundingClientRect();
        const px = (e.clientX - r.left) / r.width;
        const py = (e.clientY - r.top) / r.height;
        const rx = (0.5 - py) * 8;
        const ry = (px - 0.5) * 8;
        card.style.transform = `perspective(700px) rotateX(${rx}deg) rotateY(${ry}deg)`;
        card.style.setProperty('--mx', `${px * 100}%`);
        card.style.setProperty('--my', `${py * 100}%`);
      });
      card.addEventListener('mouseleave', () => {
        card.style.transform = 'perspective(700px) rotateX(0deg) rotateY(0deg)';
      });
    });
  }
});