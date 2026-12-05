/* Use the source form's native POST flow. The beta AJAX code expects receipt
   elements absent from its current template; the native flow renders the
   existing purchase_done branch without changing the template or its design. */
window.addEventListener('submit', event => {
  if (event.target.id === 'purchaseForm') event.stopImmediatePropagation();
}, true);
