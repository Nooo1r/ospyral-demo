(function () {
  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) {
      return parts.pop().split(';').shift();
    }
    return '';
  }

  function resolveCsrfToken() {
    if (window.CSRF) return window.CSRF;

    const fromConfig = (window.WALLETS_CONFIG && window.WALLETS_CONFIG.csrfToken) || '';
    if (fromConfig) return fromConfig;

    const fromHidden = document.getElementById('ton-link-csrf')?.value || '';
    if (fromHidden) return fromHidden;

    const fromAnyForm = document.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';
    if (fromAnyForm) return fromAnyForm;

    const fromCookie = getCookie('csrftoken');
    if (fromCookie) return fromCookie;

    return '';
  }

  function secondsFromRetryAfter(res) {
    const h = res.headers?.get?.('Retry-After');
    const n = h ? parseInt(h, 10) : NaN;
    return Number.isFinite(n) ? n : null;
  }

  async function safeRead(res) {
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) {
      try { return await res.json(); } catch { return null; }
    }
    try { return await res.text(); } catch { return null; }
  }

  function normalizeErrorMessage(data) {
    if (!data) return null;
    return data.error || data.detail || data.message || null;
  }

  function lock(el, v) {
    if (el) el.disabled = !!v;
  }

  async function handleResponse(res, { onStatus, contextText } = {}) {
    const data = await safeRead(res);
    const errText = normalizeErrorMessage(data);

    if (res.status === 403) {
      const msg = 'Операция недоступна (возможна остановка/лимиты/2FA).';
      onStatus?.(msg, true, { status: 403, data });
      return { ok: false, status: 403, data, userMessage: msg };
    }

    if (res.status === 429) {
      const retry = secondsFromRetryAfter(res);
      const msg = retry
        ? `Слишком часто. Подождите ${retry} секунд.`
        : 'Слишком часто. Подождите и попробуйте снова.';
      onStatus?.(msg, true, { status: 429, data, retry });
      return { ok: false, status: 429, data, retry, userMessage: msg };
    }

    if (res.status === 400) {
      const msg = errText || 'Неверные данные (код/адрес/сумма).';
      onStatus?.(msg, true, { status: 400, data });
      return { ok: false, status: 400, data, userMessage: msg };
    }

    if (!res.ok) {
      const msg = errText || (contextText ? `Ошибка: ${contextText}` : 'Ошибка запроса.');
      onStatus?.(msg, true, { status: res.status, data });
      return { ok: false, status: res.status, data, userMessage: msg };
    }

    return { ok: true, status: res.status, data };
  }

  async function requestJson(
    url,
    { method = 'GET', body = null, headers = {}, lockEls = [], onStatus, contextText } = {}
  ) {
    (lockEls || []).forEach(el => lock(el, true));

    try {
      const m = String(method || 'GET').toUpperCase();
      const needsCsrf = (m !== 'GET' && m !== 'HEAD' && m !== 'OPTIONS' && m !== 'TRACE');
      const csrfToken = needsCsrf ? resolveCsrfToken() : '';

      if (needsCsrf && !csrfToken) {
        const msg = 'CSRF токен не найден. Обновите страницу и попробуйте снова.';
        onStatus?.(msg, true, { status: 0, data: null });
        return { ok: false, status: 0, data: null, userMessage: msg };
      }

      const opts = {
        method: m,
        headers: {
          ...(needsCsrf ? { 'X-CSRFToken': csrfToken } : {}),
          ...headers,
        },
        credentials: 'same-origin',
      };

      if (body !== null) {
        if (typeof body === 'string') {
          opts.body = body;
        } else {
          opts.headers['Content-Type'] = opts.headers['Content-Type'] || 'application/json';
          opts.body = JSON.stringify(body);
        }
      }

      const res = await fetch(url, opts);
      return await handleResponse(res, { onStatus, contextText });
    } finally {
      (lockEls || []).forEach(el => lock(el, false));
    }
  }

  function initCopyButtons(root = document) {
    root.querySelectorAll('[data-copy]').forEach(btn => {
      if (btn.dataset.copyBound === '1') return;
      btn.dataset.copyBound = '1';

      btn.addEventListener('click', () => {
        const sel = btn.getAttribute('data-copy');
        const el = document.querySelector(sel);
        if (!el) return;

        navigator.clipboard.writeText(el.textContent.trim()).then(() => {
          const oldText = btn.textContent;
          btn.textContent = 'Скопировано';
          setTimeout(() => { btn.textContent = oldText || 'Скопировать'; }, 1500);
        });
      });
    });
  }

  function initStatusBadges(root = document) {
    root.querySelectorAll('[data-wr-status]').forEach(el => {
      if (el.dataset.wrStatusBound === '1') return;
      el.dataset.wrStatusBound = '1';

      const s = (el.getAttribute('data-wr-status') || '').trim();
      const map = {
        PENDING_REVIEW: ['На рассмотрении', '#6b7280'],
        APPROVED: ['Одобрено', '#2563eb'],
        SENT: ['Отправлено', '#f59e0b'],
        CONFIRMED: ['Подтверждено', '#16a34a'],
        REJECTED: ['Отклонено', '#dc2626'],
        FAILED: ['Ошибка', '#b91c1c'],
        CANCELED: ['Отменено', '#374151'],
      };
      const [label, color] = map[s] || [s, '#6b7280'];

      el.textContent = label;
      el.title = s;
      el.style.display = 'inline-block';
      el.style.padding = '3px 8px';
      el.style.borderRadius = '999px';
      el.style.fontSize = '12px';
      el.style.border = '1px solid rgba(255,255,255,.12)';
      el.style.background = 'rgba(255,255,255,.06)';
      el.style.color = color;
    });
  }

  function boot() {
    initCopyButtons();
    initStatusBadges();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot, { once: true });
  } else {
    boot();
  }

  window.WalletsCommon = {
    getCookie,
    resolveCsrfToken,
    secondsFromRetryAfter,
    safeRead,
    normalizeErrorMessage,
    lock,
    requestJson,
    initCopyButtons,
    initStatusBadges,
  };
})();