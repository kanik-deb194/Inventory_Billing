/**
 * reports-charts.js — StockEase charts, no external library (fast to load).
 * Reads data from Django's json_script:  {{ chart_data|json_script:"chart-data" }}
 *
 *   <div data-chart="area" data-chart-source="chart-data">  → sales over time (SVG):
 *        axes, grid lines, smooth line + area, 7-day average, hover / touch tooltip.
 *        data: [{"iso": "2026-12-01", "label": "01 Dec", "value": 1234.5, "count": 4}, ...]
 *   <div data-chart="bar" data-chart-source="chart-data">   → horizontal bars with tooltips.
 *        data: [{"label": "Rice 5kg", "value": 42, "unit": "units", "details": [["Revenue", "12,000.00", true]]}, ...]
 * Optional data-currency="৳" prefixes money values.
 * Every text is inserted with textContent, so names can't inject HTML.
 */
(function () {
  "use strict";
  var SVG = "http://www.w3.org/2000/svg";

  function readData(id) {
    var el = document.getElementById(id);
    if (!el) return [];
    try {
      var data = JSON.parse(el.textContent);
      return Array.isArray(data) ? data.filter(function (d) { return d && d.label != null; }) : [];
    } catch (e) { return []; }
  }

  function fmt(v, currency, decimals) {
    var n = Number(v) || 0;
    var s = n.toLocaleString(undefined, { minimumFractionDigits: decimals || 0, maximumFractionDigits: decimals == null ? 2 : decimals });
    return (currency || "") + s;
  }
  function compact(v, currency) {
    var n = Number(v) || 0, a = Math.abs(n);
    var s = a >= 1e7 ? (n / 1e7).toFixed(1).replace(/\.0$/, "") + "cr" :
            a >= 1e5 ? (n / 1e5).toFixed(1).replace(/\.0$/, "") + "L" :
            a >= 1e3 ? (n / 1e3).toFixed(1).replace(/\.0$/, "") + "k" : String(Math.round(n));
    return (currency || "") + s;
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function svg(tag, attrs) {
    var e = document.createElementNS(SVG, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    return e;
  }

  function niceMax(max) {
    if (max <= 0) return { top: 4, step: 1 };
    var raw = max / 4, mag = Math.pow(10, Math.floor(Math.log10(raw))), step = mag * 10;
    [1, 2, 2.5, 5, 10].some(function (m) { if (raw <= m * mag) { step = m * mag; return true; } return false; });
    return { top: step * Math.ceil(max / step), step: step };
  }

  /* ---------------- Tooltip (shared) ---------------- */
  function makeTip(root) {
    root.classList.add("relative");
    var tip = el("div", "chart-tip");
    tip.setAttribute("role", "status");
    tip.setAttribute("aria-live", "polite");
    root.appendChild(tip);
    return {
      show: function (lines, x, y) {
        tip.textContent = "";
        lines.forEach(function (line, i) {
          var row = el("div", i === 0 ? "chart-tip-title" : "chart-tip-row");
          if (Array.isArray(line)) row.append(el("span", "chart-tip-key", line[0]), el("span", "chart-tip-val", line[1]));
          else row.textContent = line;
          tip.appendChild(row);
        });
        tip.classList.add("is-visible");
        var rw = root.clientWidth, tw = tip.offsetWidth, th = tip.offsetHeight;
        var left = Math.min(Math.max(8, x - tw / 2), Math.max(8, rw - tw - 8));
        var top = y - th - 14;
        if (top < 4) top = y + 18;
        tip.style.transform = "translate(" + left + "px," + top + "px)";
      },
      hide: function () { tip.classList.remove("is-visible"); }
    };
  }

  /* ---------------- Area chart (sales history) ---------------- */
  function smoothPath(pts) {
    // Monotone cubic curve: smooth, and never dips below zero between days.
    if (pts.length < 2) return pts.length ? "M" + pts[0][0] + "," + pts[0][1] : "";
    var n = pts.length, dx = [], m = [], t = [], i;
    for (i = 0; i < n - 1; i++) { dx[i] = pts[i + 1][0] - pts[i][0]; m[i] = (pts[i + 1][1] - pts[i][1]) / dx[i]; }
    t[0] = m[0]; t[n - 1] = m[n - 2];
    for (i = 1; i < n - 1; i++) t[i] = m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2;
    for (i = 0; i < n - 1; i++) {
      if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
      var a = t[i] / m[i], b = t[i + 1] / m[i], s = a * a + b * b;
      if (s > 9) { var k = 3 / Math.sqrt(s); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
    }
    var d = "M" + pts[0][0] + "," + pts[0][1];
    for (i = 0; i < n - 1; i++) {
      var h = dx[i] / 3;
      d += " C" + (pts[i][0] + h) + "," + (pts[i][1] + h * t[i]) + " " + (pts[i + 1][0] - h) + "," +
           (pts[i + 1][1] - h * t[i + 1]) + " " + pts[i + 1][0] + "," + pts[i + 1][1];
    }
    return d;
  }

  function renderArea(root, data, currency) {
    var holder = el("div", "chart-area");
    root.appendChild(holder);
    var legend = el("div", "flex flex-wrap items-center gap-4 text-xs text-moss mt-3");
    var l1 = el("span", "flex items-center gap-2"); l1.append(el("span", "chart-key chart-key-line"), el("span", "", "Revenue per day"));
    var l2 = el("span", "flex items-center gap-2"); l2.append(el("span", "chart-key chart-key-avg"), el("span", "", "7-day average"));
    var l3 = el("span", "flex items-center gap-2"); l3.append(el("span", "chart-key chart-key-holiday"), el("span", "", "Friday"));
    var l4 = el("span", "ml-auto hidden sm:inline", "Hover or tap the chart for details");
    legend.append(l1, l2, l3, l4);
    root.appendChild(legend);
    var tip = makeTip(root);
    var values = data.map(function (d) { return Number(d.value) || 0; });
    var avg = values.map(function (_, i) {
      var from = Math.max(0, i - 6), sum = 0;
      for (var j = from; j <= i; j++) sum += values[j];
      return sum / (i - from + 1);
    });
    var drawnOnce = false;

    function draw() {
      holder.textContent = "";
      var W = Math.max(280, holder.clientWidth), H = W < 520 ? 230 : 290;
      var pad = { l: W < 520 ? 44 : 60, r: 14, t: 16, b: 34 };
      var iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
      var scale = niceMax(Math.max.apply(null, values.concat(avg)));
      var n = data.length;
      var x = function (i) { return pad.l + (n === 1 ? iw / 2 : (i / (n - 1)) * iw); };
      var y = function (v) { return pad.t + ih - (v / scale.top) * ih; };
      var chart = svg("svg", { viewBox: "0 0 " + W + " " + H, width: W, height: H, class: "block w-full h-auto select-none", role: "img",
        "aria-label": "Revenue per day from " + data[0].label + " to " + data[n - 1].label });

      var defs = svg("defs");
      var grad = svg("linearGradient", { id: "se-area-grad", x1: 0, y1: 0, x2: 0, y2: 1 });
      grad.append(svg("stop", { offset: "0%", class: "chart-grad-top" }), svg("stop", { offset: "100%", class: "chart-grad-bottom" }));
      defs.appendChild(grad);
      chart.appendChild(defs);

      // Fridays (weekly holiday) lightly shaded
      var slot = n === 1 ? iw : iw / (n - 1);
      if (n <= 120) {
        data.forEach(function (d, i) {
          if (d.iso && new Date(d.iso + "T00:00:00").getDay() === 5) {
            var left = Math.max(pad.l, x(i) - slot / 2), right = Math.min(pad.l + iw, x(i) + slot / 2);
            chart.appendChild(svg("rect", { x: left, y: pad.t, width: Math.max(0, right - left), height: ih, class: "chart-holiday" }));
          }
        });
      }
      // Grid + y axis labels
      for (var v = 0; v <= scale.top + 1e-9; v += scale.step) {
        var gy = y(v);
        chart.appendChild(svg("line", { x1: pad.l, x2: W - pad.r, y1: gy, y2: gy, class: v === 0 ? "chart-axis" : "chart-grid" }));
        var t = svg("text", { x: pad.l - 8, y: gy + 4, "text-anchor": "end", class: "chart-label" });
        t.textContent = compact(v, currency);
        chart.appendChild(t);
      }
      // X axis labels, about one every 70px
      var every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(iw / 70))));
      var ticks = [];
      for (var k = 0; k < n; k += every) ticks.push(k);
      if (ticks[ticks.length - 1] !== n - 1) {
        if (n - 1 - ticks[ticks.length - 1] < every * 0.6 && ticks.length > 1) ticks.pop();  // keep labels apart
        ticks.push(n - 1);                                                                     // always show the last day
      }
      ticks.forEach(function (i) {
        var d = data[i], last = i === n - 1;
        var tx = svg("text", { x: x(i), y: H - 10, "text-anchor": i === 0 && n > 1 ? "start" : (last && n > 1 ? "end" : "middle"), class: "chart-label" });
        tx.textContent = d.label;
        chart.appendChild(tx);
      });

      var pts = values.map(function (val, i) { return [x(i), y(val)]; });
      var linePath = smoothPath(pts);
      var area = svg("path", { d: linePath + " L" + x(n - 1) + "," + y(0) + " L" + x(0) + "," + y(0) + " Z", fill: "url(#se-area-grad)" });
      var line = svg("path", { d: linePath, class: "chart-line" });
      var avgLine = svg("path", { d: smoothPath(avg.map(function (val, i) { return [x(i), y(val)]; })), class: "chart-avg" });
      chart.append(area, avgLine, line);
      if (iw / n > 9) {
        values.forEach(function (val, i) { if (val > 0) chart.appendChild(svg("circle", { cx: x(i), cy: y(val), r: 2.6, class: "chart-dot" })); });
      }

      // Hover / touch layer
      var cross = svg("line", { x1: 0, x2: 0, y1: pad.t, y2: pad.t + ih, class: "chart-cross", visibility: "hidden" });
      var focus = svg("circle", { r: 5.5, class: "chart-focus", visibility: "hidden" });
      var hit = svg("rect", { x: pad.l, y: pad.t, width: iw, height: ih, fill: "transparent", style: "cursor:crosshair" });
      chart.append(cross, focus, hit);

      function indexAt(evt) {
        var rect = chart.getBoundingClientRect();
        var px = (evt.clientX - rect.left) * (W / rect.width);
        var i = n === 1 ? 0 : Math.round(((px - pad.l) / iw) * (n - 1));
        return Math.min(n - 1, Math.max(0, i));
      }
      function show(evt) {
        var i = indexAt(evt), d = data[i];
        cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
        focus.setAttribute("cx", x(i)); focus.setAttribute("cy", y(values[i])); focus.setAttribute("visibility", "visible");
        var date = d.iso ? new Date(d.iso + "T00:00:00").toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" }) : d.label;
        var count = Number(d.count) || 0;
        var lines = [date, ["Revenue", fmt(values[i], currency, 2)], ["Invoices", String(count)]];
        if (count) lines.push(["Average sale", fmt(values[i] / count, currency, 2)]);
        lines.push(["7-day average", fmt(avg[i], currency, 2)]);
        var rect = chart.getBoundingClientRect(), rr = root.getBoundingClientRect();
        tip.show(lines, rect.left - rr.left + x(i) * (rect.width / W), rect.top - rr.top + y(values[i]) * (rect.height / H));
      }
      function hide() { cross.setAttribute("visibility", "hidden"); focus.setAttribute("visibility", "hidden"); tip.hide(); }
      hit.addEventListener("pointermove", show);
      hit.addEventListener("pointerdown", show);
      hit.addEventListener("pointerleave", hide);
      holder.appendChild(chart);

      if (!drawnOnce && !window.matchMedia("(prefers-reduced-motion: reduce)").matches && line.getTotalLength) {
        drawnOnce = true;
        var len = line.getTotalLength();
        line.style.strokeDasharray = len; line.style.strokeDashoffset = len;
        area.style.opacity = 0;
        requestAnimationFrame(function () {
          requestAnimationFrame(function () {
            line.style.transition = "stroke-dashoffset 1.1s ease-out"; line.style.strokeDashoffset = 0;
            area.style.transition = "opacity .9s ease-out .35s"; area.style.opacity = 1;
          });
        });
        setTimeout(function () { line.style.strokeDasharray = ""; }, 1300);
      }
    }
    draw();
    var timer, lastWidth = holder.clientWidth;
    window.addEventListener("resize", function () {
      clearTimeout(timer);
      timer = setTimeout(function () { if (holder.clientWidth !== lastWidth) { lastWidth = holder.clientWidth; draw(); } }, 150);
    });
  }

  /* ---------------- Horizontal bars ---------------- */
  function renderBars(root, data, currency) {
    var tip = makeTip(root);
    var total = data.reduce(function (s, d) { return s + (Number(d.value) || 0); }, 0) || 1;
    var max = Math.max.apply(null, data.map(function (d) { return Number(d.value) || 0; })) || 1;
    data.forEach(function (d, idx) {
      var row = el("div", "chart-bar-row flex flex-col gap-1.5");
      row.tabIndex = 0;
      var head = el("div", "flex justify-between text-sm gap-3");
      var valueText = currency ? fmt(d.value, currency, 2) : fmt(d.value) + (d.unit ? " " + d.unit : "");
      head.append(el("span", "font-semibold truncate", d.label), el("span", "tabular-nums text-moss shrink-0", valueText));
      var track = el("div", "bar-track");
      var fill = el("div", "bar-fill");
      fill.style.width = "0";
      track.appendChild(fill);
      row.append(head, track);
      root.appendChild(row);
      requestAnimationFrame(function () { fill.style.width = Math.max(2, (Number(d.value) || 0) / max * 100) + "%"; });

      function show(evt) {
        var lines = ["#" + (idx + 1) + " · " + d.label, [currency ? "Value" : "Sold", valueText],
                     ["Share of total", ((Number(d.value) || 0) / total * 100).toFixed(1) + "%"]];
        (d.details || []).forEach(function (pair) {
          if (Array.isArray(pair)) lines.push([pair[0], (pair[2] ? currency || root.getAttribute("data-money") || "" : "") + pair[1]]);
        });
        var rr = root.getBoundingClientRect(), br = track.getBoundingClientRect();
        var px = evt && evt.clientX ? evt.clientX - rr.left : br.left - rr.left + br.width / 2;
        tip.show(lines, px, br.top - rr.top);
      }
      row.addEventListener("pointermove", show);
      row.addEventListener("pointerdown", show);
      row.addEventListener("focus", function () { show(null); });
      row.addEventListener("pointerleave", tip.hide);
      row.addEventListener("blur", tip.hide);
    });
  }

  document.querySelectorAll("[data-chart]").forEach(function (root) {
    var data = readData(root.getAttribute("data-chart-source"));
    var empty = root.querySelector("[data-chart-empty]");
    var kind = root.getAttribute("data-chart");
    var currency = root.getAttribute("data-currency") || "";
    if (!data.length) return;                    // keep the "no data" message
    if ((kind === "area" || kind === "column") && !data.some(function (d) { return Number(d.value) > 0; })) return;
    if (empty) empty.remove();
    if (kind === "area" || kind === "column") renderArea(root, data, currency);
    else renderBars(root, data, currency);
  });
})();
