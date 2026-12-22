/**
 * effects.js — the "wow" layer. Pure decoration: if it fails, the app still works.
 *  - soft background light that follows the mouse
 *  - cursor effect: glowing dot, springy ring that grows over clickable things, comet trail, click burst
 *  - spotlight on cards, 3D tilt on [data-tilt], ripple on buttons
 *  - scroll-reveal for cards, count-up numbers for [data-count]
 *  - check mark that draws itself after a new invoice is saved
 * Everything is switched off for people who prefer reduced motion,
 * and the mouse effects only run on devices with a real mouse.
 */
(function () {
  "use strict";
  var html = document.documentElement;
  var reduce = window.prefersLessMotion();
  var finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;

  /* ---------- Count-up numbers ---------- */
  function countUp(el) {
    var target = parseFloat(String(el.dataset.count).replace(/,/g, "")) || 0;
    var decimals = parseInt(el.dataset.decimals || "0", 10);
    var suffix = el.dataset.suffix || "";
    var fmt = function (v) { return v.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix; };
    if (reduce || target === 0) { el.textContent = fmt(target); return; }
    var start = performance.now(), dur = 900;
    (function step(now) {
      var p = Math.min(1, (now - start) / dur);
      el.textContent = fmt(target * (1 - Math.pow(1 - p, 3)));
      if (p < 1) requestAnimationFrame(step);
    })(start);
  }

  /* ---------- Scroll reveal ---------- */
  var main = document.getElementById("main");
  if (main) {
    main.querySelectorAll(":scope > section, :scope > div > section, :scope > .neu-card, :scope > div > .neu-card, :scope > form.neu-card").forEach(function (el) {
      if (!el.hasAttribute("data-reveal")) el.setAttribute("data-reveal", "");
    });
  }
  var revealEls = document.querySelectorAll("[data-reveal]");
  var countEls = document.querySelectorAll("[data-count]");
  if ("IntersectionObserver" in window && !reduce) {
    html.classList.add("reveal-ready");
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        var el = entry.target;
        if (el.hasAttribute("data-reveal")) {
          el.classList.add("is-visible");
          // Once it has faded in, drop the reveal styles so the card's own hover lift and shadow work again.
          setTimeout(function () {
            el.removeAttribute("data-reveal");
            el.classList.remove("is-visible");
            el.style.transitionDelay = "";
          }, 650 + (parseFloat(el.style.transitionDelay) || 0));
        }
        if (el.hasAttribute("data-count") && !el.dataset.counted) { el.dataset.counted = "1"; countUp(el); }
        io.unobserve(el);
      });
    }, { rootMargin: "0px 0px -6% 0px", threshold: 0.06 });
    revealEls.forEach(function (el, i) { el.style.transitionDelay = Math.min(i % 6, 5) * 60 + "ms"; io.observe(el); });
    countEls.forEach(function (el) { io.observe(el); });
  } else {
    countEls.forEach(countUp);
  }

  /* ---------- Ripple on buttons ---------- */
  document.addEventListener("pointerdown", function (e) {
    var btn = e.target.closest(".neu-btn, .neu-btn-primary, .neu-btn-danger, .neu-btn-danger-solid, .neu-icon-btn, .bottom-nav-fab");
    if (!btn || reduce) return;
    var r = btn.getBoundingClientRect();
    var size = Math.max(r.width, r.height);
    var span = document.createElement("span");
    span.className = "ripple";
    span.style.width = span.style.height = size + "px";
    span.style.left = e.clientX - r.left - size / 2 + "px";
    span.style.top = e.clientY - r.top - size / 2 + "px";
    if (getComputedStyle(btn).position === "static") btn.style.position = "relative";
    btn.appendChild(span);
    setTimeout(function () { span.remove(); }, 650);
  });

  /* ---------- Invoice saved: check mark (billing/invoice_detail.html) ----------
   * Only right after the invoice was created, which is when its success message is on the page.
   */
  var paid = document.querySelector("[data-pay-success]");
  var paidToast = document.querySelector(".toast-success");
  if (paid && paidToast && !reduce && paidToast.textContent.indexOf(paid.getAttribute("data-pay-success")) !== -1) {
    var closePaid = function () {
      if (paid.hidden || paid.classList.contains("is-leaving")) return;
      paid.classList.add("is-leaving");
      setTimeout(function () { paid.hidden = true; paid.classList.remove("is-leaving"); }, 360);
    };
    paid.hidden = false;
    paid.addEventListener("click", closePaid);
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") closePaid(); });
    setTimeout(closePaid, 1900);
  }

  /* ---------- Background light that follows the mouse or finger ----------
   * A soft glow behind the page (under the cards), eased so it trails the cursor a little.
   * Moved with transform only, and the loop stops when the light catches up.
   */
  var light = document.createElement("div");
  light.className = "cursor-light";
  light.setAttribute("aria-hidden", "true");
  var aurora = document.querySelector(".aurora");      // after the background blobs, so it shines over them
  if (aurora) aurora.insertAdjacentElement("afterend", light); else document.body.insertBefore(light, document.body.firstChild);
  var lx = innerWidth / 2, ly = innerHeight / 3, ltx = lx, lty = ly, lightRunning = false;
  var moveLight = function () {
    lx += (ltx - lx) * 0.12; ly += (lty - ly) * 0.12;
    light.style.transform = "translate3d(" + lx.toFixed(1) + "px," + ly.toFixed(1) + "px,0)";
    if (Math.abs(ltx - lx) < 0.5 && Math.abs(lty - ly) < 0.5) lightRunning = false;
    else requestAnimationFrame(moveLight);
  };
  var glow = function (x, y) {
    ltx = x; lty = y;
    light.classList.add("is-visible");
    if (!lightRunning) { lightRunning = true; requestAnimationFrame(moveLight); }
  };
  var dim = function () { light.classList.remove("is-visible"); };
  if (!reduce) {
    document.addEventListener("pointermove", function (e) { if (e.pointerType === "mouse") glow(e.clientX, e.clientY); }, { passive: true });
    var onTouch = function (e) { var t = e.touches[0]; if (t) glow(t.clientX, t.clientY); };
    document.addEventListener("touchstart", onTouch, { passive: true });
    document.addEventListener("touchmove", onTouch, { passive: true });
    document.addEventListener("touchend", dim, { passive: true });
    document.addEventListener("touchcancel", dim, { passive: true });
    document.documentElement.addEventListener("mouseleave", dim);
  }

  if (!finePointer || reduce) return;   // the rest needs a real mouse

  /* ---------- Cursor: dot + springy ring + comet trail + click burst ----------
   * The real mouse pointer stays visible (accessibility); this is decoration on top.
   * One requestAnimationFrame loop that stops itself when the mouse is still.
   */
  var fx = document.getElementById("cursor-fx");
  if (fx) {
    var dot = fx.querySelector(".cursor-dot"), ring = fx.querySelector(".cursor-ring");
    var trail = Array.prototype.slice.call(fx.querySelectorAll(".cursor-trail"));
    var mx = -200, my = -200, rx = -200, ry = -200, vx = 0, vy = 0, running = false;
    var tp = trail.map(function () { return { x: -200, y: -200 }; });
    var place = function (node, x, y, extra) { node.style.transform = "translate3d(" + x + "px," + y + "px,0)" + (extra || ""); };
    var loop = function () {
      // spring for the ring (a little bounce), simple easing for the trail
      vx = (vx + (mx - rx) * 0.16) * 0.72; vy = (vy + (my - ry) * 0.16) * 0.72;
      rx += vx; ry += vy;
      var speed = Math.min(1, Math.sqrt(vx * vx + vy * vy) / 40);
      var angle = Math.atan2(vy, vx) * 180 / Math.PI;
      place(ring, rx, ry, " rotate(" + angle + "deg) scale(" + (1 + speed * 0.35) + "," + (1 - speed * 0.2) + ")");
      var px = mx, py = my;
      tp.forEach(function (p, i) {
        p.x += (px - p.x) * (0.42 - i * 0.05); p.y += (py - p.y) * (0.42 - i * 0.05);
        place(trail[i], p.x, p.y);
        px = p.x; py = p.y;
      });
      var still = Math.abs(mx - rx) < 0.2 && Math.abs(my - ry) < 0.2 && Math.abs(vx) < 0.05 && Math.abs(px - mx) < 0.3;
      if (still) { running = false; place(ring, rx, ry); } else requestAnimationFrame(loop);
    };
    fx.classList.add("is-ready");
    document.addEventListener("pointermove", function (e) {
      if (e.pointerType !== "mouse") return;
      mx = e.clientX; my = e.clientY;
      place(dot, mx, my);
      fx.classList.add("is-visible");
      if (!running) { running = true; requestAnimationFrame(loop); }
      var t = e.target;
      var hot = t.closest && t.closest("a, button, [role=button], select, label, input[type=checkbox], input[type=radio], summary, [data-tilt], .chart-bar-row");
      var text = t.closest && t.closest("input:not([type=checkbox]):not([type=radio]):not([type=submit]):not([type=file]), textarea, [contenteditable]");
      fx.classList.toggle("is-hover", !!hot && !text);
      fx.classList.toggle("is-text", !!text);
    }, { passive: true });
    document.addEventListener("pointerdown", function (e) {
      if (e.pointerType !== "mouse") return;
      fx.classList.add("is-down");
      // little burst of leaves from the click point
      for (var i = 0; i < 10; i++) {
        var spark = document.createElement("span");
        spark.className = "cursor-spark";
        var a = (Math.PI * 2 * i) / 10 + Math.random() * 0.5, dist = 24 + Math.random() * 26;
        spark.style.left = e.clientX + "px"; spark.style.top = e.clientY + "px";
        spark.style.setProperty("--dx", Math.cos(a) * dist + "px");
        spark.style.setProperty("--dy", Math.sin(a) * dist + "px");
        spark.style.setProperty("--s", (0.6 + Math.random() * 0.8).toFixed(2));
        document.body.appendChild(spark);
        setTimeout(spark.remove.bind(spark), 650);
      }
    });
    document.addEventListener("pointerup", function () { fx.classList.remove("is-down"); });
    document.documentElement.addEventListener("mouseleave", function () { fx.classList.remove("is-visible"); });
    document.addEventListener("visibilitychange", function () { if (document.hidden) fx.classList.remove("is-visible"); });
  }

  /* ---------- Spotlight on cards ---------- */
  var lastCard = null, spotFrame = 0, lastEvent = null;
  document.addEventListener("pointermove", function (e) {
    lastEvent = e;
    if (spotFrame) return;
    spotFrame = requestAnimationFrame(function () {
      spotFrame = 0;
      var card = lastEvent.target.closest && lastEvent.target.closest(".neu-card, .neu-card-sm");
      if (!card) return;
      var r = card.getBoundingClientRect();
      card.style.setProperty("--mx", lastEvent.clientX - r.left + "px");
      card.style.setProperty("--my", lastEvent.clientY - r.top + "px");
      lastCard = card;
    });
  }, { passive: true });

  /* ---------- 3D tilt ---------- */
  document.querySelectorAll("[data-tilt]").forEach(function (el) {
    var max = parseFloat(el.dataset.tiltMax || "8");
    var frame = 0, px = 0, py = 0;
    el.style.transition = "transform .25s ease-out, box-shadow .3s ease";
    el.addEventListener("pointermove", function (e) {
      var r = el.getBoundingClientRect();
      px = (e.clientX - r.left) / r.width - 0.5;
      py = (e.clientY - r.top) / r.height - 0.5;
      if (frame) return;
      frame = requestAnimationFrame(function () {
        frame = 0;
        el.style.transform = "perspective(900px) rotateX(" + (-py * max).toFixed(2) + "deg) rotateY(" + (px * max).toFixed(2) + "deg) translateY(-4px)";
      });
    });
    el.addEventListener("pointerleave", function () { el.style.transform = ""; });
  });
})();
