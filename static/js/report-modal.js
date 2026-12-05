document.addEventListener("DOMContentLoaded", () => {
  const openers = document.querySelectorAll("[data-open-report-modal]");
  const closers = document.querySelectorAll("[data-close-report-modal]");

  const modalMap = {
    profile: document.getElementById("reportProfileModal"),
    text: document.getElementById("reportTextModal"),
    art: document.getElementById("reportArtworkModal"),
  };

  function openModal(modal) {
    if (!modal) return;
    modal.hidden = false;
    document.body.classList.add("report-modal-open");
  }

  function closeModal(modal) {
    if (!modal) return;
    modal.hidden = true;
    document.body.classList.remove("report-modal-open");
  }

  openers.forEach(btn => {
    btn.addEventListener("click", () => {
      const key = btn.getAttribute("data-open-report-modal");
      openModal(modalMap[key]);
    });
  });

  closers.forEach(btn => {
    btn.addEventListener("click", () => {
      const modal = btn.closest(".report-modal");
      closeModal(modal);
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    Object.values(modalMap).forEach(closeModal);
  });
});