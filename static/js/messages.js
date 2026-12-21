/**
 * messages.js — flash message toasts (templates/partials/messages.html).
 * Every message disappears by itself after a few seconds (errors stay a little longer so
 * they can be read). Hovering a message pauses the timer; the × closes it straight away.
 */
(function () {
  "use strict";
  var DURATION = { success: 4500, info: 4500, warning: 7000, error: 8000 };

  function typeOf(toast) {
    var m = /toast-(success|info|warning|error)/.exec(toast.className);
    return m ? m[1] : "info";
  }

  function dismiss(toast) {
    if (toast.dataset.leaving) return;
    toast.dataset.leaving = "1";
    toast.classList.add("is-leaving");          // CSS animation wins over the entry animation
    setTimeout(function () {
      toast.remove();
      var stack = document.getElementById("toast-stack");
      if (stack && !stack.children.length) stack.remove();
    }, 360);
  }

  function arm(toast) {
    var ms = DURATION[typeOf(toast)] || 5000;
    toast.style.setProperty("--toast-ms", ms + "ms");
    var remaining = ms, started = Date.now(), timer = setTimeout(function () { dismiss(toast); }, remaining);
    toast.addEventListener("mouseenter", function () {
      clearTimeout(timer);
      remaining -= Date.now() - started;
    });
    toast.addEventListener("mouseleave", function () {
      started = Date.now();
      timer = setTimeout(function () { dismiss(toast); }, Math.max(remaining, 1200));
    });
    var closeBtn = toast.querySelector("[data-toast-close]");
    if (closeBtn) closeBtn.addEventListener("click", function () { clearTimeout(timer); dismiss(toast); });
  }

  document.querySelectorAll("[data-toast]").forEach(arm);

  // A page restored from the back/forward cache must not show old messages again.
  window.addEventListener("pageshow", function (e) {
    if (e.persisted) document.querySelectorAll("[data-toast]").forEach(dismiss);
  });

  /** Show a toast from other scripts: window.showToast("Saved", "success") */
  window.showToast = function (text, type) {
    type = DURATION[type] ? type : "info";
    var stack = document.getElementById("toast-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "toast-stack";
      stack.className = "fixed top-24 right-4 left-4 sm:left-auto sm:w-96 z-[70] flex flex-col gap-3";
      stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    var toast = document.createElement("div");
    toast.className = "toast-" + type;
    toast.setAttribute("role", type === "error" ? "alert" : "status");
    var p = document.createElement("p");
    p.className = "flex-1 text-sm font-medium pt-1";
    p.textContent = text;                       // textContent: safe against XSS
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "text-forest/60 hover:text-forest text-xl leading-none";
    btn.setAttribute("aria-label", "Dismiss message");
    btn.setAttribute("data-toast-close", "");
    btn.textContent = "×";
    var bar = document.createElement("span");
    bar.className = "toast-progress";
    toast.append(p, btn, bar);
    stack.appendChild(toast);
    arm(toast);
  };
})();
