(function () {
  document.addEventListener("DOMContentLoaded", function () {
    const viewer = document.getElementById("gift-viewer");
    if (!viewer) return;

    const titleEl       = viewer.querySelector(".gift-viewer__title");
    const rarityEl      = viewer.querySelector(".gift-viewer__rarity-badge");
    const canvasEl      = viewer.querySelector(".gift-viewer__canvas-wrapper");
    const modelWrap     = viewer.querySelector(".gift-viewer__model");

    const historyWrap   = viewer.querySelector(".gift-viewer__history");
    const historyCount  = viewer.querySelector(".gift-viewer__history-count");
    const historyList   = viewer.querySelector(".gift-viewer__history-list");

    const buildHistoryItem = (item) => {
      const row = document.createElement("article");
      row.className = "gift-history-item";

      const head = document.createElement("div");
      head.className = "gift-history-item__head";

      const sender = document.createElement("div");
      sender.className = "gift-history-item__sender";
      sender.textContent = item.sender || "Неизвестный отправитель";

      const date = document.createElement("div");
      date.className = "gift-history-item__date";
      date.textContent = item.sent_at || "";

      head.appendChild(sender);
      head.appendChild(date);
      row.appendChild(head);

      if (item.can_view_message && item.message) {
        const msg = document.createElement("div");
        msg.className = "gift-history-item__message";
        msg.textContent = item.message;
        row.appendChild(msg);
      }

      return row;
    };

    const openViewer = (slot) => {
      const title = slot.querySelector(".inventory-slot__label")?.textContent.trim() || "";
      const rarityText = slot.querySelector(".inventory-slot__hint")?.textContent.trim() || "";
      const rarityCode = (slot.dataset.giftRarity || "").toLowerCase();
      const modelUrl = slot.dataset.giftModel || "";
      const historyId = slot.dataset.giftHistoryId || "";

      titleEl.textContent = title;
      rarityEl.textContent = rarityText || rarityCode || "Подарок";

      historyList.innerHTML = "";
      historyWrap.hidden = true;

      if (historyId) {
        const script = document.getElementById(historyId);
        if (script) {
          try {
            const items = JSON.parse(script.textContent || "[]");
            if (Array.isArray(items) && items.length) {
              historyWrap.hidden = false;
              historyCount.textContent = `${items.length} шт.`;

              items.forEach((item) => {
                historyList.appendChild(buildHistoryItem(item));
              });
            }
          } catch (e) {
            console.error("Gift history JSON parse error:", e);
          }
        }
      }

      canvasEl.className = "gift-viewer__canvas-wrapper";
      if (rarityCode) {
        canvasEl.classList.add("gift-viewer__canvas-wrapper--" + rarityCode);
      }

      modelWrap.innerHTML = "";
      if (modelUrl) {
        const mv = document.createElement("model-viewer");
        mv.setAttribute("src", modelUrl);
        mv.setAttribute("alt", title);
        mv.setAttribute("camera-controls", "");
        mv.setAttribute("auto-rotate", "");
        mv.setAttribute("shadow-intensity", "0.9");
        mv.setAttribute("exposure", "1.1");
        mv.className = "gift-viewer__model-tag";
        modelWrap.appendChild(mv);
      } else {
        const ph = document.createElement("div");
        ph.className = "gift-viewer__placeholder";
        ph.textContent = "3D-модель для этого подарка появится позже";
        modelWrap.appendChild(ph);
      }

      viewer.hidden = false;
      document.body.classList.add("has-gift-viewer-open");
    };

    const closeViewer = () => {
      viewer.hidden = true;
      document.body.classList.remove("has-gift-viewer-open");
    };

    const bindSlots = () => {
      document.querySelectorAll(".inventory-slot--gift").forEach((slot) => {
        if (slot.__giftViewerBound) return;
        slot.__giftViewerBound = true;
        slot.addEventListener("click", () => openViewer(slot));
      });
    };

    bindSlots();

    viewer.querySelectorAll("[data-gift-viewer-close]").forEach((btn) => {
      btn.addEventListener("click", closeViewer);
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !viewer.hidden) {
        closeViewer();
      }
    });

    document.addEventListener("gift-slots-updated", bindSlots);
  });
})();