(function () {
  const timer = document.querySelector(".timer[data-ban-until]");
  const el = document.getElementById("countdown");

  if (!timer || !el) return;

  const rawUntil = timer.getAttribute("data-ban-until");
  const targetTs = rawUntil ? Date.parse(rawUntil) : NaN;

  if (Number.isNaN(targetTs)) {
    el.textContent = "—:—:—";
    return;
  }

  function pad(n) {
    return String(n).padStart(2, "0");
  }

  function formatDuration(totalSeconds) {
    const days = Math.floor(totalSeconds / 86400);
    const hours = Math.floor((totalSeconds % 86400) / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;

    if (days > 0) {
      return `${days}д ${pad(hours)}:${pad(minutes)}:${pad(seconds)}`;
    }
    return `${pad(hours)}:${pad(minutes)}:${pad(seconds)}`;
  }

  function tick() {
    const nowTs = Date.now();
    const left = Math.max(0, Math.floor((targetTs - nowTs) / 1000));

    el.textContent = formatDuration(left);

    if (left <= 0) {
      setTimeout(function () {
        window.location.reload();
      }, 1200);
      return;
    }

    setTimeout(tick, 1000);
  }

  tick();
})();