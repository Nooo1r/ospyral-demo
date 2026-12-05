document.addEventListener('DOMContentLoaded', ()=>{
  document.querySelectorAll('[data-copy]').forEach(btn=>{
    btn.addEventListener('click', ()=>{
      const el = document.querySelector(btn.getAttribute('data-copy'));
      if (!el) return;
      navigator.clipboard.writeText(el.textContent.trim()).then(()=>{
        btn.textContent = 'скопировано'; setTimeout(()=>btn.textContent='копировать', 1200);
      });
    });
  });
});
