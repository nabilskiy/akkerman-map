/* Street life: original small people and cars on OSM paths. */
(function (global) {
  const DATA_URL = "output/street_life.json?v=life3";
  const CELL = 480;
  const PEOPLE_COLORS = [
    ["#c45a3a", "#2c3340", "#d2b08a"],
    ["#3d6f9a", "#243040", "#c9a27a"],
    ["#d8c36a", "#3a2e28", "#e0c2a0"],
    ["#4f7a4a", "#2a3038", "#c8a888"],
    ["#8a4d6a", "#2c2830", "#d4b090"],
    ["#d9d2c4", "#3a4048", "#c9a888"],
    ["#c4783a", "#2e3338", "#dbb894"],
    ["#5a6f8a", "#242830", "#d0b090"],
  ];
  const CAR_COLORS = ["#c44a38", "#d8d2c4", "#3a4a5c", "#2f6f9f", "#c4a24a", "#4a6a48", "#8a4038"];

  let viewer = null;
  let canvas = null;
  let ctx = null;
  let data = null;
  let mode = "iso";
  let enabled = true;
  let visible = true;
  let raf = 0;
  let lastTs = 0;
  let roads = [];
  let walks = [];
  let roadIndex = new Map();
  let walkIndex = new Map();
  let agents = [];
  let seed = 17;

  function rand() {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  }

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

  function viewBounds() {
    const item = viewer.world.getItemAt(0);
    if (!item) return null;
    const bounds = viewer.viewport.getBounds(true);
    const tl = item.viewportToImageCoordinates(bounds.x, bounds.y);
    const br = item.viewportToImageCoordinates(bounds.x + bounds.width, bounds.y + bounds.height);
    return {
      minx: Math.min(tl.x, br.x) - 80,
      miny: Math.min(tl.y, br.y) - 80,
      maxx: Math.max(tl.x, br.x) + 80,
      maxy: Math.max(tl.y, br.y) + 80,
    };
  }

  function imageZoom() {
    return viewer.viewport.viewportToImageZoom(viewer.viewport.getZoom());
  }

  function pathPts(path) {
    return mode === "top" ? path.t : path.i;
  }

  function buildPath(raw) {
    const pts = pathPts(raw);
    if (!pts || pts.length < 2) return null;
    const lengths = [0];
    for (let i = 1; i < pts.length; i++) {
      const dx = pts[i][0] - pts[i - 1][0];
      const dy = pts[i][1] - pts[i - 1][1];
      lengths.push(lengths[i - 1] + Math.hypot(dx, dy));
    }
    const pxLen = lengths[lengths.length - 1];
    if (pxLen < 8) return null;
    return {
      pts,
      lengths,
      pxLen,
      meters: raw.m || pxLen,
      kind: raw.k,
      minx: Math.min.apply(null, pts.map(function (p) { return p[0]; })),
      miny: Math.min.apply(null, pts.map(function (p) { return p[1]; })),
      maxx: Math.max.apply(null, pts.map(function (p) { return p[0]; })),
      maxy: Math.max.apply(null, pts.map(function (p) { return p[1]; })),
    };
  }

  function indexPaths(paths) {
    const index = new Map();
    paths.forEach(function (path, id) {
      const x0 = Math.floor(path.minx / CELL);
      const y0 = Math.floor(path.miny / CELL);
      const x1 = Math.floor(path.maxx / CELL);
      const y1 = Math.floor(path.maxy / CELL);
      for (let x = x0; x <= x1; x++) {
        for (let y = y0; y <= y1; y++) {
          const key = x + ":" + y;
          if (!index.has(key)) index.set(key, []);
          index.get(key).push(id);
        }
      }
    });
    return index;
  }

  function rebuildMode() {
    if (!data) return;
    roads = data.roads.map(buildPath).filter(Boolean);
    walks = data.walks.map(buildPath).filter(Boolean);
    roadIndex = indexPaths(roads);
    walkIndex = indexPaths(walks);
    agents = [];
  }

  function nearbyIds(index, bounds) {
    const ids = new Set();
    const x0 = Math.floor(bounds.minx / CELL);
    const y0 = Math.floor(bounds.miny / CELL);
    const x1 = Math.floor(bounds.maxx / CELL);
    const y1 = Math.floor(bounds.maxy / CELL);
    for (let x = x0; x <= x1; x++) {
      for (let y = y0; y <= y1; y++) {
        const bucket = index.get(x + ":" + y);
        if (!bucket) continue;
        bucket.forEach(function (id) {
          ids.add(id);
        });
      }
    }
    return Array.from(ids);
  }

  function pathHits(path, bounds) {
    return !(
      path.maxx < bounds.minx ||
      path.minx > bounds.maxx ||
      path.maxy < bounds.miny ||
      path.miny > bounds.maxy
    );
  }

  function pointOn(path, dist) {
    const d = Math.max(0, Math.min(path.pxLen, dist));
    let i = 1;
    while (i < path.lengths.length && path.lengths[i] < d) i++;
    const i0 = Math.max(0, i - 1);
    const i1 = Math.min(path.pts.length - 1, i);
    const span = path.lengths[i1] - path.lengths[i0] || 1;
    const t = (d - path.lengths[i0]) / span;
    const x = path.pts[i0][0] + (path.pts[i1][0] - path.pts[i0][0]) * t;
    const y = path.pts[i0][1] + (path.pts[i1][1] - path.pts[i0][1]) * t;
    const look = Math.min(path.pxLen, d + 10);
    let j = 1;
    while (j < path.lengths.length && path.lengths[j] < look) j++;
    const j0 = Math.max(0, j - 1);
    const j1 = Math.min(path.pts.length - 1, j);
    const span2 = path.lengths[j1] - path.lengths[j0] || 1;
    const t2 = (look - path.lengths[j0]) / span2;
    const ax = path.pts[j0][0] + (path.pts[j1][0] - path.pts[j0][0]) * t2;
    const ay = path.pts[j0][1] + (path.pts[j1][1] - path.pts[j0][1]) * t2;
    return { x: x, y: y, dx: ax - x, dy: ay - y };
  }

  function carSpeed(kind) {
    if (kind === "primary") return 13.5;
    if (kind === "secondary") return 11.5;
    if (kind === "tertiary") return 10;
    return 7.4;
  }

  function spawn(kind, paths, ids, bounds) {
    if (!ids.length) return null;
    for (let attempt = 0; attempt < 10; attempt++) {
      const path = paths[ids[Math.floor(rand() * ids.length)]];
      if (!path || !pathHits(path, bounds)) continue;
      const dir = rand() < 0.5 ? 1 : -1;
      const dist = rand() * path.pxLen;
      const pose = pointOn(path, dist);
      if (
        pose.x < bounds.minx ||
        pose.x > bounds.maxx ||
        pose.y < bounds.miny ||
        pose.y > bounds.maxy
      ) {
        continue;
      }
      const palette =
        kind === "car"
          ? CAR_COLORS[Math.floor(rand() * CAR_COLORS.length)]
          : PEOPLE_COLORS[Math.floor(rand() * PEOPLE_COLORS.length)];
      return {
        kind: kind,
        path: path,
        dist: dist,
        dir: dir,
        speed: kind === "car" ? carSpeed(path.kind) : 1.25 + rand() * 0.35,
        palette: palette,
        phase: rand() * Math.PI * 2,
        van: kind === "car" && rand() < 0.16,
      };
    }
    return null;
  }

  function targets(zoom) {
    if (zoom < 0.45) return { people: 0, cars: 0 };
    if (zoom < 1.1) return { people: 14, cars: 6 };
    if (zoom < 2.2) return { people: 24, cars: 10 };
    return { people: 34, cars: 14 };
  }

  function recycle(bounds, zoom) {
    const want = targets(zoom);
    const roadIds = nearbyIds(roadIndex, bounds).filter(function (id) {
      return pathHits(roads[id], bounds);
    });
    const walkIds = nearbyIds(walkIndex, bounds).filter(function (id) {
      return pathHits(walks[id], bounds);
    });

    agents = agents.filter(function (agent) {
      const pose = pointOn(agent.path, agent.dist);
      return (
        pose.x >= bounds.minx - 40 &&
        pose.x <= bounds.maxx + 40 &&
        pose.y >= bounds.miny - 40 &&
        pose.y <= bounds.maxy + 40
      );
    });

    let people = agents.filter(function (a) { return a.kind === "person"; }).length;
    let cars = agents.filter(function (a) { return a.kind === "car"; }).length;
    while (people < want.people) {
      const agent = spawn("person", walks, walkIds, bounds);
      if (!agent) break;
      agents.push(agent);
      people++;
    }
    while (cars < want.cars) {
      const agent = spawn("car", roads, roadIds, bounds);
      if (!agent) break;
      agents.push(agent);
      cars++;
    }
    if (people > want.people || cars > want.cars) {
      const keep = [];
      let p = 0;
      let c = 0;
      agents.forEach(function (agent) {
        if (agent.kind === "person") {
          if (p < want.people) {
            keep.push(agent);
            p++;
          }
        } else if (c < want.cars) {
          keep.push(agent);
          c++;
        }
      });
      agents = keep;
    }
  }

  function step(dt, bounds) {
    agents.forEach(function (agent) {
      const pxPerM = agent.path.pxLen / Math.max(1, agent.path.meters);
      agent.dist += agent.dir * agent.speed * pxPerM * dt;
      agent.phase += dt * (agent.kind === "car" ? 8 : 7.2);
      if (agent.dist < 0 || agent.dist > agent.path.pxLen) {
        const ids =
          agent.kind === "car"
            ? nearbyIds(roadIndex, bounds)
            : nearbyIds(walkIndex, bounds);
        const next = spawn(
          agent.kind,
          agent.kind === "car" ? roads : walks,
          ids,
          bounds
        );
        if (next) {
          agent.path = next.path;
          agent.dist = next.dist;
          agent.dir = next.dir;
          agent.speed = next.speed;
          agent.palette = next.palette;
          agent.van = next.van;
        } else {
          agent.dist = Math.max(0, Math.min(agent.path.pxLen, agent.dist));
          agent.dir *= -1;
        }
      }
    });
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
    fillPoly([ground[1], ground[2], top[2], top[1]], shade(color, -18));
    fillPoly([ground[2], ground[3], top[3], top[2]], shade(color, -32));
    fillPoly(top, color);
  }

  function drawPerson(sx, sy, dirX, dirY, agent) {
    const len = Math.hypot(dirX, dirY) || 1;
    const dir = { x: dirX / len, y: dirY / len };
    const side = { x: -dir.y, y: dir.x };
    const gait = Math.sin(agent.phase);
    const shirt = agent.palette[0];
    const pants = agent.palette[1];
    const skin = agent.palette[2];

    ctx.save();
    ctx.translate(sx, sy);
    ctx.scale(1.45, 1.45);
    ctx.fillStyle = "rgba(20, 24, 18, 0.28)";
    ctx.beginPath();
    ctx.ellipse(0, 1.4, 3.4, 1.5, 0, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = pants;
    ctx.fillRect(-1.35, -3.3 + gait * 0.55, 1.05, 3.3);
    ctx.fillRect(0.3, -3.3 - gait * 0.55, 1.05, 3.3);
    ctx.fillStyle = shirt;
    ctx.fillRect(-1.7 + dir.x * 0.2, -6.7, 3.4, 3.5);
    ctx.fillStyle = skin;
    ctx.fillRect(-1.95, -5.6 + gait * 0.35, 0.7, 1.8);
    ctx.fillRect(1.25, -5.6 - gait * 0.35, 0.7, 1.8);
    ctx.beginPath();
    ctx.arc(dir.x * 0.15, -8.15, 1.35, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  function drawCar(sx, sy, dirX, dirY, agent) {
    const len = Math.hypot(dirX, dirY) || 1;
    const dir = { x: dirX / len, y: dirY / len };
    const side = { x: -dir.y, y: dir.x };
    const color = agent.palette;
    const length = agent.van ? 13.5 : 11.2;
    const width = agent.van ? 5.4 : 4.8;
    const bodyH = agent.van ? 3.4 : 2.3;

    ctx.save();
    ctx.translate(sx, sy);
    ctx.scale(1.35, 1.35);
    ctx.fillStyle = "rgba(20, 24, 18, 0.3)";
    ctx.beginPath();
    ctx.ellipse(0, 1.6, length * 0.48, 2.1, Math.atan2(dir.y, dir.x), 0, Math.PI * 2);
    ctx.fill();

    drawIsoBox(0, -0.4, dir, side, length, width, bodyH, color);
    if (!agent.van) {
      drawIsoBox(-dir.x * 0.4, -dir.y * 0.4 - bodyH, dir, side, 5.4, 4.2, 1.7, shade(color, 18));
    } else {
      drawIsoBox(-dir.x * 1.6, -dir.y * 1.6 - bodyH, dir, side, 7.2, 4.6, 2.1, shade(color, 12));
    }
    ctx.fillStyle = "#1c1610";
    [-length * 0.28, length * 0.28].forEach(function (along) {
      [-width * 0.42, width * 0.42].forEach(function (across) {
        ctx.beginPath();
        ctx.ellipse(
          dir.x * along + side.x * across,
          dir.y * along + side.y * across + 0.5,
          1.05,
          0.62,
          Math.atan2(dir.y, dir.x),
          0,
          Math.PI * 2
        );
        ctx.fill();
      });
    });
    ctx.fillStyle = "#d9e4ea";
    ctx.fillRect(dir.x * (length * 0.42) - 0.7, dir.y * (length * 0.42) - bodyH - 0.2, 1.4, 0.8);
    ctx.restore();
  }

  function draw() {
    if (!ctx || !canvas) return;
    ctx.clearRect(0, 0, canvas.clientWidth, canvas.clientHeight);
    if (!enabled || !visible || !data || !viewer.world.getItemCount()) return;

    const drawn = [];
    agents.forEach(function (agent) {
      const pose = pointOn(agent.path, agent.dist);
      const screen = imageToScreen(pose.x, pose.y);
      if (!screen) return;
      if (
        screen.x < -20 ||
        screen.y < -20 ||
        screen.x > canvas.clientWidth + 20 ||
        screen.y > canvas.clientHeight + 20
      ) {
        return;
      }
      const aheadPose = pointOn(
        agent.path,
        agent.dist + agent.dir * 12
      );
      const ahead = imageToScreen(aheadPose.x, aheadPose.y);
      let dx = agent.dir * pose.dx;
      let dy = agent.dir * pose.dy;
      if (ahead) {
        dx = ahead.x - screen.x;
        dy = ahead.y - screen.y;
      }
      drawn.push({ agent: agent, screen: screen, dx: dx, dy: dy });
    });
    drawn.sort(function (a, b) {
      return a.screen.y - b.screen.y;
    });
    drawn.forEach(function (item) {
      if (item.agent.kind === "car") {
        drawCar(item.screen.x, item.screen.y, item.dx, item.dy, item.agent);
      } else {
        drawPerson(item.screen.x, item.screen.y, item.dx, item.dy, item.agent);
      }
    });
  }

  function tick(ts) {
    raf = requestAnimationFrame(tick);
    if (!lastTs) lastTs = ts;
    const dt = Math.min(0.05, (ts - lastTs) / 1000);
    lastTs = ts;
    if (!enabled || !visible || !data || !viewer || !viewer.world.getItemCount()) {
      draw();
      return;
    }
    const bounds = viewBounds();
    if (!bounds) return;
    recycle(bounds, imageZoom());
    step(dt, bounds);
    draw();
  }

  async function load() {
    const res = await fetch(DATA_URL);
    if (!res.ok) throw new Error("street_life.json missing");
    data = await res.json();
    rebuildMode();
  }

  function startLoop() {
    if (raf) return;
    lastTs = 0;
    raf = requestAnimationFrame(tick);
  }

  global.StreetLife = {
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
        agents = [];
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
      if (!enabled) agents = [];
      draw();
    },
    setVisible(on) {
      visible = !!on;
      if (canvas) canvas.style.display = visible ? "block" : "none";
      draw();
    },
    isReady() {
      return !!data;
    },
    redraw() {
      draw();
    },
  };
})(window);
