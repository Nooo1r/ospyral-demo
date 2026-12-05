document.addEventListener('DOMContentLoaded', () => {
  const editable = el => el.closest('input, textarea, [contenteditable="true"], .selectable');
  const block = e => { if (!editable(e.target)) e.preventDefault(); };
  ['copy','cut','paste','contextmenu','selectstart','dragstart'].forEach(ev => {
    document.addEventListener(ev, block);
  });
});
