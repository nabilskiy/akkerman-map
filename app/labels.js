/* Map labels for streets and significant places. */
(function (global) {
  const DATA_URLS = {
    modern: "output/labels.json?v=ottoman15",
    ottoman: "output/labels-ottoman.json?v=kauffer4",
  };
  const PLACE_STYLE = {
    fortress: { fill: "#f3e2b0", size: 15, weight: "700" },
    water: { fill: "#d7ecf8", size: 14, weight: "600" },
    station: { fill: "#f0e2c4", size: 13, weight: "600" },
    market: { fill: "#f0e2c4", size: 13, weight: "600" },
    stadium: { fill: "#f0e2c4", size: 13, weight: "600" },
    park: { fill: "#dce8c8", size: 12, weight: "600" },
    school: { fill: "#d5e6f4", size: 12, weight: "600" },
    church: { fill: "#f0e6d2", size: 12, weight: "600" },
    mosque: { fill: "#f0e6d2", size: 12, weight: "600" },
    hammam: { fill: "#f0e2c4", size: 12, weight: "600" },
    civic: { fill: "#f0e2c4", size: 12, weight: "600" },
    pier: { fill: "#d7ecf8", size: 12, weight: "600" },
    ruin: { fill: "#d8d4c8", size: 12, weight: "600" },
    mahalle: { fill: "#e8dcc4", size: 12, weight: "600" },
    cemetery: { fill: "#d8d4c8", size: 12, weight: "600" },
    tyra: { fill: "#f0e2c4", size: 13, weight: "600" },
    tower: { fill: "#ead9b4", size: 11, weight: "600" },
  };

  let viewer = null;
  let canvas = null;
  let ctx = null;
  let data = null;
  let mode = "iso";
  let epoch = "modern";
  let enabled = true;
  let visible = true;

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

  function placeVisible(place, zoom) {
    if (place.p <= 0) return true;
    if (place.p === 1) return zoom >= 0.22;
    if (place.p === 2) return zoom >= 0.38;
    if (place.p === 3) return zoom >= 0.72;
    return zoom >= 1.05;
  }

  function streetVisible(street, zoom) {
    if (street.p <= 2) return zoom >= 0.28;
    if (street.p === 3) return zoom >= 0.48;
    return zoom >= 0.78;
  }

  function boxesOverlap(a, b) {
    return !(a.x + a.w < b.x || b.x + b.w < a.x || a.y + a.h < b.y || b.y + b.h < a.y);
  }

  function drawLabel(text, x, y, angle, style) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate((angle * Math.PI) / 180);
    ctx.font = style.weight + " " + style.size + "px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";
    ctx.miterLimit = 2;
    ctx.lineWidth = 3.4;
    ctx.strokeStyle = "rgba(15, 22, 30, 0.78)";
    ctx.strokeText(text, 0, 0);
    ctx.fillStyle = style.fill;
    ctx.fillText(text, 0, 0);
    const width = ctx.measureText(text).width;
    ctx.restore();
    const rad = (angle * Math.PI) / 180;
    const hw = Math.abs(Math.cos(rad)) * width * 0.5 + Math.abs(Math.sin(rad)) * style.size * 0.55;
    const hh = Math.abs(Math.sin(rad)) * width * 0.5 + Math.abs(Math.cos(rad)) * style.size * 0.55;
    return { x: x - hw - 3, y: y - hh - 2, w: hw * 2 + 6, h: hh * 2 + 4 };
  }

  function draw() {
    if (!ctx || !canvas) return;
    ctx.clearRect(0, 0, canvas.clientWidth, canvas.clientHeight);
    if (!enabled || !visible || !data || !viewer.world.getItemCount()) return;

    const zoom = imageZoom();
    const placed = [];
    const key = mode === "top" ? "t" : "i";
    const angleKey = mode === "top" ? "ta" : "ia";

    const places = data.places
      .filter(function (place) {
        return placeVisible(place, zoom);
      })
      .sort(function (a, b) {
        return a.p - b.p;
      });

    places.forEach(function (place) {
      const pt = place[key];
      const screen = imageToScreen(pt[0], pt[1]);
      if (!screen) return;
      if (
        screen.x < -40 ||
        screen.y < -20 ||
        screen.x > canvas.clientWidth + 40 ||
        screen.y > canvas.clientHeight + 20
      ) {
        return;
      }
      const style = PLACE_STYLE[place.k] || { fill: "#f2ead8", size: 12, weight: "600" };
      const box = {
        x: screen.x,
        y: screen.y - (place.k === "tower" ? 16 : 18),
      };
      ctx.font = style.weight + " " + style.size + "px system-ui, sans-serif";
      const width = ctx.measureText(place.n).width;
      const trial = {
        x: box.x - width * 0.5 - 3,
        y: box.y - style.size * 0.55 - 2,
        w: width + 6,
        h: style.size + 4,
      };
      if (placed.some(function (other) { return boxesOverlap(trial, other); })) return;
      placed.push(drawLabel(place.n, box.x, box.y, 0, style));
    });

    data.streets.forEach(function (street) {
      if (!streetVisible(street, zoom)) return;
      const pt = street[key];
      const screen = imageToScreen(pt[0], pt[1]);
      if (!screen) return;
      if (
        screen.x < -60 ||
        screen.y < -20 ||
        screen.x > canvas.clientWidth + 60 ||
        screen.y > canvas.clientHeight + 20
      ) {
        return;
      }
      const style = {
        fill: street.p <= 2 ? "#f4efe4" : "#e4dccb",
        size: street.p <= 2 ? 12 : 11,
        weight: "600",
      };
      ctx.font = style.weight + " " + style.size + "px system-ui, sans-serif";
      const width = ctx.measureText(street.n).width;
      const angle = street[angleKey] || 0;
      const rad = (angle * Math.PI) / 180;
      const hw = Math.abs(Math.cos(rad)) * width * 0.5 + 4;
      const hh = Math.abs(Math.sin(rad)) * width * 0.5 + style.size * 0.6;
      const trial = { x: screen.x - hw, y: screen.y - hh, w: hw * 2, h: hh * 2 };
      if (placed.some(function (other) { return boxesOverlap(trial, other); })) return;
      placed.push(drawLabel(street.n, screen.x, screen.y, angle, style));
    });
  }

  async function load() {
    const res = await fetch(DATA_URLS[epoch] || DATA_URLS.modern);
    if (!res.ok) throw new Error("labels missing");
    data = await res.json();
    draw();
  }

  global.MapLabels = {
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
      viewer.addHandler("open", draw);
      viewer.addHandler("animation-finish", draw);
      try {
        await load();
      } catch (err) {
        console.warn(err);
      }
    },
    setMode(next) {
      mode = next === "top" ? "top" : "iso";
      draw();
    },
    setEpoch(next) {
      const wanted = next === "ottoman" ? "ottoman" : "modern";
      if (wanted === epoch && data) {
        draw();
        return;
      }
      epoch = wanted;
      load().catch(function (err) {
        console.warn(err);
      });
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
    isReady() {
      return !!data;
    },
    redraw() {
      draw();
    },
    hitPlace(screenX, screenY) {
      if (!data || !viewer || epoch !== "modern" || !viewer.world.getItemCount()) return null;
      const key = mode === "top" ? "t" : "i";
      let best = null;
      let bestDist = 42;
      data.places.forEach(function (place) {
        const pt = place[key];
        if (!pt) return;
        const screen = imageToScreen(pt[0], pt[1]);
        if (!screen) return;
        const labelY = screen.y - (place.k === "tower" ? 16 : 18);
        const dist = Math.min(
          Math.hypot(screen.x - screenX, screen.y - screenY),
          Math.hypot(screen.x - screenX, labelY - screenY)
        );
        if (dist < bestDist) {
          bestDist = dist;
          best = place;
        }
      });
      return best;
    },
  };
})(window);
