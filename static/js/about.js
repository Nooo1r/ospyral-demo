(function () {
  function startAboutScene() {
    const section = document.getElementById("about-us");
    const stage = document.getElementById("aboutStage");
    const scene = document.getElementById("aboutCapsuleScene");
    const canvas = document.getElementById("aboutTrailCanvas");

    if (!section || !stage || !scene || !canvas) return;

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduceMotion) return;

    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return;

    const capsules = Array.from(scene.querySelectorAll(".person-capsule"));
    if (!capsules.length) return;

    const DPR = Math.min(window.devicePixelRatio || 1, 1.25);
    const EDGE_PAD = 12;
    const TARGET_FRAME_MS = 1000 / 40;

    let width = 0;
    let height = 0;
    let items = [];
    let animationId = null;
    let resizeTimer = null;
    let running = true;
    let inView = true;
    let lastTime = performance.now();
    let lastPaintTime = 0;

    function rand(min, max) {
      return Math.random() * (max - min) + min;
    }

    function clamp(value, min, max) {
      return Math.max(min, Math.min(value, max));
    }

    function hexToRgba(hex, alpha = 1) {
      if (!hex) return `rgba(124, 92, 255, ${alpha})`;

      let value = String(hex).replace("#", "").trim();
      if (value.length === 3) {
        value = value.split("").map((ch) => ch + ch).join("");
      }

      const int = parseInt(value, 16);
      const r = (int >> 16) & 255;
      const g = (int >> 8) & 255;
      const b = int & 255;

      return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    }

    function setupCanvas() {
      width = stage.clientWidth;
      height = stage.clientHeight;

      canvas.width = Math.floor(width * DPR);
      canvas.height = Math.floor(height * DPR);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;

      ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
      ctx.clearRect(0, 0, width, height);
    }

    function getCols() {
      if (width <= 768) return 2;
      if (width <= 1180) return 3;
      return 4;
    }

    function applyResponsiveCapsuleSizing() {
      const isPhone = width <= 768;
      const isSmallPhone = width <= 560;
      const isUltraPhone = width <= 420;

      let preset;

      if (isUltraPhone) {
        preset = {
          capsuleMin: 70,
          capsuleMax: 98,
          supporterMin: 66,
          supporterMax: 92,
          founderMin: 132,
          founderMax: 170,

          capsulePadX: 6,
          capsulePadY: 5,
          supporterPadX: 6,
          supporterPadY: 5,
          founderPadX: 8,
          founderPadY: 6,

          roleSize: 4.2,
          roleLine: 1.0,
          roleTrack: 0.02,
          roleWhiteSpace: "nowrap",

          nameSize: 8.8,
          nameLine: 1.02,

          supporterRoleSize: 3.9,
          supporterNameSize: 8.2,

          founderRoleSize: 4.8,
          founderRoleTrack: 0.025,
          founderNameSize: 11.5
        };
      } else if (isSmallPhone) {
        preset = {
          capsuleMin: 78,
          capsuleMax: 112,
          supporterMin: 74,
          supporterMax: 104,
          founderMin: 148,
          founderMax: 188,

          capsulePadX: 7,
          capsulePadY: 6,
          supporterPadX: 7,
          supporterPadY: 6,
          founderPadX: 9,
          founderPadY: 7,

          roleSize: 4.8,
          roleLine: 1.02,
          roleTrack: 0.025,
          roleWhiteSpace: "nowrap",

          nameSize: 9.6,
          nameLine: 1.03,

          supporterRoleSize: 4.4,
          supporterNameSize: 9.1,

          founderRoleSize: 5.4,
          founderRoleTrack: 0.03,
          founderNameSize: 13
        };
      } else if (isPhone) {
        preset = {
          capsuleMin: 92,
          capsuleMax: 126,
          supporterMin: 86,
          supporterMax: 118,
          founderMin: 170,
          founderMax: 216,

          capsulePadX: 9,
          capsulePadY: 7,
          supporterPadX: 8,
          supporterPadY: 7,
          founderPadX: 12,
          founderPadY: 8,

          roleSize: 5.8,
          roleLine: 1.05,
          roleTrack: 0.04,
          roleWhiteSpace: "nowrap",

          nameSize: 11.2,
          nameLine: 1.05,

          supporterRoleSize: 5.2,
          supporterNameSize: 10.5,

          founderRoleSize: 6.2,
          founderRoleTrack: 0.05,
          founderNameSize: 14.8
        };
      } else if (width <= 1024) {
        preset = {
          capsuleMin: 118,
          capsuleMax: 150,
          supporterMin: 108,
          supporterMax: 138,
          founderMin: 210,
          founderMax: 260,

          capsulePadX: 13,
          capsulePadY: 10,
          supporterPadX: 11,
          supporterPadY: 9,
          founderPadX: 17,
          founderPadY: 12,

          roleSize: 8.2,
          roleLine: 1.12,
          roleTrack: 0.08,
          roleWhiteSpace: "normal",

          nameSize: 13.8,
          nameLine: 1.1,

          supporterRoleSize: 7.2,
          supporterNameSize: 12.4,

          founderRoleSize: 9,
          founderRoleTrack: 0.1,
          founderNameSize: 18.5
        };
      } else {
        preset = {
          capsuleMin: 168,
          capsuleMax: 320,
          supporterMin: 154,
          supporterMax: 260,
          founderMin: 278,
          founderMax: 360,

          capsulePadX: 18,
          capsulePadY: 14,
          supporterPadX: 16,
          supporterPadY: 12,
          founderPadX: 24,
          founderPadY: 19,

          roleSize: 11,
          roleLine: 1.2,
          roleTrack: 0.14,
          roleWhiteSpace: "normal",

          nameSize: 17,
          nameLine: 1.15,

          supporterRoleSize: 10,
          supporterNameSize: 15,

          founderRoleSize: 12,
          founderRoleTrack: 0.16,
          founderNameSize: 25
        };
      }

      const safeCapsuleMax = Math.max(88, Math.min(preset.capsuleMax, width - 16));
      const safeSupporterMax = Math.max(84, Math.min(preset.supporterMax, width - 16));
      const safeFounderMax = Math.max(140, Math.min(preset.founderMax, width - 20));

      scene.style.setProperty("--capsule-min", `${Math.min(preset.capsuleMin, safeCapsuleMax)}px`);
      scene.style.setProperty("--capsule-max", `${safeCapsuleMax}px`);

      scene.style.setProperty("--supporter-min", `${Math.min(preset.supporterMin, safeSupporterMax)}px`);
      scene.style.setProperty("--supporter-max", `${safeSupporterMax}px`);

      scene.style.setProperty("--founder-min", `${Math.min(preset.founderMin, safeFounderMax)}px`);
      scene.style.setProperty("--founder-max", `${safeFounderMax}px`);

      scene.style.setProperty("--capsule-pad-x", `${preset.capsulePadX}px`);
      scene.style.setProperty("--capsule-pad-y", `${preset.capsulePadY}px`);

      scene.style.setProperty("--supporter-pad-x", `${preset.supporterPadX}px`);
      scene.style.setProperty("--supporter-pad-y", `${preset.supporterPadY}px`);

      scene.style.setProperty("--founder-pad-x", `${preset.founderPadX}px`);
      scene.style.setProperty("--founder-pad-y", `${preset.founderPadY}px`);

      scene.style.setProperty("--role-size", `${preset.roleSize}px`);
      scene.style.setProperty("--role-line", String(preset.roleLine));
      scene.style.setProperty("--role-track", `${preset.roleTrack}em`);
      scene.style.setProperty("--role-white-space", preset.roleWhiteSpace);

      scene.style.setProperty("--name-size", `${preset.nameSize}px`);
      scene.style.setProperty("--name-line", String(preset.nameLine));

      scene.style.setProperty("--supporter-role-size", `${preset.supporterRoleSize}px`);
      scene.style.setProperty("--supporter-name-size", `${preset.supporterNameSize}px`);

      scene.style.setProperty("--founder-role-size", `${preset.founderRoleSize}px`);
      scene.style.setProperty("--founder-role-track", `${preset.founderRoleTrack}em`);
      scene.style.setProperty("--founder-name-size", `${preset.founderNameSize}px`);
    }

    function seedPosition(index, w, h, founder) {
      if (founder) {
        return {
          x: width * 0.18,
          y: height * 0.72
        };
      }

      const cols = getCols();
      const rows = Math.ceil(capsules.length / cols);
      const col = index % cols;
      const row = Math.floor(index / cols);

      const cellW = width / cols;
      const topBand = Math.max(32, height * 0.10);
      const bandH = Math.max(300, height - topBand - 24);
      const cellH = bandH / rows;

      const minX = col * cellW + EDGE_PAD;
      const maxX = (col + 1) * cellW - w - EDGE_PAD;
      const minY = topBand + row * cellH;
      const maxY = topBand + (row + 1) * cellH - h - EDGE_PAD;

      return {
        x: rand(minX, Math.max(minX, maxX)),
        y: rand(minY, Math.max(minY, maxY))
      };
    }

    function buildItems() {
      const isCompact = width < 900;

      items = capsules.map((el, index) => {
        const founder = el.classList.contains("founder");
        const supporter = el.classList.contains("supporter");

        const w = el.offsetWidth;
        const h = el.offsetHeight;
        const pos = seedPosition(index, w, h, founder);

        const baseSpeed = founder ? 0.26 : supporter ? 0.56 : 0.44;

        return {
          el,
          w,
          h,
          x: clamp(pos.x, EDGE_PAD, width - w - EDGE_PAD),
          y: clamp(pos.y, EDGE_PAD, height - h - EDGE_PAD),
          vx: (Math.random() > 0.5 ? 1 : -1) * rand(baseSpeed * 0.8, baseSpeed * 1.15),
          vy: (Math.random() > 0.5 ? 1 : -1) * rand(baseSpeed * 0.55, baseSpeed),
          founder,
          supporter,
          color: getComputedStyle(el).getPropertyValue("--accent").trim() || "#7c5cff",
          trail: [],
          trailMax: founder ? (isCompact ? 28 : 40) : supporter ? (isCompact ? 14 : 20) : (isCompact ? 18 : 26),
          trailWidth: founder ? 10 : supporter ? 5 : 7,
          glowRadius: founder ? 32 : supporter ? 16 : 22,
          driftSeed: Math.random() * Math.PI * 2,
          lastTrailX: 0,
          lastTrailY: 0
        };
      });

      items.forEach((item) => {
        item.lastTrailX = item.x + item.w / 2;
        item.lastTrailY = item.y + item.h / 2;
      });
    }

    function clampItems() {
      items.forEach((item) => {
        item.w = item.el.offsetWidth;
        item.h = item.el.offsetHeight;
        item.x = clamp(item.x, EDGE_PAD, width - item.w - EDGE_PAD);
        item.y = clamp(item.y, EDGE_PAD, height - item.h - EDGE_PAD);
      });
    }

    function pushTrail(item) {
      const cx = item.x + item.w / 2;
      const cy = item.y + item.h / 2;

      const dx = cx - item.lastTrailX;
      const dy = cy - item.lastTrailY;
      const distSq = dx * dx + dy * dy;
      const minStep = item.founder ? 7 : item.supporter ? 9 : 8;

      if (distSq < minStep * minStep) return;

      item.lastTrailX = cx;
      item.lastTrailY = cy;

      item.trail.push({ x: cx, y: cy });

      if (item.trail.length > item.trailMax) {
        item.trail.shift();
      }
    }

    function drawTrail(item) {
      const pts = item.trail;
      if (pts.length < 2) return;

      ctx.save();
      ctx.globalCompositeOperation = "lighter";

      for (let i = 2; i < pts.length; i += 2) {
        const prev = pts[i - 2];
        const curr = pts[i];
        const progress = i / (pts.length - 1);

        ctx.beginPath();
        ctx.moveTo(prev.x, prev.y);
        ctx.lineTo(curr.x, curr.y);
        ctx.lineCap = "round";
        ctx.strokeStyle = hexToRgba(item.color, 0.025 + progress * 0.18);
        ctx.lineWidth = 0.8 + progress * item.trailWidth;
        ctx.stroke();
      }

      const head = pts[pts.length - 1];
      const glow = ctx.createRadialGradient(
        head.x, head.y, 0,
        head.x, head.y, item.glowRadius
      );

      glow.addColorStop(0, hexToRgba(item.color, item.founder ? 0.20 : 0.14));
      glow.addColorStop(0.42, hexToRgba(item.color, 0.07));
      glow.addColorStop(1, hexToRgba(item.color, 0));

      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(head.x, head.y, item.glowRadius, 0, Math.PI * 2);
      ctx.fill();

      ctx.restore();
    }

    function resolveCollisions() {
      for (let i = 0; i < items.length; i++) {
        for (let j = i + 1; j < items.length; j++) {
          const a = items[i];
          const b = items[j];

          const overlap =
            a.x < b.x + b.w &&
            a.x + a.w > b.x &&
            a.y < b.y + b.h &&
            a.y + a.h > b.y;

          if (!overlap) continue;

          const overlapX = Math.min(a.x + a.w - b.x, b.x + b.w - a.x);
          const overlapY = Math.min(a.y + a.h - b.y, b.y + b.h - a.y);

          if (overlapX < overlapY) {
            const shift = overlapX / 2 + 1;
            if (a.x < b.x) {
              a.x -= shift;
              b.x += shift;
            } else {
              a.x += shift;
              b.x -= shift;
            }
            a.vx *= -1;
            b.vx *= -1;
          } else {
            const shift = overlapY / 2 + 1;
            if (a.y < b.y) {
              a.y -= shift;
              b.y += shift;
            } else {
              a.y += shift;
              b.y -= shift;
            }
            a.vy *= -1;
            b.vy *= -1;
          }

          a.x = clamp(a.x, EDGE_PAD, width - a.w - EDGE_PAD);
          a.y = clamp(a.y, EDGE_PAD, height - a.h - EDGE_PAD);
          b.x = clamp(b.x, EDGE_PAD, width - b.w - EDGE_PAD);
          b.y = clamp(b.y, EDGE_PAD, height - b.h - EDGE_PAD);
        }
      }
    }

    function render(now) {
      if (!running || !inView) return;

      if (now - lastPaintTime < TARGET_FRAME_MS) {
        animationId = requestAnimationFrame(render);
        return;
      }

      const dt = Math.min((now - lastTime) / 16.6667, 1.4);
      lastTime = now;
      lastPaintTime = now;

      ctx.clearRect(0, 0, width, height);

      items.forEach((item) => {
        const t = now * 0.001;
        const driftX = Math.sin(t + item.driftSeed) * (item.founder ? 0.10 : 0.18);
        const driftY = Math.cos(t * 1.17 + item.driftSeed) * (item.founder ? 0.09 : 0.15);

        item.x += (item.vx + driftX) * dt * 1.45;
        item.y += (item.vy + driftY) * dt * 1.45;

        if (item.x <= EDGE_PAD || item.x >= width - item.w - EDGE_PAD) {
          item.vx *= -1;
          item.x = clamp(item.x, EDGE_PAD, width - item.w - EDGE_PAD);
        }

        if (item.y <= EDGE_PAD || item.y >= height - item.h - EDGE_PAD) {
          item.vy *= -1;
          item.y = clamp(item.y, EDGE_PAD, height - item.h - EDGE_PAD);
        }
      });

      resolveCollisions();

      items.forEach((item) => {
        pushTrail(item);
        drawTrail(item);
      });

      items.forEach((item) => {
        item.el.style.transform = `translate3d(${item.x}px, ${item.y}px, 0)`;
      });

      animationId = requestAnimationFrame(render);
    }

    function init() {
      cancelAnimationFrame(animationId);
      setupCanvas();
      applyResponsiveCapsuleSizing();
      buildItems();
      clampItems();
      lastTime = performance.now();
      lastPaintTime = 0;
      running = true;
      animationId = requestAnimationFrame(render);
    }

    function onResize() {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(init, 120);
    }

    function onVisibilityChange() {
      if (document.hidden) {
        running = false;
        cancelAnimationFrame(animationId);
        return;
      }

      running = true;
      lastTime = performance.now();
      lastPaintTime = 0;
      animationId = requestAnimationFrame(render);
    }

    const observer = new IntersectionObserver(
      (entries) => {
        inView = Boolean(entries[0] && entries[0].isIntersecting);

        if (!inView) {
          cancelAnimationFrame(animationId);
          return;
        }

        if (running) {
          lastTime = performance.now();
          lastPaintTime = 0;
          animationId = requestAnimationFrame(render);
        }
      },
      { threshold: 0.08 }
    );

    observer.observe(section);
    window.addEventListener("resize", onResize);
    document.addEventListener("visibilitychange", onVisibilityChange);

    init();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", startAboutScene, { once: true });
  } else {
    startAboutScene();
  }
})();