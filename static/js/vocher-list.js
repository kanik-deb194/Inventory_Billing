/**
 * voucher-list.js — the manager's voucher list (billing/voucher_list.html).
 *
 *  1. The list box is as tall as 5 vouchers; the others are reached by scrolling inside it.
 *  2. Search as you type, by name ("gold") or discount rate ("35" or "35%").
 *     The Search button does the same on the server (?q=...), so searching works without this file too.
 *  3. The search and scroll position are kept after Activate, Deactivate or Delete reloads the page.
 */
(function () {
  "use strict";
  var VISIBLE = 5;
  var STORE = "stockease-voucher-list";
  var list = document.getElementById("voucher-list");
  var input = document.getElementById("voucher-search");
  if (!list || !input) return;
  var rows = Array.from(list.querySelectorAll("[data-voucher-name]"));
  var noMatch = document.getElementById("voucher-no-match");

  /** Measured, not fixed, because a voucher takes more lines on a phone. */
  function fitHeight() {
    var shown = rows.filter(function (row) { return !row.classList.contains("hidden"); });
    var last = shown[VISIBLE - 1];
    list.style.maxHeight = shown.length > VISIBLE ? last.offsetTop + last.offsetHeight - shown[0].offsetTop + "px" : "none";
  }

  function matches(row, term) {
    if (!term || row.dataset.voucherName.indexOf(term) !== -1) return true;
    var rate = /^(\d+)\s*(%?)$/.exec(term);
    if (!rate) return false;
    // "5%" is exactly 5%; "5" also finds 50% while you are still typing
    return rate[2] ? row.dataset.voucherPercent === rate[1] : row.dataset.voucherPercent.indexOf(rate[1]) === 0;
  }

  function filter() {
    var term = input.value.trim().toLowerCase(), count = 0;
    rows.forEach(function (row) {
      var show = matches(row, term);
      row.classList.toggle("hidden", !show);
      if (show) count += 1;
    });
    list.classList.toggle("hidden", count === 0);
    noMatch.classList.toggle("hidden", count > 0);
    list.scrollTop = 0;
    fitHeight();
  }

  input.addEventListener("input", filter);
  document.getElementById("voucher-search-form").addEventListener("submit", function (e) {
    e.preventDefault();      // already filtered here, no need to reload the page
    filter();
  });
  window.addEventListener("resize", fitHeight);
  window.addEventListener("load", fitHeight);   // the web font can change the row height

  list.addEventListener("submit", function () {
    try { sessionStorage.setItem(STORE, JSON.stringify({ term: input.value, top: list.scrollTop })); } catch (err) { /* storage is off */ }
  });
  var saved = null;
  try {
    saved = JSON.parse(sessionStorage.getItem(STORE));
    sessionStorage.removeItem(STORE);
  } catch (err) { /* storage is off */ }
  if (saved) input.value = saved.term;
  filter();
  if (saved) list.scrollTop = saved.top;
})();
