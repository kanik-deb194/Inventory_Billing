/**
 * verify.js — sign-up verification page (templates/accounts/verify.html).
 * Asks the server every few seconds whether the email link was clicked (on this device or
 * another). When something changes the page refreshes itself with location.replace(), so
 * the old page is not left behind in the browser history.
 */
(function () {
  "use strict";
  var root = document.getElementById("verify-root");
  if (!root) return;
  var url = root.getAttribute("data-status-url");
  var email = root.getAttribute("data-email-verified") === "1";
  var phone = root.getAttribute("data-phone-verified") === "1";

  function poll() {
    if (document.hidden) return;
    fetch(url, { headers: { "Accept": "application/json" }, credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (s) {
        if (!s) return;
        if (s.done && s.next) { window.location.replace(s.next); return; }
        if (s.email_verified !== email || s.phone_verified !== phone) window.location.replace(window.location.href);
      })
      .catch(function () { /* offline: try again next time */ });
  }
  setInterval(poll, 4000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) poll(); });

  // "Send a new code" waits for the cool-down (the server checks it too).
  var resend = document.querySelector("[data-resend]");
  if (resend) {
    var left = parseInt(resend.getAttribute("data-resend-in"), 10) || 0;
    var label = resend.textContent;
    var tick = function () {
      if (left > 0) {
        resend.disabled = true;
        resend.textContent = label + " (" + left + "s)";
        left -= 1;
        setTimeout(tick, 1000);
      } else {
        resend.disabled = false;
        resend.textContent = label;
      }
    };
    tick();
  }

  // Only digits in the code box; submit by itself after 6 digits.
  var code = document.getElementById("code");
  if (code) {
    code.addEventListener("input", function () {
      code.value = code.value.replace(/\D/g, "").slice(0, 6);
      if (code.value.length === 6 && code.form) code.form.requestSubmit ? code.form.requestSubmit() : code.form.submit();
    });
  }
})();
