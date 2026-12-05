(function () {
  const hubRoot = document.querySelector(".hub-root") || document.body;
  // --------------------------------
  // Таймер ограничения шаблонов
  // --------------------------------
  (function initCooldownTimer() {
    const timerEl = document.getElementById("cooldown-timer");
    const holder = document.getElementById("hubRoot");

    if (!timerEl || !holder) {
      return;
    }

    const raw = holder.getAttribute("data-remaining") || "0";
    let remain = parseInt(raw, 10);
    if (!Number.isFinite(remain) || remain <= 0) {
      timerEl.textContent = "00:00:00";
      return;
    }

    const fmt = (n) => (n < 10 ? "0" + n : String(n));

    function tick() {
      if (remain <= 0) {
        timerEl.textContent = "00:00:00";
        return;
      }
      const h = Math.floor(remain / 3600);
      const m = Math.floor((remain % 3600) / 60);
      const s = remain % 60;
      timerEl.textContent = `${fmt(h)}:${fmt(m)}:${fmt(s)}`;
      remain -= 1;
      window.setTimeout(tick, 1000);
    }

    tick();
  })();

  // --------------------------------
  // Лёгкий 3D-наклон карточек
  // --------------------------------
  (function initTilt() {
    const supportsHover = window.matchMedia("(hover: hover)").matches;
    if (!supportsHover) return;

    const cards = hubRoot.querySelectorAll(".hub-card[data-tilt]");
    if (!cards.length) return;

    const MAX_TILT = 7;

    cards.forEach((card) => {
      const inner = card.querySelector(".card-3d") || card;
      let raf = null;

      function onMove(e) {
        const rect = card.getBoundingClientRect();
        if (!rect.width || !rect.height) return;

        const x = (e.clientX - rect.left) / rect.width - 0.5;
        const y = (e.clientY - rect.top) / rect.height - 0.5;

        const rx = (y * -MAX_TILT).toFixed(2);
        const ry = (x * MAX_TILT).toFixed(2);

        if (raf) cancelAnimationFrame(raf);
        raf = requestAnimationFrame(() => {
          inner.style.transform =
            `perspective(900px) rotateX(${rx}deg) rotateY(${ry}deg)`;
        });
      }

      function reset() {
        if (raf) {
          cancelAnimationFrame(raf);
          raf = null;
        }
        inner.style.transform =
          "perspective(900px) rotateX(0deg) rotateY(0deg)";
      }

      card.addEventListener("pointermove", onMove, { passive: true });
      card.addEventListener("pointerleave", reset);
    });
  })();

  // --------------------------------
  // УЛУЧШАЙЗЕР ДЛЯ ПЛАВИЛЬНИ
  // --------------------------------

  (function initForgeFilter() {
    const targetSelect = hubRoot.querySelector("#id_target_rarity");
    const forgeForm = hubRoot.querySelector("#forge-inventory-form");
    const slots = forgeForm
      ? forgeForm.querySelectorAll(".forge-slot")
      : [];

    const hiddenInputs = forgeForm
      ? forgeForm.querySelectorAll("input[name='source_templates']")
      : [];

    const modal = hubRoot.querySelector("[data-inventory-modal]");
    const inventoryItems = modal
      ? modal.querySelectorAll(".forge-inventory-item")
      : [];

    if (!targetSelect || !forgeForm || !slots.length || !modal || !inventoryItems.length) {
      return;
    }

    const requiredSourceByTarget = {
      BRONZE: "COMMON",
      SILVER: "BRONZE",
      GOLD: "SILVER",
      STAR: "GOLD",
      GALAXY: "STAR",
    };

    const readable = {
      COMMON: "обычные подарки",
      BRONZE: "бронзовые подарки",
      SILVER: "серебряные подарки",
      GOLD: "золотые подарки",
      STAR: "звёздные подарки",
      GALAXY: "галактические подарки",
    };

    const requirementHint = hubRoot.querySelector(
      "[data-forge-required-rarity]"
    );
    const inventoryHint = modal.querySelector("[data-inventory-hint]");
    const emptyHint = modal.querySelector("[data-inventory-empty]");

    let activeSlotIndex = null;

    function getRequiredSource() {
      const targetVal = targetSelect.value;
      return requiredSourceByTarget[targetVal] || null;
    }

    function updateRequirementHint() {
      const requiredSource = getRequiredSource();
      if (requirementHint) {
        if (requiredSource) {
          const label = readable[requiredSource] || requiredSource;
          requirementHint.textContent =
            "Для этой плавки можно использовать только " + label + ".";
        } else {
          requirementHint.textContent = "";
        }
      }

      if (inventoryHint) {
        if (requiredSource) {
          const label = readable[requiredSource] || requiredSource;
          inventoryHint.textContent =
            "Отображаются только " + label + " из вашего инвентаря.";
        } else {
          inventoryHint.textContent = "Выберите целевую редкость для плавки.";
        }
      }
    }

    function computeUsedTemplateCounts(ignoreIndex) {
      const used = {};
      hiddenInputs.forEach((input, idx) => {
        const val = input.value;
        if (!val) return;
        if (typeof ignoreIndex === "number" && idx === ignoreIndex) return;
        used[val] = (used[val] || 0) + 1;
      });
      return used;
    }

    function refreshInventoryList() {
      const requiredSource = getRequiredSource();
      const usedCounts = computeUsedTemplateCounts(activeSlotIndex);
      let visibleCount = 0;

      inventoryItems.forEach((item) => {
        const rarity = item.dataset.rarity || "";
        const id = item.dataset.templateId || "";
        const maxAmount = parseInt(item.dataset.amount || "0", 10) || 0;
        const usedCount = usedCounts[id] || 0;

        let allowed = true;

        if (requiredSource && rarity !== requiredSource) {
          allowed = false;
        }

        if (maxAmount > 0 && usedCount >= maxAmount) {
          allowed = false;
        }

        if (allowed) {
          item.classList.remove("is-disabled");
          item.hidden = false;
          visibleCount += 1;
        } else {
          item.classList.add("is-disabled");
          item.hidden = true;
        }
      });

      if (emptyHint) {
        emptyHint.hidden = visibleCount > 0;
      }
    }

    function openModal(forSlotIndex) {
      activeSlotIndex = forSlotIndex;
      modal.hidden = false;
      modal.classList.add("is-open");
      updateRequirementHint();
      refreshInventoryList();
    }

    function closeModal() {
      modal.classList.remove("is-open");
      modal.hidden = true;
      activeSlotIndex = null;
    }

    slots.forEach((slot, index) => {
      const openBtn = slot.querySelector("[data-open-inventory]");
      const clearBtn = slot.querySelector(".forge-slot-clear");
      const labelEl = slot.querySelector("[data-slot-label]");
      const subEl = slot.querySelector("[data-slot-sub]");
      const thumbEl = slot.querySelector("[data-slot-thumb]");
      const hidden = hiddenInputs[index];

      if (!openBtn || !hidden) return;

      openBtn.addEventListener("click", () => {
        openModal(index);
      });

      if (clearBtn) {
        clearBtn.addEventListener("click", () => {
          hidden.value = "";
          slot.dataset.templateId = "";
          if (thumbEl) {
            thumbEl.innerHTML =
              '<span class="forge-slot-plus">＋</span>';
          }
          if (labelEl) {
            labelEl.textContent = "Выбрать подарок";
          }
          if (subEl) {
            subEl.textContent = "Слот пуст";
          }
        });
      }
    });

    inventoryItems.forEach((item) => {
      item.addEventListener("click", () => {
        if (item.classList.contains("is-disabled")) return;
        if (activeSlotIndex === null) return;

        const id = item.dataset.templateId || "";
        const title = item.dataset.title || "Подарок";
        const rarity = item.dataset.rarity || "";
        const img = item.dataset.img || "";

        const slot = slots[activeSlotIndex];
        const hidden = hiddenInputs[activeSlotIndex];
        if (!slot || !hidden) return;

        const labelEl = slot.querySelector("[data-slot-label]");
        const subEl = slot.querySelector("[data-slot-sub]");
        const thumbEl = slot.querySelector("[data-slot-thumb]");

        hidden.value = id;
        slot.dataset.templateId = id;

        if (labelEl) labelEl.textContent = title;
        if (subEl) {
          const rarityLabel = readable[rarity] || "";
          subEl.textContent = rarityLabel || "Выбран подарок";
        }

        if (thumbEl) {
          if (img) {
            thumbEl.innerHTML =
              `<img src="${img}" alt="${title}" class="forge-slot-thumb-img">`;
          } else {
            thumbEl.innerHTML =
              '<span class="forge-slot-gift-icon">🎁</span>';
          }
        }

        closeModal();
      });
    });

    modal.addEventListener("click", (e) => {
      const target = e.target;
      if (
        target.matches("[data-close-modal]") ||
        target === modal.querySelector(".forge-inventory-backdrop")
      ) {
        closeModal();
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !modal.hidden) {
        closeModal();
      }
    });

    if (!targetSelect.value) {
      targetSelect.value = "BRONZE";
    }

    updateRequirementHint();

    targetSelect.addEventListener("change", () => {
      updateRequirementHint();

      slots.forEach((slot, index) => {
        const hidden = hiddenInputs[index];
        if (!hidden) return;

        hidden.value = "";
        slot.dataset.templateId = "";

        const labelEl = slot.querySelector("[data-slot-label]");
        const subEl   = slot.querySelector("[data-slot-sub]");
        const thumbEl = slot.querySelector("[data-slot-thumb]");

        if (labelEl) {
          labelEl.textContent = "Выбрать подарок";
        }
        if (subEl) {
          subEl.textContent = "";
        }
        if (thumbEl) {
          thumbEl.innerHTML = '<span class="forge-slot-plus">＋</span>';
        }
      });

      if (!modal.hidden) {
        refreshInventoryList();
      }
    });


  })();
})();