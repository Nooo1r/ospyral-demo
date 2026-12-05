
(function() {
    const canvas = document.getElementById('tpField');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    let stars = [];
    const DPR = window.devicePixelRatio || 1;

    function resize() {
      canvas.width  = Math.floor(window.innerWidth * DPR);
      canvas.height = Math.floor(window.innerHeight * DPR);
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.scale(DPR, DPR);

      spawnStars();
    }

    function spawnStars() {
        stars = [];
        const count = Math.floor((window.innerWidth * window.innerHeight) / 10000);
        for (let i = 0; i < count; i++) {
            stars.push({
                x: Math.random() * window.innerWidth,
                y: Math.random() * window.innerHeight,
                size: Math.random() * 1.5 + 0.5,
                speed: Math.random() * 0.05 + 0.02,
                opacity: Math.random()
            });
        }
    }

    let last = 0;
    function animate(t) {
        if (t - last < 33) return requestAnimationFrame(animate);
        last = t;

        ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
        ctx.fillStyle = "#fff";

        stars.forEach(s => {
            s.y -= s.speed;
            if (s.y < 0) s.y = window.innerHeight;

            ctx.globalAlpha = s.opacity * (0.5 + Math.sin(Date.now() * 0.001 + s.x) * 0.5);
            ctx.beginPath();
            ctx.arc(s.x, s.y, s.size, 0, Math.PI * 2);
            ctx.fill();
        });

        requestAnimationFrame(animate);
    }

    window.addEventListener('resize', resize);
    resize();
    animate();
})();


(function () {
  const PAGEBREAK_TOKEN = "---PAGEBREAK---";
  const SEPARATOR = `\n\n${PAGEBREAK_TOKEN}\n\n`;
  const SPLIT_RE = new RegExp(`\\s*${PAGEBREAK_TOKEN}\\s*`, "g");

  const BASE_PAGE_CAPACITY = 2500;
  const CAPACITY_STEP = 2500;
  const MAX_PAGE_CAPACITY = 10000;
  const TOTAL_SLOTS_LIMIT = 100;

  const contentField = document.getElementById("id_content");
  const pagesField = document.getElementById("id_pages");

  const pagesMetaField = document.getElementById("id_pages_meta");


  const openEditorBtn = document.getElementById("open-editor");
  const openReaderBtn = document.getElementById("open-reader");

  const modal = document.getElementById("tpModal");
  const overlay = modal?.querySelector(".tp-modal__overlay");

  const btnClose = document.getElementById("tpClose");
  const btnSave = document.getElementById("tpSave");
  const btnPrev = document.getElementById("tpPrev");
  const btnNext = document.getElementById("tpNext");
  const btnAdd = document.getElementById("tpAddPage");
  const btnDel = document.getElementById("tpDeletePage");
  const btnInsert = document.getElementById("tpInsertBreak");

  const btnCapDown = document.getElementById("tpCapDown");
  const btnCapUp = document.getElementById("tpCapUp");
  const capValueEl = document.getElementById("tpCapValue");
  const pageSlotsMetaEl = document.getElementById("tpPageSlotsMeta");
  const slotsMetaEl = document.getElementById("tpSlotsMeta");

  const tabButtons = modal?.querySelectorAll(".tp-tab") || [];
  const pageList = document.getElementById("tpPageList");

  const editor = document.getElementById("tpEditor");
  const reader = document.getElementById("tpReader");

  const statPage = document.getElementById("tpStatPage");
  const statChars = document.getElementById("tpStatChars");
  const statTotal = document.getElementById("tpStatTotal");
  const autosave = document.getElementById("tpAutosave");

  const metaPages = document.getElementById("tp-pages-meta");
  const metaChars = document.getElementById("tp-chars-meta");

  const DRAFT_KEY = `ospyral:textproduct:draft:${location.pathname}`;

  const currencySelect = document.getElementById("id_currency");
  const currencyRadios = Array.from(document.querySelectorAll('input[name="currency"]'));
  const currencySymbolEl = document.getElementById("currency-symbol");
  const priceWarningEl = document.getElementById("price-warning");

  const btnAddTop = document.getElementById("tpAddPageTop");
  btnAddTop?.addEventListener("click", () => addPage(true));

  let pages = [];
  let pagesConfig = [];
  let current = 0;
  let dirty = false;
  let mode = "edit";
  let saveTimer = null;
  let bodyScrollY = 0;

  const fontSizeSelect = document.getElementById("tpFontSize");

  function ensurePageConfig(i) {
    if (!pagesConfig[i]) {
      pagesConfig[i] = { align: "left", fontSize: "16", capacity: BASE_PAGE_CAPACITY };
    } else {
      if (!pagesConfig[i].align) pagesConfig[i].align = "left";
      if (!pagesConfig[i].fontSize) pagesConfig[i].fontSize = "16";
      if (!pagesConfig[i].capacity || !Number.isFinite(+pagesConfig[i].capacity)) {
        pagesConfig[i].capacity = BASE_PAGE_CAPACITY;
      }
      pagesConfig[i].capacity = clampCapacity(pagesConfig[i].capacity);
    }
    return pagesConfig[i];
  }

  function getCurrentCurrencyCode() {
    if (currencySelect) {
      const selectedOption = currencySelect.options?.[currencySelect.selectedIndex];
      const rawValue = String(currencySelect.value || "").trim();
      const rawText = String(selectedOption?.textContent || "").trim();
      return normalizeCurrencyCode(rawValue, rawText);
    }

    if (currencyRadios.length) {
      const checked = currencyRadios.find(r => r.checked);
      const rawValue = String(checked?.value || "").trim();

      let rawText = "";
      if (checked) {
        const lbl = checked.closest("label") || document.querySelector(`label[for="${checked.id}"]`);
        rawText = String(lbl?.textContent || "").trim();
      }

      return normalizeCurrencyCode(rawValue, rawText);
    }

    return "";
  }

  function normalizeCurrencyCode(rawValue, rawText) {
    const v = String(rawValue || "").toUpperCase();
    const t = String(rawText || "").toUpperCase();

    if (v.includes("USDT") || t.includes("USDT")) return "USDT";
    if (v.includes("TON") || t.includes("TON")) return "TON";
    if (v.includes("OSP") || t.includes("OSP")) return "OSP";

    return v || t || "";
  }

  function updateCurrencyUI() {
    if (!currencySymbolEl) return;

    const c = getCurrentCurrencyCode();

    const symbolMap = {
      USDT: "USDT",
      TON: "TON",
      OSP: "OSP",
    };

    currencySymbolEl.textContent = symbolMap[c] || c || "—";

    if (priceWarningEl) {
      if (c === "USDT") {
        priceWarningEl.style.display = "";
        priceWarningEl.textContent = "Минимальная стоимость — 5 USDT.";
      } else {
        priceWarningEl.style.display = "none";
      }
    }
  }

  function applyPageConfig() {
    const cfg = ensurePageConfig(current);

    editor.style.textAlign = cfg.align || "left";
    editor.style.fontSize = (cfg.fontSize || "16") + "px";

    if (fontSizeSelect) fontSizeSelect.value = cfg.fontSize || "16";

    modal.querySelectorAll("[data-align]").forEach(b => {
      b.classList.toggle("is-active", b.dataset.align === cfg.align);
    });
  }

  function updateStats() {
    renderStats();
  }

  function clampCapacity(v) {
    const n = parseInt(v, 10) || BASE_PAGE_CAPACITY;
    const clamped = Math.max(BASE_PAGE_CAPACITY, Math.min(MAX_PAGE_CAPACITY, n));
    return Math.round(clamped / CAPACITY_STEP) * CAPACITY_STEP;
  }

  function pageSlotsForCapacity(capacity) {
    return Math.max(1, Math.ceil(clampCapacity(capacity) / BASE_PAGE_CAPACITY));
  }

  function totalUsedSlots() {
    return pages.reduce((sum, _, idx) => {
      const cfg = ensurePageConfig(idx);
      return sum + pageSlotsForCapacity(cfg.capacity);
    }, 0);
  }

  function canAddOneMoreBasePage() {
    return totalUsedSlots() + 1 <= TOTAL_SLOTS_LIMIT;
  }

  function canIncreaseCurrentCapacity() {
    const cfg = ensurePageConfig(current);
    const nextCap = cfg.capacity + CAPACITY_STEP;
    if (nextCap > MAX_PAGE_CAPACITY) return false;

    const currentSlots = pageSlotsForCapacity(cfg.capacity);
    const nextSlots = pageSlotsForCapacity(nextCap);
    const delta = nextSlots - currentSlots;

    return totalUsedSlots() + delta <= TOTAL_SLOTS_LIMIT;
  }

  function updateCapacityControls() {
    const cfg = ensurePageConfig(current);
    const cap = clampCapacity(cfg.capacity);
    cfg.capacity = cap;

    const pageSlots = pageSlotsForCapacity(cap);
    const usedSlots = totalUsedSlots();

    if (capValueEl) capValueEl.textContent = String(cap);
    if (pageSlotsMetaEl) pageSlotsMetaEl.textContent = `Слот страницы: ${pageSlots}`;
    if (slotsMetaEl) slotsMetaEl.textContent = `Слоты: ${usedSlots} / ${TOTAL_SLOTS_LIMIT}`;

    if (btnCapDown) btnCapDown.disabled = cap <= BASE_PAGE_CAPACITY;

    const pageLen = (pages[current] || (editor?.value || "")).length;
    const canDownByLength = pageLen <= (cap - CAPACITY_STEP);
    if (btnCapDown && !canDownByLength && cap > BASE_PAGE_CAPACITY) {
      btnCapDown.disabled = true;
    }

    if (btnCapUp) btnCapUp.disabled = !canIncreaseCurrentCapacity();
  }

  function normalizeAllPages() {
    pages = pages.map(p => sanitizeUserText(p || ""));
  }

  function parseHidden() {
    const n = Math.max(1, parseInt(pagesField.value || "1", 10) || 1);
    const raw = (contentField.value ?? "");
    if (!raw) {
      return Array.from({ length: n }, () => "");
    }

    let arr = raw.split(SPLIT_RE);

    if (arr.length < n) {
      while (arr.length < n) arr.push("");
    } else if (arr.length > n) {
      arr = arr.slice(0, n);
    }

    return arr.length ? arr : [""];
  }

  function writeHidden() {
    normalizeAllPages();
    writePagesMetaHidden();
    contentField.value = pages.join(SEPARATOR);
    pagesField.value = String(Math.max(1, pages.length));
  }

  function buildDraftPayload() {
    if (modal?.classList.contains("is-open") && mode === "edit") {
      pages[current] = editor.value || "";
    }
    normalizeAllPages();

    return {
      ts: Date.now(),
      content: pages.join(SEPARATOR),
      pages: String(Math.max(1, pages.length)),
      pages_meta: (() => {
        const normalized = pages.map((_, idx) => {
          const cfg = ensurePageConfig(idx);
          return {
            align: cfg.align || "left",
            fontSize: String(cfg.fontSize || "16"),
            capacity: clampCapacity(cfg.capacity)
          };
        });
        return JSON.stringify(normalized);
      })(),

      title: document.getElementById("id_title")?.value || "",
      description: document.getElementById("id_description")?.value || "",
      category: document.getElementById("id_category")?.value || "",
      currency: document.getElementById("id_currency")?.value || "",
      price: document.getElementById("id_price")?.value || "",
      keywords: document.getElementById("id_keywords")?.value || "",
      legal1: !!document.getElementById("id_author_confirms_responsibility")?.checked,
      legal2: !!document.getElementById("id_author_confirms_originality")?.checked,
    };
  }

  function saveDraftToLocal() {
    try {
      const payload = buildDraftPayload();
      localStorage.setItem(DRAFT_KEY, JSON.stringify(payload));
    } catch (e) {
    }
  }

  function clearDraftFromLocal() {
    try { localStorage.removeItem(DRAFT_KEY); } catch (e) {}
  }

  function restoreDraftFromLocal() {
    try {
      const raw = localStorage.getItem(DRAFT_KEY);
      if (!raw) return false;

      const d = JSON.parse(raw);
      if (!d || typeof d !== "object") return false;

      const hasServerContent = (contentField.value || "").length > 0 || (document.getElementById("id_title")?.value || "").length > 0;
      if (hasServerContent) {
        const ok = confirm("Найден локальный черновик. Восстановить его? Это может заменить текущие значения в форме.");
        if (!ok) return false;
      }

      if (typeof d.content === "string") contentField.value = d.content;
      if (typeof d.pages === "string") pagesField.value = d.pages;
      if (typeof d.pages_meta === "string" && pagesMetaField) pagesMetaField.value = d.pages_meta;

      const setVal = (id, v) => {
        const el = document.getElementById(id);
        if (el && typeof v === "string") el.value = v;
      };
      setVal("id_title", d.title || "");
      setVal("id_description", d.description || "");
      setVal("id_category", d.category || "");
      setVal("id_currency", d.currency || "");
      setVal("id_price", d.price || "");
      setVal("id_keywords", d.keywords || "");

      const setCheck = (id, v) => {
        const el = document.getElementById(id);
        if (el && typeof v === "boolean") el.checked = v;
      };
      setCheck("id_author_confirms_responsibility", !!d.legal1);
      setCheck("id_author_confirms_originality", !!d.legal2);

      pages = parseHidden();
      const parsedMeta = parsePagesMetaFromHidden();
      pagesConfig = pages.map((_, idx) => {
        const m = parsedMeta[idx] || {};
        return {
          align: m.align || "left",
          fontSize: String(m.fontSize || "16"),
          capacity: clampCapacity(m.capacity || BASE_PAGE_CAPACITY),
        };
      });

      const total = pages.reduce((a, t) => a + (t ? t.length : 0), 0);
      metaPages.textContent = `Страниц: ${pages.length}`;
      metaChars.textContent = `Символов: ${total}`;

      return true;
    } catch (e) {
      return false;
    }
  }

  function setMode(nextMode) {
    mode = nextMode;
    tabButtons.forEach(b => b.classList.toggle("is-active", b.dataset.mode === mode));

    if (mode === "edit") {
      if (editor) editor.hidden = false;
      if (reader) reader.hidden = true;
      editor?.focus();
    } else {
      if (editor) editor.hidden = true;
      if (reader) {
        reader.hidden = false;
        renderReader();
      }
    }
    renderStats();
  }

  function openModal(initialMode) {
    pages = parseHidden();

    const parsedMeta = parsePagesMetaFromHidden();
    pagesConfig = pages.map((_, idx) => {
      const m = parsedMeta[idx] || {};
      return {
        align: m.align || "left",
        fontSize: String(m.fontSize || "16"),
        capacity: clampCapacity(m.capacity || BASE_PAGE_CAPACITY),
      };
    });

    current = Math.min(Math.max(0, current), pages.length - 1);
    dirty = false;

    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");

    setMode(initialMode);

    editor.value = pages[current] || "";
    applyPageConfig();
    updateCapacityControls();

    renderPageList();
    renderStats();
    autosave.textContent = "Открыто";
    lockBodyScroll(true);
  }

  function closeModal(force = false) {
    if (!force && dirty) {
      const ok = confirm("Есть несохранённые изменения. Закрыть без сохранения?");
      if (!ok) return;
    }
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    lockBodyScroll(false);
  }

  function lockBodyScroll(lock) {
    const body = document.body;
    const html = document.documentElement;

    if (lock) {
      bodyScrollY = window.scrollY || window.pageYOffset || 0;

      body.style.position = "fixed";
      body.style.top = `-${bodyScrollY}px`;
      body.style.left = "0";
      body.style.right = "0";
      body.style.width = "100%";
      body.style.overflow = "hidden";

      html.style.overflow = "hidden";
    } else {
      body.style.position = "";
      body.style.top = "";
      body.style.left = "";
      body.style.right = "";
      body.style.width = "";
      body.style.overflow = "";

      html.style.overflow = "";

      window.scrollTo(0, bodyScrollY);
    }
  }

  function renderPageList() {
    pageList.innerHTML = "";
    pages.forEach((txt, idx) => {
      const el = document.createElement("div");
      el.className = "tp-page" + (idx === current ? " is-active" : "");
      const title = document.createElement("div");
      title.className = "tp-page__title";
      title.textContent = `Страница ${idx + 1}`;
      const preview = document.createElement("div");
      preview.className = "tp-page__preview";
      preview.textContent = (txt || "").replace(/\s+/g, " ").slice(0, 80) || "— пусто —";

      el.appendChild(title);
      el.appendChild(preview);
      el.addEventListener("click", () => {
        switchPage(idx);
      });

      pageList.appendChild(el);
    });
  }

  function switchPage(idx) {
    if (mode === "edit") {
      pages[current] = editor.value || "";
    }
    current = idx;

    if (mode === "edit") {
      editor.value = pages[current] || "";
      applyPageConfig();
      
      renderStats();
      editor.focus();
    } else {
      renderReader();
    }

    setTimeout(() => editor.focus(), 50);

    renderPageList();
    renderStats();
  }

  function addPage(afterCurrent = true) {
    if (!canAddOneMoreBasePage()) {
      alert(`Достигнут общий лимит: ${TOTAL_SLOTS_LIMIT} слотов.`);
      return;
    }

    if (mode === "edit") pages[current] = editor.value || "";

    const insertAt = afterCurrent ? current + 1 : pages.length;

    pages.splice(insertAt, 0, "");
    pagesConfig.splice(insertAt, 0, { align: "left", fontSize: "16", capacity: BASE_PAGE_CAPACITY });

    current = insertAt;
    dirty = true;

    if (mode === "edit") editor.value = "";
    applyPageConfig();
    renderPageList();
    renderStats();
    scheduleAutosave();
  }

  function deletePage() {
    if (pages.length <= 1) {
      pages[0] = "";
      pagesConfig[0] = pagesConfig[0] || { align: "left", fontSize: "16", capacity: BASE_PAGE_CAPACITY };
      if (mode === "edit") editor.value = "";
      dirty = true;
      renderPageList();
      renderStats();
      return;
    }

    pages.splice(current, 1);
    pagesConfig.splice(current, 1);

    current = Math.max(0, current - 1);

    dirty = true;
    if (mode === "edit") {
      editor.value = pages[current] || "";
      applyPageConfig();
    }
    renderPageList();
    renderStats();
  }


  function renderReader() {
    const txt = pages[current] || "";
    reader.textContent = txt;
  }

  function parsePagesMetaFromHidden() {
    try {
      const raw = pagesMetaField?.value?.trim();
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return [];
      return parsed.map(item => ({
        align: (item && item.align) || "left",
        fontSize: String((item && item.fontSize) || "16"),
        capacity: clampCapacity(item && item.capacity)
      }));
    } catch {
      return [];
    }
  }

  function writePagesMetaHidden() {
    if (!pagesMetaField) return;
    const normalized = pages.map((_, idx) => {
      const cfg = ensurePageConfig(idx);
      return {
        align: cfg.align || "left",
        fontSize: String(cfg.fontSize || "16"),
        capacity: clampCapacity(cfg.capacity)
      };
    });
    pagesMetaField.value = JSON.stringify(normalized);
  }

  function renderStats() {
    const cfg = ensurePageConfig(current);
    const pageCapacity = clampCapacity(cfg.capacity);

    const pageTxt = pages[current] || (mode === "edit" ? (editor.value || "") : "");
    const pageLen = pageTxt.length;
    const totalLen = pages.reduce((a, t) => a + (t ? t.length : 0), 0);

    statPage.textContent = `Стр. ${current + 1} / ${pages.length}`;
    statChars.textContent = `${pageLen} / ${pageCapacity}`;
    statTotal.textContent = `Всего: ${totalLen}`;

    metaPages.textContent = `Страниц: ${pages.length}`;
    metaChars.textContent = `Символов: ${totalLen}`;
    
    updateOpenEditorButtonState()
    updateCapacityControls();
  }

  function scheduleAutosave() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      saveDraftToLocal();
      autosave.textContent = "Черновик сохранён";
    }, 350);
  }

  function saveNow() {
    if (mode === "edit") pages[current] = editor.value || "";

    writeHidden();
    dirty = false;
    autosave.textContent = "Сохранено ✓";
    renderStats();
  }

  currencySelect?.addEventListener("change", updateCurrencyUI);
  currencyRadios.forEach(r => r.addEventListener("change", updateCurrencyUI));

  openEditorBtn?.addEventListener("click", () => openModal("edit"));
  openReaderBtn?.addEventListener("click", () => openModal("read"));

  btnClose?.addEventListener("click", () => {
    if (dirty) saveNow();
    closeModal(true);
  });

  overlay?.addEventListener("click", () => {
    if (dirty) saveNow();
    closeModal(true);
  });

  btnSave?.addEventListener("click", saveNow);
  btnPrev?.addEventListener("click", () => switchPage(Math.max(0, current - 1)));
  btnNext?.addEventListener("click", () => switchPage(Math.min(pages.length - 1, current + 1)));
  btnAdd?.addEventListener("click", () => addPage(true));
  btnDel?.addEventListener("click", deletePage);

  btnInsert?.addEventListener("click", () => addPage(true));

  tabButtons.forEach(b => {
    b.addEventListener("click", () => setMode(b.dataset.mode));
  });

  editor.addEventListener("input", () => {
    let v = sanitizeUserText(editor.value);

    const pageCapacity = clampCapacity(ensurePageConfig(current).capacity);
    if (v.length > pageCapacity) v = v.substring(0, pageCapacity);

    if (v !== editor.value) {
      const pos = Math.min(editor.selectionStart, v.length);
      editor.value = v;
      editor.selectionStart = editor.selectionEnd = pos;
    }

    pages[current] = editor.value;
    dirty = true;

    renderStats();
    scheduleAutosave();
  });

  function sanitizeUserText(s) {
    if (typeof s !== "string") return "";
    s = s.replace(/\r\n?/g, "\n").replace(/\u0000/g, "");

    s = s.replace(/---PAGEBREAK---/g, "—PAGEBREAK—");

    return s;
  }

  fontSizeSelect?.addEventListener("change", () => {
    const cfg = ensurePageConfig(current);
    cfg.fontSize = fontSizeSelect.value;
    applyPageConfig();
    dirty = true;
    renderStats();
    scheduleAutosave();
  });

  modal?.querySelectorAll("[data-align]").forEach(btn => {
    btn.addEventListener("click", () => {
      const cfg = ensurePageConfig(current);
      cfg.align = btn.dataset.align;
      applyPageConfig();
      dirty = true;
      scheduleAutosave();
    });
  });

  editor.addEventListener("paste", (e) => {
    e.preventDefault();
    const text = (e.clipboardData || window.clipboardData).getData("text/plain");
    if (!text) return;

    const safe = sanitizeUserText(text);

    const start = editor.selectionStart;
    const end = editor.selectionEnd;
    const next = editor.value.slice(0, start) + safe + editor.value.slice(end);

    const pageCapacity = clampCapacity(ensurePageConfig(current).capacity);
    editor.value = next.slice(0, pageCapacity);

    editor.selectionStart = editor.selectionEnd = Math.min(start + safe.length, editor.value.length);

    editor.dispatchEvent(new Event("input", { bubbles: true }));
  });

  editor.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    e.preventDefault();

    const start = editor.selectionStart;
    const end = editor.selectionEnd;
    const indent = "    ";

    editor.value = editor.value.slice(0, start) + indent + editor.value.slice(end);
    editor.selectionStart = editor.selectionEnd = start + indent.length;
    editor.dispatchEvent(new Event("input", { bubbles: true }));
  });

  document.addEventListener("keydown", (e) => {
    if (!modal.classList.contains("is-open")) return;

    if (e.key === "Escape") {
      e.preventDefault();
      closeModal(false);
      return;
    }
    if (e.ctrlKey && e.key.toLowerCase() === "s") {
      e.preventDefault();
      saveNow();
      return;
    }
    if (e.ctrlKey && (e.key === "ArrowRight" || e.key === "ArrowLeft")) {
      e.preventDefault();
      if (e.key === "ArrowRight") switchPage(Math.min(pages.length - 1, current + 1));
      if (e.key === "ArrowLeft") switchPage(Math.max(0, current - 1));
      return;
    }
    if (e.ctrlKey && e.key === "Enter") {
      e.preventDefault();
      saveNow();
      closeModal(true);
      return;
    }
  });

  btnCapUp?.addEventListener("click", () => {
    const cfg = ensurePageConfig(current);
    if (!canIncreaseCurrentCapacity()) return;

    cfg.capacity = clampCapacity(cfg.capacity + CAPACITY_STEP);
    dirty = true;
    renderStats();
    scheduleAutosave();
  });

  btnCapDown?.addEventListener("click", () => {
    const cfg = ensurePageConfig(current);
    const nextCap = clampCapacity(cfg.capacity - CAPACITY_STEP);

    if (nextCap >= cfg.capacity) return;

    const currentTextLen = (pages[current] || editor.value || "").length;
    if (currentTextLen > nextCap) {
      alert(`Нельзя уменьшить: на странице ${currentTextLen} символов, а новый лимит будет ${nextCap}.`);
      return;
    }

    cfg.capacity = nextCap;
    dirty = true;
    renderStats();
    scheduleAutosave();
  });

  (function initMeta() {
    restoreDraftFromLocal();
    updateCurrencyUI();
    setTimeout(updateCurrencyUI, 0);

    updateOpenEditorButtonState()
    pages = parseHidden();

    const parsedMeta = parsePagesMetaFromHidden();
    pagesConfig = pages.map((_, idx) => {
      const m = parsedMeta[idx] || {};
      return {
        align: m.align || "left",
        fontSize: String(m.fontSize || "16"),
        capacity: clampCapacity(m.capacity || BASE_PAGE_CAPACITY),
      };
    });

    const total = pages.reduce((a, t) => a + (t ? t.length : 0), 0);
    metaPages.textContent = `Страниц: ${pages.length}`;
    metaChars.textContent = `Символов: ${total}`;
  })();

  function updateOpenEditorButtonState() {
    const btn = document.getElementById("open-editor");
    if (!btn) return;

    const hasContent = (pages || []).some(p => (p || "").trim().length > 0);
    btn.classList.toggle("has-content", hasContent);
  }

  window.addEventListener("beforeunload", (e) => {
    const formHasData =
      !!(document.getElementById("id_title")?.value ||
        document.getElementById("id_description")?.value ||
        document.getElementById("id_keywords")?.value ||
        contentField.value);

    if (!dirty && !formHasData) return;

    try {
      if (modal?.classList.contains("is-open")) {
        saveNow();
      } else {
        saveDraftToLocal();
      }
    } catch (_) {}

    e.preventDefault();
    e.returnValue = "";
  });

  document.querySelector(".add-product-form")?.addEventListener("submit", () => {
    try {
      if (modal.classList.contains("is-open")) {
        saveNow();
      } else {
        saveDraftToLocal();
      }
    } catch (_) {}

  });

})();