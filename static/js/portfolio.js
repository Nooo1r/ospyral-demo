document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll(".art-thumb-img").forEach(function (img) {
    const fallback = img.parentElement.querySelector(".thumb-fallback");
    if (!fallback) return;

    img.addEventListener("load", function () {
      img.classList.remove("is-hidden");
      fallback.style.display = "none";
    });

    img.addEventListener("error", function () {
      img.classList.add("is-hidden");
      fallback.style.display = "flex";
    });
  });
});