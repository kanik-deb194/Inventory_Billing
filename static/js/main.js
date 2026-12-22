/**
 * main.js — shared behaviour for every page.
 *  - splash loader, top progress bar, sticky header shadow, back-to-top
 *  - light / dark theme toggle (saved in this browser)
 *  - user dropdown and the manager menu drawer on phones
 *  - Back buttons, show/hide password (eye icon) and Caps Lock warning
 *  - confirmation dialog for forms with data-confirm="..."
 *  - prevents double form submission
 *  - keyboard shortcuts: "/" search, "N" new invoice, "T" theme
 */
(function () {
  "use strict";
  var html = document.documentElement;

  /* ---------- Splash loader ---------- */
  function hideSplash() { html.classList.add("splash-done"); }
  if (html.classList.contains("show-splash")) {
    var started = performance.now();
    window.addEventListener("load", function () {
      setTimeout(hideSplash, Math.max(0, 650 - (performance.now() - started)));
    });
    setTimeout(hideSplash, 2500);
  }

  /* ---------- Top progress bar while the next page loads ---------- */
  var bar = document.getElementById("nav-progress");
  function startProgress() { if (bar) bar.classList.add("is-active"); }
  document.addEventListener("click", function (e) {
    var a = e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || a.target === "_blank" || a.hasAttribute("download")) return;
    var url = new URL(a.href, location.href);
    if (url.origin !== location.origin || (url.pathname === location.pathname && url.hash)) return;
    startProgress();
  });
  document.addEventListener("submit", function (e) { if (!e.defaultPrevented) startProgress(); });
  window.addEventListener("pageshow", function () { if (bar) bar.classList.remove("is-active"); });

  /* ---------- Header shadow + back-to-top button ---------- */
  var header = document.getElementById("site-header");
  var toTop = document.getElementById("to-top");
  var ticking = false;
  function onScroll() {
    var y = window.scrollY;
    if (header) header.classList.toggle("is-scrolled", y > 8);
    if (toTop) toTop.classList.toggle("is-visible", y > 500);
    ticking = false;
  }
  window.addEventListener("scroll", function () { if (!ticking) { ticking = true; requestAnimationFrame(onScroll); } }, { passive: true });
  if (toTop) toTop.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: "smooth" }); });
  onScroll();

  /* ---------- Theme toggle ---------- */
  function setTheme(dark, origin) {
    var apply = function () {
      html.classList.toggle("dark", dark);
      try { localStorage.setItem("stockease-theme", dark ? "dark" : "light"); } catch (e) { /* ignore */ }
    };
    var reduce = window.prefersLessMotion();
    if (document.startViewTransition && origin && !reduce) {
      var r = origin.getBoundingClientRect();
      var x = r.left + r.width / 2, y = r.top + r.height / 2;
      var radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
      document.startViewTransition(apply).ready.then(function () {
        html.animate({ clipPath: ["circle(0px at " + x + "px " + y + "px)", "circle(" + radius + "px at " + x + "px " + y + "px)"] },
          { duration: 550, easing: "ease-in-out", pseudoElement: "::view-transition-new(root)" });
      }).catch(function () {});
    } else {
      apply();
    }
  }
  document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () { setTheme(!html.classList.contains("dark"), btn); });
  });

  /* ---------- Animations on / off ---------- */
  function setMotion(on) {
    try { localStorage.setItem("stockease-motion", on ? "on" : "off"); } catch (e) { /* ignore */ }
    location.replace(location.href.split("#")[0]);   // reload so every effect starts with the new setting
  }
  var motionBtns = document.querySelectorAll("[data-motion-toggle]");
  motionBtns.forEach(function (btn) {
    var on = !window.prefersLessMotion();
    btn.setAttribute("aria-pressed", String(on));
    btn.title = on ? "Animations are on (click to turn off)" : "Animations are off (click to turn on)";
    btn.setAttribute("aria-label", btn.title);
    btn.classList.toggle("is-off", !on);
    btn.addEventListener("click", function () { setMotion(!on); });
  });
  // Tell people once why nothing moves: their device asks for less motion.
  window.addEventListener("load", function () {
    try {
      if (!motionBtns.length || !window.prefersLessMotion() || localStorage.getItem("stockease-motion") || localStorage.getItem("stockease-motion-hint")) return;
      if (!window.showToast) return;
      localStorage.setItem("stockease-motion-hint", "1");
      window.showToast("Your device has animations turned off. Use the sparkle button at the top to turn them on here.", "warning");
    } catch (e) { /* ignore */ }
  });

  /* ---------- Header dropdown ---------- */
  document.querySelectorAll("[data-dropdown]").forEach(function (root) {
    var toggle = root.querySelector("[data-dropdown-toggle]");
    var menu = root.querySelector("[data-dropdown-menu]");
    if (!toggle || !menu) return;
    function setOpen(open) {
      menu.classList.toggle("hidden", !open);
      toggle.setAttribute("aria-expanded", String(open));
      var chevron = toggle.querySelector("svg:last-child");
      if (chevron) chevron.style.transform = open ? "rotate(180deg)" : "";
    }
    toggle.addEventListener("click", function (e) { e.stopPropagation(); setOpen(menu.classList.contains("hidden")); });
    document.addEventListener("click", function (e) { if (!root.contains(e.target)) setOpen(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setOpen(false); });
  });

  /* ---------- Manager drawer (phones / tablets) ---------- */
  var drawer = document.getElementById("manager-drawer");
  var drawerToggle = document.querySelector("[data-drawer-toggle]");
  function setDrawer(open) {
    if (!drawer) return;
    document.body.classList.toggle("drawer-open", open);
    drawer.style.transform = open ? "translateX(0)" : "";
    if (drawerToggle) drawerToggle.setAttribute("aria-expanded", String(open));
    document.body.style.overflow = open ? "hidden" : "";
  }
  if (drawerToggle) drawerToggle.addEventListener("click", function () { setDrawer(!document.body.classList.contains("drawer-open")); });
  document.querySelectorAll("[data-drawer-close]").forEach(function (el) { el.addEventListener("click", function () { setDrawer(false); }); });
  window.addEventListener("resize", function () { if (window.innerWidth >= 1024) setDrawer(false); });

  /* ---------- Back buttons ----------
   * The site keeps its own short trail of pages in sessionStorage, so "Back" always goes
   * to the page you came from, not to a form you just submitted:
   *   list -> detail -> edit (save) -> detail   then Back goes to the list.
   * Rules: a submitted form page is dropped from the trail; the same page with other
   * filters replaces itself; visiting a page that is already in the trail cuts the trail
   * back to it (no loops). Without a trail the button's own link is used.
   */
  var TRAIL_KEY = "stockease-trail", POST_KEY = "stockease-posted-from";
  function readTrail() { try { return JSON.parse(sessionStorage.getItem(TRAIL_KEY)) || []; } catch (err) { return []; } }
  function saveTrail(t) { try { sessionStorage.setItem(TRAIL_KEY, JSON.stringify(t.slice(-30))); } catch (err) { /* private mode */ } }
  var here = location.pathname + location.search;
  function recordVisit() {
    var trail = readTrail();
    if (/^\/accounts\/(login|signup|verify)/.test(location.pathname) || document.body.hasAttribute("data-no-trail")) {
      trail = [];
    } else {
      var postedFrom = sessionStorage.getItem(POST_KEY);
      sessionStorage.removeItem(POST_KEY);
      if (postedFrom && trail.length && trail[trail.length - 1] === postedFrom && postedFrom !== here) trail.pop();
      var path = location.pathname, found = -1;
      for (var i = trail.length - 1; i >= 0; i--) {
        if (trail[i].split("?")[0] === path) { found = i; break; }
      }
      if (found >= 0) { trail = trail.slice(0, found); }
      trail.push(here);
    }
    saveTrail(trail);
  }
  recordVisit();
  window.addEventListener("pageshow", function (e) { if (e.persisted) recordVisit(); });

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if ((form.getAttribute("method") || "get").toLowerCase() === "post") {
      try { sessionStorage.setItem(POST_KEY, here); } catch (err) { /* ignore */ }
    }
  }, true);

  document.querySelectorAll("[data-back-link]").forEach(function (el) {
    el.addEventListener("click", function (e) {
      var t = readTrail();
      if (t.length >= 2 && t[t.length - 1] === here) {
        e.preventDefault();
        startProgress();
        location.href = t[t.length - 2];   // the trail cuts itself back when that page opens
      }
      // otherwise the link's href (a sensible fallback page) is followed
    });
  });

  /* ---------- Show / hide password + Caps Lock warning ---------- */
  var EYE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  var EYE_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3l18 18M10.6 10.6a3 3 0 004.2 4.2M9.9 5.2A10.4 10.4 0 0112 5c6.4 0 10 7 10 7a17.6 17.6 0 01-3.2 4.2M6.6 6.6C3.8 8.4 2 12 2 12s3.6 7 10 7a9.7 9.7 0 005.4-1.6"/></svg>';
  document.querySelectorAll('input[type="password"]').forEach(function (input) {
    var wrap = document.createElement("div");
    wrap.className = "password-wrap";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "password-toggle";
    btn.setAttribute("aria-label", "Show password");
    btn.setAttribute("aria-pressed", "false");
    btn.innerHTML = EYE;
    btn.addEventListener("click", function () {
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.innerHTML = show ? EYE_OFF : EYE;
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
      btn.setAttribute("aria-pressed", String(show));
      input.focus({ preventScroll: true });
    });
    wrap.appendChild(btn);

    var warn = document.createElement("p");
    warn.className = "caps-warning hidden";
    warn.textContent = "Caps Lock is on";
    wrap.insertAdjacentElement("afterend", warn);
    function caps(e) { if (e.getModifierState) warn.classList.toggle("hidden", !e.getModifierState("CapsLock")); }
    input.addEventListener("keydown", caps);
    input.addEventListener("keyup", caps);
    input.addEventListener("blur", function () { warn.classList.add("hidden"); });
  });
  // Password fields go back to hidden before the form is sent (browsers won't save them as plain text).
  document.addEventListener("submit", function (e) {
    e.target.querySelectorAll(".password-wrap input[type=text]").forEach(function (i) { i.type = "password"; });
  }, true);

  /* ---------- Confirm dialog ---------- */
  var modal = document.getElementById("confirm-modal");
  var pendingForm = null;
  function closeModal() { if (modal) modal.classList.add("hidden"); pendingForm = null; }
  if (modal) {
    modal.querySelector("[data-confirm-cancel]").addEventListener("click", closeModal);
    modal.querySelector("[data-confirm-ok]").addEventListener("click", function () {
      var form = pendingForm;
      closeModal();
      if (form) { form.dataset.confirmed = "1"; form.requestSubmit ? form.requestSubmit() : form.submit(); }
    });
    modal.addEventListener("click", function (e) { if (e.target === modal) closeModal(); });
  }
  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form.hasAttribute("data-confirm") || form.dataset.confirmed === "1" || !modal) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    pendingForm = form;
    document.getElementById("confirm-modal-text").textContent = form.getAttribute("data-confirm");
    modal.classList.remove("hidden");
    modal.querySelector("[data-confirm-ok]").focus();
  }, true);

  /* ---------- Prevent double submit (POST forms only) ---------- */
  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (e.defaultPrevented || (form.method || "").toLowerCase() !== "post") return;
    form.querySelectorAll("button[type=submit], input[type=submit]").forEach(function (btn) {
      btn.disabled = true;
      if (btn.tagName === "BUTTON") {
        btn.dataset.originalHtml = btn.innerHTML;
        btn.innerHTML = '<span class="h-4 w-4 rounded-full border-2 border-current border-r-transparent animate-spin"></span> Please wait…';
      }
    });
  });
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("button[data-original-html]").forEach(function (btn) {
      btn.disabled = false; btn.innerHTML = btn.dataset.originalHtml; delete btn.dataset.originalHtml;
    });
  });

  /* ---------- Dialogs (Excel import) ---------- */
  document.querySelectorAll("[data-open-dialog]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var dlg = document.getElementById(btn.getAttribute("data-open-dialog"));
      if (dlg && dlg.showModal) dlg.showModal();
    });
  });
  document.querySelectorAll("dialog").forEach(function (dlg) {
    dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });   // click outside
    dlg.querySelectorAll("[data-close-dialog]").forEach(function (b) { b.addEventListener("click", function () { dlg.close(); }); });
    dlg.querySelectorAll("input[type=file]").forEach(function (input) {
      input.addEventListener("change", function () {
        var label = input.closest(".import-drop");
        var name = input.files && input.files[0] ? input.files[0].name : "";
        if (label) {
          label.classList.toggle("has-file", !!name);
          var span = label.querySelector("[data-file-name]");
          if (span) span.textContent = name || "Choose an .xlsx file";
        }
      });
    });
  });

  /* ---------- Small helpers ---------- */
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { if (el.form) { startProgress(); el.form.submit(); } });
  });

  /* ---------- Image preview (product image, profile photo, customer photo) ---------- */
  document.querySelectorAll("[data-image-input]").forEach(function (input) {
    input.addEventListener("change", function () {
      var file = input.files && input.files[0];
      var preview = document.getElementById(input.getAttribute("data-preview") || "image-preview");
      if (!preview || !file) return;
      if (!/^image\/(jpeg|png|webp)$/.test(file.type)) {
        if (window.showToast) window.showToast("Only JPG, PNG or WebP images are allowed.", "error");
        input.value = ""; return;
      }
      if (file.size > 2 * 1024 * 1024) {
        if (window.showToast) window.showToast("The image is too large. Maximum size is 2 MB.", "error");
        input.value = ""; return;
      }
      if (preview.tagName !== "IMG") {             // initials circle -> real photo
        var img = document.createElement("img");
        img.id = preview.id;
        img.alt = "Photo preview";
        img.className = preview.className.replace("avatar-initials", "");
        preview.replaceWith(img);
        preview = img;
      }
      preview.src = URL.createObjectURL(file);
    });
  });

  /* ---------- Progress bars ----------
   * Each bar grows when it scrolls into view (and its card has started to fade in), so the fill is seen.
   */
  function fillBar(b) {
    var v = parseFloat(b.dataset.barValue) || 0;
    var max = parseFloat(b.dataset.barMax) || 0;
    b.style.width = (max > 0 ? Math.min(100, Math.max(4, (v / max) * 100)) : 0) + "%";
  }
  var bars = document.querySelectorAll("[data-bar-value]");
  if ("IntersectionObserver" in window) {
    var barObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        barObserver.unobserve(entry.target);
        setTimeout(function () { fillBar(entry.target); }, 150);
      });
    }, { threshold: 0.2 });
    bars.forEach(function (b) { barObserver.observe(b); });
  } else {
    requestAnimationFrame(function () { bars.forEach(fillBar); });
  }

  /* ---------- Keyboard shortcuts ---------- */
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { closeModal(); setDrawer(false); return; }
    var t = e.target;
    if (e.ctrlKey || e.metaKey || e.altKey || (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)))) return;
    if (e.key === "/") {
      var search = document.querySelector("[data-shortcut-search], #product-search, main input[type=search]");
      if (search) { e.preventDefault(); search.focus(); search.select && search.select(); }
    } else if (e.key === "n" || e.key === "N") {
      var url = document.body.dataset.newInvoiceUrl;
      if (url && location.pathname !== url) { startProgress(); location.href = url; }
    } else if (e.key === "t" || e.key === "T") {
      setTheme(!html.classList.contains("dark"), document.querySelector("[data-theme-toggle]"));
    }
  });
})();
