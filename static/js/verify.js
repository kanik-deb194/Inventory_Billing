/**
 * verify.js — sign-up email verification page (templates/accounts/verify.html).
 * Asks the server every few seconds whether the email link was clicked (on this device or
 * another). When it was, the page moves on with location.replace(), so the old page is not
 * left behind in the browser history.
 */
(function () {
  "use strict";
  var root = document.getElementById("verify-root");
  if (!root) return;
  var url = root.getAttribute("data-status-url");
  var email = root.getAttribute("data-email-verified") === "1";

  function poll() {
    if (document.hidden) return;
    fetch(url, { headers: { "Accept": "application/json" }, credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (s) {
        if (!s) return;
        if (s.done && s.next) { window.location.replace(s.next); return; }
        if (s.email_verified !== email) window.location.replace(window.location.href);
      })
      .catch(function () { /* offline: try again next time */ });
  }
  setInterval(poll, 4000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) poll(); });

  // "Send the link again" waits for the cool-down (the server checks it too).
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
})();
