/**
 * notice.js — the "university project" notice (templates/partials/academic_notice.html).
 * Opens on the first visit in this browser (after the splash), and again whenever an element
 * with [data-open-notice] is clicked. "I understand" (or Esc / Meet the team) remembers the
 * choice in localStorage so it doesn't come back on every page.
 */
(function () {
  "use strict";
  var KEY = "stockease-academic-notice-v1";
  var box = document.getElementById("academic-notice");
  if (!box) return;
  var lastFocus = null;

  function seen() { try { return localStorage.getItem(KEY) === "1"; } catch (e) { return false; } }
  function remember() { try { localStorage.setItem(KEY, "1"); } catch (e) { /* private mode */ } }

  function open() {
    lastFocus = document.activeElement;
    box.hidden = false;
    box.classList.remove("is-leaving");
    box.classList.add("is-open");
    document.body.style.overflow = "hidden";
    var btn = box.querySelector("[data-notice-focus]");
    if (btn) setTimeout(function () { btn.focus({ preventScroll: true }); }, 60);
  }
  function close() {
    remember();
    box.classList.add("is-leaving");
    document.body.style.overflow = "";
    setTimeout(function () { box.classList.remove("is-open", "is-leaving"); box.hidden = true; }, 280);
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  }

  box.querySelectorAll("[data-notice-ack]").forEach(function (el) {
    el.addEventListener("click", function () { if (el.tagName === "BUTTON") close(); else remember(); });
  });
  box.addEventListener("click", function (e) { if (e.target === box) close(); });
  document.addEventListener("keydown", function (e) {
    if (!box.classList.contains("is-open")) return;
    if (e.key === "Escape") { e.preventDefault(); close(); return; }
    if (e.key === "Tab") { // keep keyboard focus inside the notice
      var items = box.querySelectorAll("a, button");
      var first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  document.addEventListener("click", function (e) {
    var t = e.target.closest && e.target.closest("[data-open-notice]");
    if (t) { e.preventDefault(); open(); }
  });

  if (!seen()) {
    var splash = document.documentElement.classList.contains("show-splash");
    setTimeout(open, splash ? 1500 : 350);
  }
})();
