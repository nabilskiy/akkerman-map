/* Akkerman horse tram: closed car, one horse, 12 versts/hour. */
(function (global) {
  const PATH_URL = "output/horse_tram_iso.json";

  let viewer = null;
  let canvas = null;
  let ctx = null;
  let route = null;
  let lengths = [];
  let total = 0;
  let enabled = false;
  let visible = false;
  let dist = 0;
  let pauseLeft = 0;
  let pausedThisLap = false;
  let lastTs = 0;
  let raf = 0;

  function resize() {
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    canvas.width = Math.max(1, Math.round(w * dpr));
    canvas.height = Math.max(1, Math.round(h * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function buildLengths(path) {
    lengths = [0];
    for (let i = 1; i < path.length; i++) {
      const dx = path[i][0] - path[i - 1][0];
      const dy = path[i][1] - path[i - 1][1];
      lengths.push(lengths[i - 1] + Math.hypot(dx, dy));
    }
    total = lengths[lengths.length - 1] || 1;
  }

  function pointAt(distance) {
    const path = route.path;
    let d = ((distance % total) + total) % total;
    let i = 1;
    while (i < lengths.length && lengths[i] < d) i++;
    const i0 = Math.max(0, i - 1);
    const i1 = Math.min(path.length - 1, i);
    const span = lengths[i1] - lengths[i0] || 1;
    const t = (d - lengths[i0]) / span;
    const x = path[i0][0] + (path[i1][0] - path[i0][0]) * t;
    const y = path[i0][1] + (path[i1][1] - path[i0][1]) * t;
    const lookPx = 12 * ((route && route.iso_scale) || 3.2) / 1.2;
    const look = Math.min(total, d + lookPx);
    const ahead = pointAhead(look);
    return { x, y, dx: ahead.x - x, dy: ahead.y - y };
  }

  function pointAhead(distance) {
    const path = route.path;
    let d = ((distance % total) + total) % total;
    let i = 1;
    while (i < lengths.length && lengths[i] < d) i++;
    const i0 = Math.max(0, i - 1);
    const i1 = Math.min(path.length - 1, i);
    const span = lengths[i1] - lengths[i0] || 1;
    const t = (d - lengths[i0]) / span;
    return {
      x: path[i0][0] + (path[i1][0] - path[i0][0]) * t,
      y: path[i0][1] + (path[i1][1] - path[i0][1]) * t,
    };
  }

  function imageToScreen(px, py) {
    const item = viewer.world.getItemAt(0);
    if (!item) return null;
    const vp = item.imageToViewportCoordinates(px, py);
    return viewer.viewport.viewportToViewerElementCoordinates(vp);
  }

  function shade(hex, amount) {
    const n = parseInt(hex.slice(1), 16);
    const rgb = [n >> 16, (n >> 8) & 255, n & 255].map(function (c) {
      return Math.max(0, Math.min(255, Math.round(c + amount)));
    });
    return "rgb(" + rgb.join(",") + ")";
  }

  function fillPoly(pts, color) {
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y);
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
  }

  function drawIsoBox(cx, cy, dir, side, length, width, height, color) {
    const hx = dir.x * length * 0.5;
    const hy = dir.y * length * 0.5;
    const wx = side.x * width * 0.5;
    const wy = side.y * width * 0.5;
    const ground = [
      { x: cx - hx - wx, y: cy - hy - wy },
      { x: cx + hx - wx, y: cy + hy - wy },
      { x: cx + hx + wx, y: cy + hy + wy },
      { x: cx - hx + wx, y: cy - hy + wy },
    ];
    const top = ground.map(function (p) {
      return { x: p.x, y: p.y - height };
    });
    const faces = [
      { pts: [ground[0], ground[1], top[1], top[0]], depth: ground[0].y + ground[1].y, tone: -28 },
      { pts: [ground[1], ground[2], top[2], top[1]], depth: ground[1].y + ground[2].y, tone: -12 },
      { pts: [ground[2], ground[3], top[3], top[2]], depth: ground[2].y + ground[3].y, tone: -36 },
      { pts: [ground[3], ground[0], top[0], top[3]], depth: ground[3].y + ground[0].y, tone: -20 },
    ];
    faces.sort(function (a, b) {
      return a.depth - b.depth;
    });
    faces.forEach(function (face) {
      fillPoly(face.pts, shade(color, face.tone));
    });
    fillPoly(top, color);
  }

  function metersAlong() {
    const lengthM = route && route.length_m ? route.length_m : 6109;
    return (dist / total) * lengthM;
  }

  function drawSprite(sx, sy, dirX, dirY, scale) {
    const len = Math.hypot(dirX, dirY) || 1;
    const dir = { x: dirX / len, y: dirY / len };
    const side = { x: -dir.y, y: dir.x };
    const gait = Math.sin(metersAlong() * 2.4);
    const bob = Math.abs(gait) * 0.35;

    ctx.save();
    ctx.translate(sx, sy);
    ctx.scale(scale, scale);

    ctx.fillStyle = "rgba(20, 24, 18, 0.28)";
    ctx.beginPath();
    ctx.ellipse(-dir.x * 3.2, -dir.y * 3.2 + 1.6, 15, 4.8, Math.atan2(dir.y, dir.x), 0, Math.PI * 2);
    ctx.fill();

    const wagon = { x: -dir.x * 6.8, y: -dir.y * 6.8 };
    drawIsoBox(wagon.x, wagon.y - 0.7, dir, side, 12.4, 5.4, 1.1, "#3a2a1c");
    drawIsoBox(wagon.x, wagon.y - 1.7, dir, side, 11.6, 5.2, 4.6, "#4a3424");
    drawIsoBox(wagon.x, wagon.y - 5.6, dir, side, 11.8, 5.4, 1.5, "#d8c7a0");
    [-3.4, -1.1, 1.2, 3.5].forEach(function (along) {
      drawIsoBox(
        wagon.x + dir.x * along + side.x * 2.45,
        wagon.y + dir.y * along + side.y * 2.45 - 4.55,
        dir,
        side,
        1.35,
        0.35,
        1.7,
        "#efe6d0"
      );
    });
    drawIsoBox(wagon.x, wagon.y - 7.2, dir, side, 12.6, 5.8, 0.7, "#cfc3a8");
    drawIsoBox(
      wagon.x + dir.x * 6.3,
      wagon.y + dir.y * 6.3 - 1.5,
      dir,
      side,
      2.2,
      4.6,
      3.4,
      "#5a4030"
    );

    ctx.fillStyle = "#1c1610";
    [-3.6, 3.4].forEach(function (along) {
      [-2.15, 2.15].forEach(function (across) {
        ctx.beginPath();
        ctx.ellipse(
          wagon.x + dir.x * along + side.x * across,
          wagon.y + dir.y * along + side.y * across + 0.55,
          1.2,
          0.72,
          Math.atan2(dir.y, dir.x),
          0,
          Math.PI * 2
        );
        ctx.fill();
      });
    });

    drawIsoBox(
      wagon.x + dir.x * 5.6 + side.x * 2.5,
      wagon.y + dir.y * 5.6 + side.y * 2.5 - 4.8,
      dir,
      side,
      0.7,
      0.45,
      0.9,
      "#e8c45a"
    );
    drawIsoBox(
      wagon.x - dir.x * 5.5 + side.x * 2.5,
      wagon.y - dir.y * 5.5 + side.y * 2.5 - 4.8,
      dir,
      side,
      0.7,
      0.45,
      0.9,
      "#e8c45a"
    );

    const driver = {
      x: wagon.x + dir.x * 6.5,
      y: wagon.y + dir.y * 6.5 - 4.6,
    };
    drawIsoBox(driver.x, driver.y, dir, side, 1.1, 0.9, 2.3, "#2c3340");
    drawIsoBox(driver.x, driver.y - 2.3, dir, side, 0.85, 0.75, 0.8, "#d2b08a");

    ctx.strokeStyle = "#5a4634";
    ctx.lineWidth = 0.65;
    ctx.beginPath();
    ctx.moveTo(wagon.x + dir.x * 7.2, wagon.y + dir.y * 7.2 - 2.2);
    ctx.lineTo(dir.x * 4.2, dir.y * 4.2 - 3.4);
    ctx.stroke();

    const horse = { x: dir.x * 9.0, y: dir.y * 9.0 };
    ctx.fillStyle = "#2a1c12";
    [
      [-2.1, -0.95, gait],
      [-2.1, 0.95, -gait],
      [1.7, -0.95, -gait],
      [1.7, 0.95, gait],
    ].forEach(function (leg) {
      ctx.fillRect(
        horse.x + dir.x * leg[0] + side.x * leg[1] - 0.38,
        horse.y + dir.y * leg[0] + side.y * leg[1] - 1.7 + leg[2] * 0.55,
        0.76,
        2.7
      );
    });
    drawIsoBox(horse.x, horse.y - 2.7 - bob, dir, side, 6.6, 2.6, 3.1, "#6a4328");
    drawIsoBox(
      horse.x + dir.x * 3.6,
      horse.y + dir.y * 3.6 - 4.6 - bob,
      dir,
      side,
      2.3,
      1.6,
      2.1,
      "#7a4e2e"
    );
    drawIsoBox(
      horse.x + dir.x * 4.7,
      horse.y + dir.y * 4.7 - 5.3 - bob,
      dir,
      side,
      1.3,
      1.1,
      1.2,
      "#5c3a22"
    );
    drawIsoBox(
      horse.x - dir.x * 3.4,
      horse.y - dir.y * 3.4 - 3.5 - bob,
      dir,
      side,
      1.5,
      0.8,
      1.5,
      "#3a2416"
    );

    ctx.restore();
  }

  function draw() {
    if (!ctx || !canvas) return;
    ctx.clearRect(0, 0, canvas.clientWidth, canvas.clientHeight);
    if (!enabled || !visible || !route || !viewer.world.getItemCount()) return;

    const pose = pointAt(dist);
    const screen = imageToScreen(pose.x, pose.y);
    if (!screen) return;
    const ahead = imageToScreen(pose.x + pose.dx, pose.y + pose.dy);
    const dirX = ahead ? ahead.x - screen.x : pose.dx;
    const dirY = ahead ? ahead.y - screen.y : pose.dy;
    drawSprite(screen.x, screen.y, dirX, dirY, 2.05);
  }

  function nearStop() {
    if (!route || !route.stop) return false;
    const pose = pointAt(dist);
    return Math.hypot(pose.x - route.stop[0], pose.y - route.stop[1]) < 18;
  }

  function tick(ts) {
    raf = requestAnimationFrame(tick);
    if (!lastTs) lastTs = ts;
    const dt = Math.min(0.05, (ts - lastTs) / 1000);
    lastTs = ts;

    if (enabled && visible && route && total > 0) {
      if (pauseLeft > 0) {
        pauseLeft -= dt;
      } else {
        const speed = total / (route.loop_seconds || 1718);
        dist = (dist + speed * dt) % total;
        if (!pausedThisLap && nearStop()) {
          pauseLeft = route.pause_seconds || 4;
          pausedThisLap = true;
        }
        if (pausedThisLap && !nearStop() && dist < total * 0.15) {
          pausedThisLap = false;
        }
      }
    }
    draw();
  }

  async function load() {
    const res = await fetch(PATH_URL);
    if (!res.ok) throw new Error("horse_tram_iso.json missing");
    route = await res.json();
    buildLengths(route.path);
  }

  function startLoop() {
    if (raf) return;
    lastTs = 0;
    raf = requestAnimationFrame(tick);
  }

  global.HorseTram = {
    async init(osdViewer, canvasEl) {
      viewer = osdViewer;
      canvas = canvasEl;
      ctx = canvas.getContext("2d");
      resize();
      window.addEventListener("resize", function () {
        resize();
        draw();
      });
      viewer.addHandler("viewport-change", draw);
      try {
        await load();
      } catch (err) {
        console.warn(err);
      }
      startLoop();
    },
    setEnabled(on) {
      enabled = !!on;
      if (!enabled) pauseLeft = 0;
      draw();
    },
    setVisible(on) {
      visible = !!on;
      if (canvas) canvas.style.display = visible ? "block" : "none";
      draw();
    },
    isReady() {
      return !!route;
    },
    redraw() {
      draw();
    },
  };
})(window);
