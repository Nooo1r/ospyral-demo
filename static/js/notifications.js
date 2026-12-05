document.addEventListener("DOMContentLoaded", () => {
  initNotificationFilters();
  initNotificationCards();
});

function initNotificationFilters() {
  const form = document.getElementById("notifications-filters");
  if (!form) return;

  const selects = form.querySelectorAll("select");
  selects.forEach((select) => {
    select.addEventListener("change", () => {
      form.submit();
    });
  });
}

function initNotificationCards() {
  const cards = document.querySelectorAll("[data-card]");
  if (!cards.length) return;

  cards.forEach((card, index) => {
    card.animate(
      [
        { opacity: 0, transform: "translateY(10px)" },
        { opacity: 1, transform: "translateY(0)" }
      ],
      {
        duration: 280,
        delay: index * 40,
        easing: "ease-out",
        fill: "both"
      }
    );
  });
}