document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.toggle-pass').forEach(btn => {
    const wrap = btn.closest('.password-field');
    const input = wrap ? wrap.querySelector('input[type="password"], input[type="text"]') : null;
    if (!input) return;

    const setState = visible => {
      btn.dataset.state = visible ? 'visible' : 'hidden';
      btn.setAttribute('aria-label', visible ? 'Скрыть пароль' : 'Показать пароль');
      input.type = visible ? 'text' : 'password';
    };

    btn.addEventListener('click', () => {
      const visible = btn.dataset.state !== 'visible';
      setState(visible);
      input.focus({preventScroll:true});
      const v = input.value; input.value=''; input.value=v;
    });
  });
});

    document.addEventListener("DOMContentLoaded", function () {
      document.querySelectorAll("[data-otp-target]").forEach(function (wrap) {
        const targetName = wrap.getAttribute("data-otp-target");
        const hidden = document.querySelector(`input[name="${targetName}"]`);
        const inputs = Array.from(wrap.querySelectorAll(".otp"));

        if (!hidden || !inputs.length) return;

        function syncHidden() {
          hidden.value = inputs.map(i => (i.value || "").replace(/\D/g, "").slice(0, 1)).join("");
        }

        inputs.forEach((input, idx) => {
          input.addEventListener("input", function () {
            input.value = (input.value || "").replace(/\D/g, "").slice(0, 1);
            syncHidden();
            if (input.value && idx < inputs.length - 1) {
              inputs[idx + 1].focus();
              inputs[idx + 1].select?.();
            }
          });

          input.addEventListener("keydown", function (e) {
            if (e.key === "Backspace" && !input.value && idx > 0) {
              inputs[idx - 1].focus();
            }
          });

          input.addEventListener("paste", function (e) {
            const text = (e.clipboardData || window.clipboardData).getData("text") || "";
            const digits = text.replace(/\D/g, "").slice(0, inputs.length);
            if (!digits) return;

            e.preventDefault();
            digits.split("").forEach((ch, i) => {
              if (inputs[i]) inputs[i].value = ch;
            });
            syncHidden();

            const next = inputs[Math.min(digits.length, inputs.length) - 1];
            if (next) next.focus();
          });
        });

        syncHidden();
      });
    });