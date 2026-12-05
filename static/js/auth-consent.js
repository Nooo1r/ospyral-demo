document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('.auth-form');
  if (!form) return;
  const agree = form.querySelector('input[type="checkbox"][name="agree_rules"]');
  const btn = form.querySelector('.auth-button');
  if (!agree || !btn) return;

  const update = () => {
    const on = !!agree.checked;
    btn.disabled = !on;
    if (btn.disabled) btn.style.transform = 'none';
  };
  update();
  agree.addEventListener('change', update);

  if (btn.classList.contains('magnet')) {
    btn.addEventListener('mousemove', e => {
      if (btn.disabled) return;
      const r = btn.getBoundingClientRect();
      const cx = r.left + r.width/2, cy = r.top + r.height/2;
      const dx = (e.clientX - cx) / (r.width/2);
      const dy = (e.clientY - cy) / (r.height/2);
      btn.style.transform = `translate(${dx*6}px, ${dy*6}px)`;
    });
    btn.addEventListener('mouseleave', () => { btn.style.transform = 'translate(0,0)'; });
  }
});
