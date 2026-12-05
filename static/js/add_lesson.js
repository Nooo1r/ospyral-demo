document.addEventListener('DOMContentLoaded', () => {
  (function () {
    function bindCounter(id, max) {
      const el = document.getElementById(id);
      if (!el) return;
      const counter = document.querySelector(`.counter[data-for="${id}"]`);
      const upd = () => {
        if (counter) counter.textContent = (el.value || '').length + '/' + max;
      };
      el.addEventListener('input', upd);
      upd();
    }
    const titleId = document.documentElement.dataset.lessonTitleId;
    const descId  = document.documentElement.dataset.lessonDescId;
    if (titleId) bindCounter(titleId, 60);
    if (descId)  bindCounter(descId, 300);
  })();

  (function () {
    const input = document.getElementById(document.documentElement.dataset.coverInputId || '');
    const drop  = document.getElementById('coverDrop');
    const box   = document.getElementById('coverPreview');
    const imgEl = box ? box.querySelector('img') : null;
    if (!input || !drop || !imgEl) return;

    const MAX_MB = 10;
    function show(f) {
      if (!f) { box.hidden = true; imgEl.removeAttribute('src'); return; }
      if (!f.type.startsWith('image/')) { box.hidden = true; return; }
      if (f.size > MAX_MB * 1024 * 1024) { alert('Файл больше ' + MAX_MB + ' МБ'); return; }
      const url = URL.createObjectURL(f);
      imgEl.src = url;
      box.hidden = false;
    }

    input.addEventListener('change', e => show(e.target.files[0]));

    ['dragenter','dragover'].forEach(ev => {
      drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('dragover'); });
    });
    ['dragleave','drop'].forEach(ev => {
      drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('dragover'); });
    });
    drop.addEventListener('drop', e => {
      const f = e.dataTransfer.files && e.dataTransfer.files[0];
      if (!f) return;
      const dt = new DataTransfer(); dt.items.add(f);
      input.files = dt.files; show(f);
    });
  })();

  (function () {
    const fieldId = document.documentElement.dataset.tagsInputId || '';
    const field = document.getElementById(fieldId);
    const pills = document.getElementById('tagPills');
    if (!field || !pills) return;

    const uniq = a => [...new Set(a)];
    const draw = () => {
      const raw = field.value || '';
      const hashTags  = (raw.match(/#([\p{L}\p{N}_-]+)/gu) || []).map(t => t.replace(/^#/, ''));
      const commaTags = raw.split(',').map(t => t.trim()).filter(Boolean);
      const tags = uniq([...hashTags, ...commaTags]).map(t => t.toLowerCase()).slice(0, 10);

      pills.innerHTML = '';
      tags.forEach(t => {
        const d = document.createElement('span');
        d.className = 'tag-pill';
        d.textContent = '#' + t;
        pills.appendChild(d);
      });
    };

    field.addEventListener('input', draw);
    draw();
  })();

  // ===== Очистка полей =====
  (function () {
    document.querySelectorAll('.clear-icon').forEach(icon => {
      icon.addEventListener('click', () => {
        const targetId = icon.dataset.target;
        if (!targetId) return;
        const el = document.getElementById(targetId);
        if (!el) return;
        el.value = '';
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      });
    });
  })();
});
