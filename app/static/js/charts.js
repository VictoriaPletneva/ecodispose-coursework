/* Лёгкие графики на canvas без внешних библиотек. */
(function () {
  "use strict";

  const PALETTE = ["#2f7d5e", "#c98a24", "#3d6c88", "#ad443c", "#8b6fa8", "#7c8a63", "#b9714f", "#5d7c86"];

  function css(name, fallback) {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }

  function fit(canvas) {
    const ratio = window.devicePixelRatio || 1;
    const width = canvas.clientWidth || canvas.parentElement.clientWidth || 480;
    const height = parseInt(canvas.getAttribute("height") || "220", 10);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    canvas.style.height = height + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    return { ctx, width, height };
  }

  function parse(canvas, attr, fallback) {
    try { return JSON.parse(canvas.dataset[attr] || ""); } catch (e) { return fallback; }
  }

  function empty(ctx, width, height) {
    ctx.fillStyle = css("--muted", "#68756d");
    ctx.font = "12px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Нет данных", width / 2, height / 2);
  }

  function lineChart(canvas, rows) {
    const { ctx, width, height } = fit(canvas);
    if (!rows || !rows.length) return empty(ctx, width, height);
    const pad = { l: 34, r: 12, t: 14, b: 26 };
    const w = width - pad.l - pad.r;
    const h = height - pad.t - pad.b;
    ctx.clearRect(0, 0, width, height);

    ctx.strokeStyle = css("--line-soft", "#ece7da");
    ctx.fillStyle = css("--muted", "#68756d");
    ctx.font = "10px Inter, sans-serif";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = pad.t + (h * i) / 4;
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(pad.l + w, y); ctx.stroke();
      ctx.textAlign = "right";
      ctx.fillText((1 - i / 4).toFixed(1), pad.l - 7, y + 3);
    }

    const series = [
      { key: "eco", color: css("--green-2", "#2f7d5e"), label: "эко" },
      { key: "tox", color: css("--red", "#ad443c"), label: "токсичность" },
    ];
    const n = rows.length;
    series.forEach((s) => {
      ctx.beginPath();
      ctx.strokeStyle = s.color;
      ctx.lineWidth = 2;
      ctx.lineJoin = "round";
      rows.forEach((row, i) => {
        const x = pad.l + (n === 1 ? w / 2 : (w * i) / (n - 1));
        const y = pad.t + h * (1 - Math.max(0, Math.min(1, Number(row[s.key]) || 0)));
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.fillStyle = s.color;
      rows.forEach((row, i) => {
        if (n > 16 && i % 2) return;
        const x = pad.l + (n === 1 ? w / 2 : (w * i) / (n - 1));
        const y = pad.t + h * (1 - Math.max(0, Math.min(1, Number(row[s.key]) || 0)));
        ctx.beginPath(); ctx.arc(x, y, 2.3, 0, Math.PI * 2); ctx.fill();
      });
    });

    ctx.textAlign = "left";
    ctx.font = "10px Inter, sans-serif";
    const labelEvery = Math.max(1, Math.ceil(n / 6));
    rows.forEach((row, i) => {
      if (i % labelEvery && i !== n - 1) return;
      const x = pad.l + (n === 1 ? w / 2 : (w * i) / (n - 1));
      ctx.fillStyle = css("--muted", "#68756d");
      ctx.textAlign = "center";
      ctx.fillText(String(row.t || "").slice(5), x, height - 8);
    });

    let lx = pad.l;
    series.forEach((s) => {
      ctx.fillStyle = s.color;
      ctx.fillRect(lx, 2, 10, 3);
      ctx.fillStyle = css("--muted", "#68756d");
      ctx.textAlign = "left";
      ctx.fillText(s.label, lx + 14, 7);
      lx += ctx.measureText(s.label).width + 34;
    });
  }

  function donut(canvas, data) {
    const { ctx, width, height } = fit(canvas);
    const entries = Object.entries(data || {}).filter(([, v]) => Number(v) > 0);
    if (!entries.length) return empty(ctx, width, height);
    const total = entries.reduce((s, [, v]) => s + Number(v), 0);
    const cx = width * 0.32;
    const cy = height / 2;
    const radius = Math.min(height * 0.38, width * 0.28);
    let angle = -Math.PI / 2;
    entries.forEach(([, v], i) => {
      const slice = (Number(v) / total) * Math.PI * 2;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, radius, angle, angle + slice);
      ctx.closePath();
      ctx.fillStyle = PALETTE[i % PALETTE.length];
      ctx.fill();
      angle += slice;
    });
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.58, 0, Math.PI * 2);
    ctx.fillStyle = css("--surface", "#fffdf7");
    ctx.fill();
    ctx.fillStyle = css("--ink", "#17241f");
    ctx.font = "600 17px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(String(total), cx, cy + 2);
    ctx.fillStyle = css("--muted", "#68756d");
    ctx.font = "9px Inter, sans-serif";
    ctx.fillText("единиц", cx, cy + 15);

    const lx = width * 0.62;
    let ly = Math.max(12, cy - entries.length * 10 + 4);
    entries.forEach(([name, v], i) => {
      ctx.fillStyle = PALETTE[i % PALETTE.length];
      ctx.fillRect(lx, ly - 7, 8, 8);
      ctx.fillStyle = css("--ink", "#17241f");
      ctx.font = "10px Inter, sans-serif";
      ctx.textAlign = "left";
      const text = name.length > 16 ? name.slice(0, 15) + "…" : name;
      ctx.fillText(text + " · " + v, lx + 12, ly);
      ly += 19;
    });
  }

  function bars(canvas, data) {
    const { ctx, width, height } = fit(canvas);
    const entries = Object.entries(data || {}).filter(([, v]) => Number(v) > 0);
    if (!entries.length) return empty(ctx, width, height);
    const max = Math.max(...entries.map(([, v]) => Number(v)));
    const labelWidth = Math.min(104, width * 0.34);
    const top = 10;
    const rowH = Math.min(26, (height - top * 2) / entries.length);
    const w = width - labelWidth - 34;
    entries.forEach(([name, v], i) => {
      const y = top + i * rowH;
      ctx.fillStyle = css("--ink", "#17241f");
      ctx.font = "10px Inter, sans-serif";
      ctx.textAlign = "left";
      const text = name.length > 15 ? name.slice(0, 14) + "…" : name;
      ctx.fillText(text, 0, y + rowH * 0.62);
      ctx.fillStyle = css("--line-soft", "#ece7da");
      ctx.fillRect(labelWidth, y + rowH * 0.28, w, rowH * 0.42);
      ctx.fillStyle = PALETTE[i % PALETTE.length];
      ctx.fillRect(labelWidth, y + rowH * 0.28, Math.max(3, (Number(v) / max) * w), rowH * 0.42);
      ctx.fillStyle = css("--muted", "#68756d");
      ctx.textAlign = "left";
      ctx.fillText(String(v), labelWidth + Math.max(3, (Number(v) / max) * w) + 6, y + rowH * 0.62);
    });
  }

  function dashboard() {
    const history = document.getElementById("historyChart");
    if (history) lineChart(history, parse(history, "history", []));
    const status = document.getElementById("statusChart");
    if (status) donut(status, parse(status, "status", {}));
    const types = document.getElementById("typeChart");
    if (types) bars(types, parse(types, "types", {}));
  }

  let resizeTimer;
  window.addEventListener("resize", function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      if (document.getElementById("historyChart")) dashboard();
    }, 180);
  });

  window.EcoCharts = { dashboard: dashboard, lineChart: lineChart, donut: donut, bars: bars };
})();
