/* Liman boats and fish, Parkova motocross, stadium match. */
(function (global) {
  const DATA_URL = "output/scene_life.json?v=scene1";

  let viewer = null;
  let canvas = null;
  let ctx = null;
  let data = null;
  let mode = "iso";
  let enabled = true;
  let visible = true;
  let raf = 0;
  let lastTs = 0;
  let t = 0;
  let boats = [];
  let fish = [];
  let raketa = null;
  let races = [];
  let pitch = null;

  function resize() {
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    canvas.width = Math.max(1, Math.round(w * dpr));
    canvas.height = Math.max(1, Math.round(h * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function imageToScreen(px, py) {
    const item = viewer.world.getItemAt(0);
    if (!item) return null;
    const vp = item.imageToViewportCoordinates(px, py);
    return viewer.viewport.viewportToViewerElementCoordinates(vp);
  }

  function imageZoom() {
    return viewer.viewport.viewportToImageZoom(viewer.viewport.getZoom());
  }

  function ptsOf(item) {
    if (!item) return null;
    return mode === "top" ? item.t : item.i;
  }

  function buildPath(raw) {
    const pts = ptsOf(raw);
    if (!pts || pts.length < 2) return null;
    const lengths = [0];
    for (let i = 1; i < pts.length; i++) {
      lengths.push(lengths[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    }
    const pxLen = lengths[lengths.length - 1];
    if (pxLen < 8) return null;
    return { pts: pts, lengths: lengths, pxLen: pxLen, meters: raw.m || pxLen };
  }

  function pointOn(path, dist) {
    const d = ((dist % path.pxLen) + path.pxLen) % path.pxLen;
    let i = 1;
    while (i < path.lengths.length && path.lengths[i] < d) i++;
    const i0 = Math.max(0, i - 1);
    const i1 = Math.min(path.pts.length - 1, i);
    const span = path.lengths[i1] - path.lengths[i0] || 1;
    const u = (d - path.lengths[i0]) / span;
    const x = path.pts[i0][0] + (path.pts[i1][0] - path.pts[i0][0]) * u;
    const y = path.pts[i0][1] + (path.pts[i1][1] - path.pts[i0][1]) * u;
    const look = (d + 10) % path.pxLen;
    let j = 1;
    while (j < path.lengths.length && path.lengths[j] < look) j++;
    const j0 = Math.max(0, j - 1);
    const j1 = Math.min(path.pts.length - 1, j);
    const span2 = path.lengths[j1] - path.lengths[j0] || 1;
    const u2 = (look - path.lengths[j0]) / span2;
    return {
      x: x,
      y: y,
      dx: path.pts[j0][0] + (path.pts[j1][0] - path.pts[j0][0]) * u2 - x,
      dy: path.pts[j0][1] + (path.pts[j1][1] - path.pts[j0][1]) * u2 - y,
    };
  }

  function rebuildMode() {
    if (!data) return;
    boats = (data.boats || []).map(function (boat, i) {
      const p = ptsOf(boat);
      return p ? { x: p[0], y: p[1], color: boat.c, phase: i * 1.3 } : null;
    }).filter(Boolean);
    fish = (data.fish || []).map(function (item, i) {
      const p = ptsOf(item);
      return p ? { x: p[0], y: p[1], phase: i * 0.7 } : null;
    }).filter(Boolean);
    raketa = data.raketa ? buildPath(data.raketa) : null;
    races = (data.races || []).map(buildPath).filter(Boolean);
    const corners = data.pitch ? ptsOf(data.pitch) : null;
    pitch = corners && corners.length === 4 ? corners : null;
  }

  function shade(hex, amount) {
    const n = parseInt(hex.slice(1), 16);
    const rgb = [n >> 16, (n >> 8) & 255, n & 255].map(function (c) {
      return Math.max(0, Math.min(255, Math.round(c + amount)));
    });
    return "rgb(" + rgb.join(",") + ")";
  }

  function drawBoat(sx, sy, color, bob) {
    ctx.save();
    ctx.translate(sx, sy + bob);
    ctx.scale(1.85, 1.85);
    ctx.fillStyle = "rgba(20, 30, 40, 0.22)";
    ctx.beginPath();
    ctx.ellipse(0, 2.2, 7.2, 2.2, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.ellipse(0, 0, 7.4, 3.1, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = shade(color, 28);
    ctx.beginPath();
    ctx.ellipse(0, -0.6, 5.2, 1.8, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#d2b08a";
    ctx.beginPath();
    ctx.arc(-1.6, -2.4, 1.15, 0, Math.PI * 2);
    ctx.arc(1.8, -2.2, 1.15, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  function drawRaketa(sx, sy, dx, dy) {
    const len = Math.hypot(dx, dy) || 1;
    const ang = Math.atan2(dy, dx);
    ctx.save();
    ctx.translate(sx, sy);
    ctx.rotate(ang);
    ctx.scale(1.7, 1.7);
    ctx.fillStyle = "rgba(20, 30, 40, 0.25)";
    ctx.beginPath();
    ctx.ellipse(0, 3.2, 16, 3.2, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#e8eef2";
    ctx.beginPath();
    ctx.moveTo(16, 0);
    ctx.lineTo(10, -3.4);
    ctx.lineTo(-14, -3.2);
    ctx.lineTo(-16, 0);
    ctx.lineTo(-14, 3.2);
    ctx.lineTo(10, 3.4);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = "#2f6f9f";
    ctx.fillRect(-10, -1.1, 18, 2.2);
    ctx.fillStyle = "#d8e6f0";
    ctx.fillRect(-4, -4.4, 8, 2.2);
    ctx.fillStyle = "#c9d4dc";
    ctx.fillRect(-8, 3.4, 10, 1.3);
    ctx.fillRect(-8, -4.7, 10, 1.3);
    ctx.restore();
  }

  function drawFish(sx, sy, phase) {
    const jump = Math.max(0, Math.sin(phase));
    ctx.save();
    ctx.translate(sx, sy - jump * 9);
    ctx.scale(1.7, 1.7);
    ctx.fillStyle = jump > 0.55 ? "rgba(220, 230, 236, 0.95)" : "rgba(186, 210, 220, 0.88)";
    ctx.beginPath();
    ctx.ellipse(0, 0, 3.4, 1.3, -0.3, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(-3.2, 0);
    ctx.lineTo(-5.2, -1.5);
    ctx.lineTo(-5.2, 1.5);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  function drawBike(sx, sy, dx, dy, hop) {
    const ang = Math.atan2(dy, dx);
    ctx.save();
    ctx.translate(sx, sy - hop);
    ctx.rotate(ang);
    ctx.scale(1.7, 1.7);
    ctx.fillStyle = "rgba(20, 18, 14, 0.28)";
    ctx.beginPath();
    ctx.ellipse(0, 2.4, 5.2, 1.6, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#2a2a2a";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.arc(-3.1, 1.1, 1.7, 0, Math.PI * 2);
    ctx.arc(3.2, 1.1, 1.7, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = "#c45a3a";
    ctx.fillRect(-2.4, -1.4, 5.2, 1.8);
    ctx.fillStyle = "#d2b08a";
    ctx.beginPath();
    ctx.arc(0.4, -3.1, 1.2, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#3d6f9a";
    ctx.fillRect(-1.1, -2.6, 2.4, 1.6);
    ctx.restore();
  }

  function lerp(a, b, u) {
    return a + (b - a) * u;
  }

  function pitchPoint(u, v) {
    const a = pitch[0];
    const b = pitch[1];
    const c = pitch[2];
    const d = pitch[3];
    const x = lerp(lerp(a[0], b[0], u), lerp(d[0], c[0], u), v);
    const y = lerp(lerp(a[1], b[1], u), lerp(d[1], c[1], u), v);
    return { x: x, y: y };
  }

  function drawPlayer(sx, sy, shirt, phase) {
    const gait = Math.sin(phase);
    ctx.save();
    ctx.translate(sx, sy);
    ctx.scale(1.55, 1.55);
    ctx.fillStyle = "rgba(20, 24, 18, 0.28)";
    ctx.beginPath();
    ctx.ellipse(0, 1.3, 3.1, 1.3, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#2c3340";
    ctx.fillRect(-1.25, -3.1 + gait * 0.4, 1.0, 3.1);
    ctx.fillRect(0.25, -3.1 - gait * 0.4, 1.0, 3.1);
    ctx.fillStyle = shirt;
    ctx.fillRect(-1.6, -6.4, 3.2, 3.3);
    ctx.fillStyle = "#d2b08a";
    ctx.beginPath();
    ctx.arc(0, -7.8, 1.25, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  function drawMatch() {
    if (!pitch) return;
    const red = [
      [0.12, 0.50],
      [0.28, 0.22],
      [0.30, 0.40],
      [0.28, 0.62],
      [0.30, 0.80],
      [0.42, 0.30],
      [0.44, 0.50],
      [0.42, 0.70],
      [0.56, 0.28],
      [0.58, 0.50],
      [0.56, 0.72],
    ];
    const blue = [
      [0.88, 0.50],
      [0.72, 0.22],
      [0.70, 0.40],
      [0.72, 0.62],
      [0.70, 0.80],
      [0.58, 0.30],
      [0.56, 0.50],
      [0.58, 0.70],
      [0.44, 0.28],
      [0.42, 0.50],
      [0.44, 0.72],
    ];
    const ballU = 0.50 + Math.sin(t * 0.7) * 0.16;
    const ballV = 0.50 + Math.cos(t * 0.9) * 0.18;
    const drawn = [];
    red.forEach(function (spot, i) {
      const u = spot[0] + Math.sin(t * 1.1 + i) * 0.025;
      const v = spot[1] + Math.cos(t * 1.3 + i * 0.7) * 0.03;
      const p = pitchPoint(u, v);
      drawn.push({ p: p, shirt: "#c4332e", phase: t * 7 + i });
    });
    blue.forEach(function (spot, i) {
      const u = spot[0] + Math.sin(t * 1.05 + i + 2) * 0.025;
      const v = spot[1] + Math.cos(t * 1.25 + i * 0.6) * 0.03;
      const p = pitchPoint(u, v);
      drawn.push({ p: p, shirt: "#2f6fbf", phase: t * 7 + i + 3 });
    });
    drawn.sort(function (a, b) {
      return a.p.y - b.p.y;
    });
    drawn.forEach(function (item) {
      const screen = imageToScreen(item.p.x, item.p.y);
      if (!screen) return;
      drawPlayer(screen.x, screen.y, item.shirt, item.phase);
    });
    const ball = pitchPoint(ballU, ballV);
    const bs = imageToScreen(ball.x, ball.y);
    if (bs) {
      ctx.fillStyle = "#f2efe6";
      ctx.beginPath();
      ctx.arc(bs.x, bs.y - 2.2, 2.1, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#2a2a2a";
      ctx.lineWidth = 0.7;
      ctx.stroke();
    }
  }

  function draw() {
    if (!ctx || !canvas) return;
    ctx.clearRect(0, 0, canvas.clientWidth, canvas.clientHeight);
    if (!enabled || !visible || !data || !viewer || !viewer.world.getItemCount()) return;
    const zoom = imageZoom();
    if (zoom < 0.16) return;

    boats.forEach(function (boat) {
      const x = boat.x + Math.sin(t * 0.35 + boat.phase) * 18;
      const y = boat.y + Math.cos(t * 0.28 + boat.phase) * 12;
      const screen = imageToScreen(x, y);
      if (!screen) return;
      drawBoat(screen.x, screen.y, boat.color, Math.sin(t * 2.1 + boat.phase) * 1.1);
    });

    fish.forEach(function (item) {
      const x = item.x + Math.sin(t * 0.8 + item.phase) * 10;
      const y = item.y + Math.cos(t * 0.7 + item.phase) * 7;
      const screen = imageToScreen(x, y);
      if (!screen) return;
      drawFish(screen.x, screen.y, t * 2.4 + item.phase);
    });

    if (raketa) {
      const pose = pointOn(raketa, t * 28);
      const screen = imageToScreen(pose.x, pose.y);
      const ahead = imageToScreen(pose.x + pose.dx, pose.y + pose.dy);
      if (screen && ahead) drawRaketa(screen.x, screen.y, ahead.x - screen.x, ahead.y - screen.y);
    }

    races.forEach(function (path, idx) {
      for (let n = 0; n < 2; n++) {
        const pose = pointOn(path, t * (42 + idx * 4) + n * path.pxLen * 0.45);
        const screen = imageToScreen(pose.x, pose.y);
        const ahead = imageToScreen(pose.x + pose.dx, pose.y + pose.dy);
        if (!screen || !ahead) continue;
        const hop = Math.max(0, Math.sin(t * 6 + n + idx)) * 3.2;
        drawBike(screen.x, screen.y, ahead.x - screen.x, ahead.y - screen.y, hop);
      }
    });

    if (zoom >= 0.22) drawMatch();
  }

  function tick(ts) {
    raf = requestAnimationFrame(tick);
    if (!lastTs) lastTs = ts;
    const dt = Math.min(0.05, (ts - lastTs) / 1000);
    lastTs = ts;
    if (enabled && visible) t += dt;
    draw();
  }

  async function load() {
    const res = await fetch(DATA_URL);
    if (!res.ok) throw new Error("scene_life.json missing");
    data = await res.json();
    rebuildMode();
  }

  function startLoop() {
    if (raf) return;
    lastTs = 0;
    raf = requestAnimationFrame(tick);
  }

  global.SceneLife = {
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
      viewer.addHandler("open", function () {
        draw();
      });
      try {
        await load();
      } catch (err) {
        console.warn(err);
      }
      startLoop();
    },
    setMode(next) {
      mode = next === "top" ? "top" : "iso";
      rebuildMode();
    },
    setEnabled(on) {
      enabled = !!on;
      draw();
    },
    setVisible(on) {
      visible = !!on;
      if (canvas) canvas.style.display = visible ? "block" : "none";
      draw();
    },
  };
})(window);
