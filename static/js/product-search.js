/**
 * product-search.js — instant filter on the product list.
 * Typing in an input with data-live-filter="#table-id" hides rows on the current page
 * that don't match. Press Enter (or "Filter") to search the whole database on the server.
 * Rows that stop matching fade out before they are hidden; rows that match again slide back in.
 */
(function () {
  "use strict";
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var FADE_MS = 160;

  document.querySelectorAll("[data-live-filter]").forEach(function (input) {
    var table = document.querySelector(input.getAttribute("data-live-filter"));
    if (!table) return;
    var rows = table.querySelectorAll("tbody tr[data-filter-text]");
    var empty = table.parentElement.querySelector("[data-live-filter-empty]");
    var timer;

    function hide(row) {
      if (row.classList.contains("hidden") || row.classList.contains("row-out")) return;
      if (reduce) { row.classList.add("hidden"); return; }
      row.classList.add("row-out");
      row._hideTimer = setTimeout(function () {
        row.classList.add("hidden");
        row.classList.remove("row-out");
      }, FADE_MS);
    }

    function show(row, order) {
      clearTimeout(row._hideTimer);
      row.classList.remove("row-out");
      if (row.classList.contains("hidden")) {
        row.style.setProperty("--i", Math.min(order, 9));   // stagger the rows that come back
        row.classList.remove("hidden");                      // display:none -> visible restarts the slide-in
      }
    }

    function apply() {
      var term = input.value.trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (row) {
        var match = !term || row.getAttribute("data-filter-text").indexOf(term) !== -1;
        if (match) { show(row, shown); shown++; } else { hide(row); }
      });
      if (empty) empty.classList.toggle("hidden", shown !== 0 || rows.length === 0);
    }

    input.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(apply, 150); });
  });
})();
