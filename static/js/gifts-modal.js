document.addEventListener("DOMContentLoaded", () => {
  const modal = document.getElementById("gift-preview-modal");
  if (!modal) return;

  const backdrop  = modal.querySelector(".gift-modal-backdrop");
  const closeBtn  = modal.querySelector(".gift-modal-close");
  const titleEl   = document.getElementById("gift-modal-title");
  const descEl    = document.getElementById("gift-modal-description");
  const rarityEl  = document.getElementById("gift-modal-rarity");
  const splashImg = document.getElementById("gift-modal-splash-img");

  function openFromItem(item) {
    const title = item.dataset.giftTitle || "Подарок";
    const desc  = item.dataset.giftDescription || "";
    const rarity = item.dataset.giftRarity || "";
    const splash = item.dataset.giftSplash || "";

    titleEl.textContent  = title;
    descEl.textContent   = desc;
    rarityEl.textContent = rarity;

    if (splash) {
      splashImg.src = splash;
      splashImg.hidden = false;
    } else {
      splashImg.hidden = true;
      splashImg.removeAttribute("src");
    }

    modal.hidden = false;
    document.body.classList.add("no-scroll");
  }

  function close() {
    modal.hidden = true;
    document.body.classList.remove("no-scroll");
  }

  document.querySelectorAll(".js-gift-preview").forEach(item => {
    item.addEventListener("click", () => openFromItem(item));
  });

  backdrop.addEventListener("click", close);
  closeBtn.addEventListener("click", close);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.hidden) {
      close();
    }
  });
});