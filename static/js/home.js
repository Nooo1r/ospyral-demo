document.addEventListener('DOMContentLoaded', () => {
  const DPR = Math.max(1, window.devicePixelRatio || 1);

  const field = document.getElementById('field');
  const ctx   = field.getContext('2d');
  const links = document.getElementById('links');
  const ltx   = links.getContext('2d');

  let stars = []; let mouse = {x:-9999, y:-9999};

  function sizeCanvas(c, ct){
    const rect = c.getBoundingClientRect();
    const w = Math.max(1, Math.round(rect.width  * DPR));
    const h = Math.max(1, Math.round(rect.height * DPR));
    c.width  = w;
    c.height = h;
    ct.setTransform(DPR, 0, 0, DPR, 0, 0);
    ct.imageSmoothingEnabled = true;
  }

  function resize(){
    sizeCanvas(field, ctx);
    sizeCanvas(links, ltx);
    spawn();
  }

  function spawn(){
    const w = field.width / DPR, h = field.height / DPR;
    const count = Math.floor((w*h) / (window.matchMedia('(pointer:coarse)').matches ? 14000 : 9000));
    stars = Array.from({length: count}, () => ({
      x: Math.random()*w,
      y: Math.random()*h,
      z: Math.random()*0.9 + 0.1,
      r: Math.random()*1.6 + .5,
      vx: (Math.random()*0.8 + 0.08) * (Math.random()<.5?-1:1),
      vy: (Math.random()*0.8 + 0.08) * (Math.random()<.5?-1:1),
    }));
  }

  function drawStars(){
    const w = field.width / DPR, h = field.height / DPR;
    ctx.clearRect(0,0,w,h);
    for (const s of stars){
      s.x += s.vx * s.z * .35; s.y += s.vy * s.z * .35;
      if (s.x<-8||s.x>w+8||s.y<-8||s.y>h+8){ s.x=Math.random()*w; s.y=Math.random()*h; }
      ctx.globalAlpha = 0.65 * s.z;
      ctx.beginPath(); ctx.arc(s.x, s.y, s.r, 0, Math.PI*2); ctx.fillStyle = '#fff'; ctx.fill();
    }
  }

  function drawLinks(){
    const w = links.width / DPR, h = links.height / DPR;
    ltx.clearRect(0,0,w,h);
    ltx.lineWidth = 1; ltx.strokeStyle = 'rgba(245,211,108,.20)';
    const thresh = 120;
    for (let i=0;i<stars.length;i++){
      const a = stars[i];
      const d = Math.hypot(a.x - mouse.x, a.y - mouse.y);
      if (d < 180){ a.x += (mouse.x - a.x)*0.008; a.y += (mouse.y - a.y)*0.008; }
      for (let j=i+1;j<i+12 && j<stars.length;j++){
        const b = stars[j];
        const dd = (a.x-b.x)**2 + (a.y-b.y)**2;
        if (dd < thresh*thresh){
          ltx.globalAlpha = 0.28 * (1 - Math.sqrt(dd)/thresh);
          ltx.beginPath(); ltx.moveTo(a.x,a.y); ltx.lineTo(b.x,b.y); ltx.stroke();
        }
      }
    }
  }

  function loop(){ drawStars(); drawLinks(); requestAnimationFrame(loop); }

  let raf; const schedule = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(resize); };
  window.addEventListener('resize', schedule, {passive:true});
  window.addEventListener('orientationchange', () => setTimeout(schedule, 60), {passive:true});
  document.addEventListener('visibilitychange', () => { if (!document.hidden) setTimeout(schedule, 60); });

  resize(); loop();

  const ring = document.getElementById('ring');
  const hasFinePointer = window.matchMedia('(pointer: fine)').matches;
  window.addEventListener('mousemove', (e) => {
    const x = e.clientX, y = e.clientY;
    mouse.x = x; mouse.y = y;
    if (ring) ring.style.transform = `translate3d(${x-22}px, ${y-22}px, 0)`;
  }, {passive:true});

  const magnets = document.querySelectorAll('.magnet');
  if (hasFinePointer) {
    for (const m of magnets){
      m.addEventListener('mousemove', (e) => {
        const r = m.getBoundingClientRect();
        const cx = r.left + r.width/2, cy = r.top + r.height/2;
        const dx = (e.clientX - cx) / (r.width/2);
        const dy = (e.clientY - cy) / (r.height/2);
        m.style.transform = `translate(${dx*6}px, ${dy*6}px)`;
      });
      m.addEventListener('mouseleave', () => { m.style.transform = 'translate(0,0)'; });
    }
  }

  window.addEventListener('keydown', (e) => {
    if (e.code === 'Space' && ring){
      ring.animate(
        [{transform: ring.style.transform, opacity:1},{transform: ring.style.transform + ' scale(1.35)', opacity:.2}],
        {duration:360, easing:'ease-out'}
      );
    }
  });
});
