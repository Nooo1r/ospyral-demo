document.addEventListener('DOMContentLoaded', () => {
  const stack = document.getElementById('toast-stack');
  if (!stack) return;
  const toasts = Array.from(stack.querySelectorAll('.auth-toast'));
  toasts.forEach((el, i) => {
    const delay = 3500 + i*400;
    setTimeout(() => el.classList.add('fade'), delay);
    setTimeout(() => el.remove(), delay + 650);
  });
});
