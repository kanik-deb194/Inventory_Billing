/**
 * bell.js — the notification bell in the header (templates/partials/header.html).
 *  - asks the server for the unread count every 30 s (only while the tab is visible)
 *  - refreshes the list each time the bell is opened, so it is never stale
 *  - rings and bumps the badge when something new arrives
 *  - "Mark all read" works without reloading the page (the form still works without JS)
 * Opening/closing the panel itself is done by the shared [data-dropdown] code in main.js.
 */
(function () {
  "use strict";
  var root = document.querySelector("[data-bell]");
  if (!root) return;
  var feedUrl = root.getAttribute("data-feed-url");
  var btn = root.querySelector(".bell-btn");
  var badge = root.querySelector("[data-bell-count]");
  var list = root.querySelector("[data-bell-list]");
  var summary = root.querySelector("[data-bell-summary]");
  var readAll = root.querySelector("[data-bell-read-all]");
  var unread = parseInt((badge && !badge.hidden && badge.textContent) || "0", 10) || 0;
  var latest = null, busy = false;

  function csrf() {
    var input = root.querySelector("input[name=csrfmiddlewaretoken]");
    return input ? input.value : "";
  }

  function render(count, ring) {
    var grew = count > unread;
    unread = count;
    if (badge) {
      badge.hidden = count === 0;
      badge.textContent = count > 99 ? "99+" : String(count);
      if (grew) { badge.classList.remove("bump"); void badge.offsetWidth; badge.classList.add("bump"); }
    }
    btn.classList.toggle("has-unread", count > 0);
    btn.setAttribute("aria-label", count ? "Notifications, " + count + " unread" : "Notifications");
    if (summary) summary.textContent = count ? count + " unread" : "You're all caught up";
    if (readAll) { var b = readAll.querySelector("button"); if (b) b.disabled = count === 0; }
    document.querySelectorAll("[data-bell-count-mirror]").forEach(function (el) {
      el.textContent = String(count);
      el.hidden = count === 0;
    });
    if (grew && ring) {
      btn.classList.remove("is-ringing"); void btn.offsetWidth; btn.classList.add("is-ringing");
      setTimeout(function () { btn.classList.remove("is-ringing"); }, 1100);
    }
  }

  function refresh(ring) {
    if (busy) return;
    busy = true;
    fetch(feedUrl, { headers: { "Accept": "application/json" }, credentials: "same-origin", cache: "no-store" })
      .then(function (r) {
        var type = r.headers.get("content-type") || "";
        return r.ok && type.indexOf("application/json") !== -1 ? r.json() : null; // logged out: ignore
      })
      .then(function (data) {
        if (!data) return;
        if (list && (latest === null || data.latest !== latest || data.unread !== unread || ring === "open")) {
          list.innerHTML = data.html;
        }
        latest = data.latest;
        render(data.unread, ring === true);
      })
      .catch(function () { /* offline: try again next time */ })
      .then(function () { busy = false; });
  }

  btn.addEventListener("click", function () { refresh("open"); });

  if (readAll) {
    readAll.addEventListener("submit", function (e) {
      e.preventDefault();
      fetch(readAll.action, {
        method: "POST", credentials: "same-origin",
        headers: { "X-CSRFToken": csrf(), "X-Requested-With": "fetch", "Accept": "application/json" },
      })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          if (!data) { readAll.submit(); return; }
          list.querySelectorAll(".bell-item.is-unread").forEach(function (el) { el.classList.remove("is-unread"); });
          render(0, false);
        })
        .catch(function () { readAll.submit(); });
    });
  }

  setInterval(function () { if (!document.hidden) refresh(true); }, 30000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) refresh(true); });
})();
