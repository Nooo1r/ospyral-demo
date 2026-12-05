document.addEventListener('DOMContentLoaded', () => {
  const modal = document.getElementById('verify-modal-backdrop');
  if (!modal) return;

  const urls = {
    verify: modal.getAttribute('data-verify-url'),
    resend: modal.getAttribute('data-resend-url'),
    change: modal.getAttribute('data-change-url'),
  };
  const errorBox  = document.getElementById('verify-error');
  const infoBox   = document.getElementById('verify-info');
  const maskedEl  = document.getElementById('masked-email');
  const codeInput = document.getElementById('verify-code');
  const btnClose  = document.getElementById('btn-close');
  const btnResend = document.getElementById('btn-resend');
  const btnChange = document.getElementById('btn-change');
  const btnConfirm= document.getElementById('btn-confirm');
  const verifyForm= document.getElementById('verify-form');
  const changeForm= document.getElementById('change-email-form');

  const qCsrf = () =>
    (document.querySelector('#verify-form input[name=csrfmiddlewaretoken]') ||
     document.querySelector('.auth-form input[name=csrfmiddlewaretoken]'))?.value || '';

  const show = el => el && el.classList.remove('hidden');
  const hide = el => el && el.classList.add('hidden');
  const setText = (el, t) => { if (el) el.textContent = t; };
  const lockBtn = (btn, lock) => { if (btn) btn.disabled = !!lock; };

  function openModal(){
    modal.classList.add('is-visible'); modal.setAttribute('aria-hidden','false');
    if (codeInput) codeInput.focus(); document.body.style.overflow='hidden';
  }
  function closeModal(){
    modal.classList.remove('is-visible'); modal.setAttribute('aria-hidden','true');
    document.body.style.overflow=''; hide(errorBox); hide(infoBox);
    verifyForm && verifyForm.reset(); hide(changeForm);
  }
  if (modal.classList.contains('is-visible')) openModal();
  btnClose && btnClose.addEventListener('click', closeModal);

  verifyForm && verifyForm.addEventListener('submit', async e => {
    e.preventDefault(); hide(errorBox); hide(infoBox); lockBtn(btnConfirm, true);
    try{
      const fd = new FormData(verifyForm);
      const resp = await fetch(urls.verify, { method:'POST', headers:{'X-CSRFToken': qCsrf()}, body: fd });
      const data = await resp.json();
      if (!resp.ok || !data.ok) { show(errorBox); setText(errorBox, data.error || 'Ошибка подтверждения'); }
      else { window.location.href = data.redirect || '/dashboard/'; }
    } catch { show(errorBox); setText(errorBox, 'Сеть недоступна, попробуйте ещё раз.'); }
    finally { lockBtn(btnConfirm, false); }
  });

  btnResend && btnResend.addEventListener('click', async () => {
    hide(errorBox); hide(infoBox); lockBtn(btnResend, true);
    try{
      const resp = await fetch(urls.resend, { method:'POST', headers:{'X-CSRFToken': qCsrf()} });
      const data = await resp.json();
      if (!resp.ok || !data.ok) { show(errorBox); setText(errorBox, data.error || 'Не удалось отправить код'); }
      else {
        if (data.masked_email) maskedEl.textContent = data.masked_email;
        show(infoBox); setText(infoBox, 'Код повторно отправлен на вашу почту.');
      }
    } catch { show(errorBox); setText(errorBox, 'Сеть недоступна, попробуйте ещё раз.'); }
    finally { lockBtn(btnResend, false); }
  });

  btnChange && btnChange.addEventListener('click', () => changeForm && changeForm.classList.toggle('hidden'));
  changeForm && changeForm.addEventListener('submit', async e => {
    e.preventDefault(); hide(errorBox); hide(infoBox);
    try{
      const fd = new FormData(changeForm);
      const resp = await fetch(urls.change, { method:'POST', headers:{'X-CSRFToken': qCsrf()}, body: fd });
      const data = await resp.json();
      if (!resp.ok || !data.ok) { show(errorBox); setText(errorBox, data.error || 'Не удалось обновить email'); }
      else {
        if (data.masked_email) maskedEl.textContent = data.masked_email;
        show(infoBox); setText(infoBox, 'Email обновлён. Новый код отправлен.');
        changeForm.reset(); hide(changeForm);
      }
    } catch { show(errorBox); setText(errorBox, 'Сеть недоступна, попробуйте ещё раз.'); }
  });
});
