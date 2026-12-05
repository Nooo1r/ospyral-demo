document.addEventListener("DOMContentLoaded", () => {
  const STORAGE_KEY_PANELS = "ospyral_settings_open_panels";
  const STORAGE_KEY_SCROLL = "ospyral_settings_scroll_y";

  const copyText = async (text) => {
    if (!text) return false;

    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (error) {
      try {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
        return true;
      } catch (_) {
        return false;
      }
    }
  };

  document.querySelectorAll("[data-copy-text]").forEach((button) => {
    button.addEventListener("click", async () => {
      const text = button.getAttribute("data-copy-text");
      if (!text) return;

      const copiedText = button.getAttribute("data-copied-text") || "Скопировано";
      const copiedTitle = button.getAttribute("data-copied-title") || "Значение скопировано";
      const idleTitle = button.getAttribute("data-title-idle") || button.getAttribute("title") || "Нажмите, чтобы скопировать";

      const ok = await copyText(text);
      if (!ok) return;

      button.classList.add("is-copied");

      const previousText = button.textContent;
      button.textContent = copiedText;
      button.setAttribute("title", copiedTitle);

      setTimeout(() => {
        button.textContent = previousText;
        button.classList.remove("is-copied");
        button.setAttribute("title", idleTitle);
      }, 1400);
    });
  });

  const getSavedPanels = () => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY_PANELS);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  };

  const savePanels = (ids) => {
    try {
      localStorage.setItem(STORAGE_KEY_PANELS, JSON.stringify(ids));
    } catch (_) {}
  };

  const setPanelState = (button, panel, expanded) => {
    const openText = button.getAttribute("data-open-text") || "Открыть";
    const closeText = button.getAttribute("data-close-text") || "Скрыть";

    if (expanded) {
      panel.removeAttribute("hidden");
      button.setAttribute("aria-expanded", "true");
      button.textContent = closeText;
    } else {
      panel.setAttribute("hidden", "");
      button.setAttribute("aria-expanded", "false");
      button.textContent = openText;
    }
  };

  const toggleButtons = document.querySelectorAll("[data-settings-toggle]");
  const savedPanels = getSavedPanels();

  toggleButtons.forEach((button) => {
    const targetId = button.getAttribute("data-settings-toggle");
    if (!targetId) return;

    const panel = document.getElementById(targetId);
    if (!panel) return;

    const shouldBeOpen = savedPanels.includes(targetId);
    setPanelState(button, panel, shouldBeOpen);

    button.addEventListener("click", () => {
      const isExpanded = button.getAttribute("aria-expanded") === "true";
      const nextExpanded = !isExpanded;

      setPanelState(button, panel, nextExpanded);

      const current = new Set(getSavedPanels());
      if (nextExpanded) current.add(targetId);
      else current.delete(targetId);

      savePanels(Array.from(current));
    });
  });

  const saveScroll = () => {
    try {
      sessionStorage.setItem(STORAGE_KEY_SCROLL, String(window.scrollY || window.pageYOffset || 0));
    } catch (_) {}
  };

  const restoreScroll = () => {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY_SCROLL);
      if (raw === null) return;
      const y = parseInt(raw, 10);
      if (!Number.isNaN(y)) {
        window.scrollTo({ top: y, left: 0, behavior: "auto" });
      }
    } catch (_) {}
  };

  window.addEventListener("beforeunload", saveScroll);
  document.addEventListener("submit", saveScroll);
  restoreScroll();

  const recoveryGrid = document.getElementById("recovery-words-grid");
  const recoveryCopyBtn = document.querySelector("[data-copy-recovery-words]");
  const recoveryCopyNote = document.getElementById("recovery-copy-note");

  const getRecoveryWordsText = () => {
    if (!recoveryGrid) return "";
    return (recoveryGrid.getAttribute("data-recovery-words") || "")
      .trim()
      .replace(/\s+/g, " ");
  };

  const flashRecoveryCopied = () => {
    if (recoveryCopyNote) {
      recoveryCopyNote.hidden = false;
      setTimeout(() => {
        recoveryCopyNote.hidden = true;
      }, 1600);
    }

    if (!recoveryGrid) return;
    recoveryGrid.querySelectorAll("[data-recovery-word]").forEach((el) => {
      el.classList.add("is-copied");
      setTimeout(() => el.classList.remove("is-copied"), 1200);
    });
  };

  if (recoveryCopyBtn && recoveryGrid) {
    recoveryCopyBtn.addEventListener("click", async () => {
      const text = getRecoveryWordsText();
      const ok = await copyText(text);
      if (!ok) return;

      const prev = recoveryCopyBtn.textContent;
      recoveryCopyBtn.textContent = "Скопировано";
      recoveryCopyBtn.classList.add("is-copied");
      flashRecoveryCopied();

      setTimeout(() => {
        recoveryCopyBtn.textContent = prev;
        recoveryCopyBtn.classList.remove("is-copied");
      }, 1400);
    });

    recoveryGrid.querySelectorAll("[data-recovery-word]").forEach((wordBtn) => {
      wordBtn.addEventListener("click", async () => {
        const text = getRecoveryWordsText();
        const ok = await copyText(text);
        if (!ok) return;

        flashRecoveryCopied();
      });
    });
  }

  const toasts = document.querySelectorAll(".toast");

  toasts.forEach((toast) => {
    const closeButton = toast.querySelector(".toast__close");
    const duration = Number(toast.dataset.duration || 5000);

    let removeTimer = null;
    let startedAt = Date.now();
    let remaining = duration;

    const removeToast = () => {
      toast.classList.add("is-leaving");
      setTimeout(() => toast.remove(), 220);
    };

    const startTimers = () => {
      startedAt = Date.now();
      removeTimer = window.setTimeout(removeToast, remaining);

      const timerBar = toast.querySelector(".toast__timer");
      if (timerBar) {
        timerBar.style.animationDuration = `${remaining}ms`;
        timerBar.classList.remove("is-paused");
      }
    };

    const stopTimers = () => {
      clearTimeout(removeTimer);

      const elapsed = Date.now() - startedAt;
      remaining = Math.max(0, remaining - elapsed);

      const timerBar = toast.querySelector(".toast__timer");
      if (timerBar) {
        timerBar.classList.add("is-paused");
      }
    };

    startTimers();

    toast.addEventListener("mouseenter", stopTimers);
    toast.addEventListener("mouseleave", () => {
      if (remaining > 0) startTimers();
    });

    closeButton?.addEventListener("click", () => {
      clearTimeout(removeTimer);
      removeToast();
    });
  });
});