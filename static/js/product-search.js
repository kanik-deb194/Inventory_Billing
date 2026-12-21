/**
 * product-search.js — instant filter on the product list.
 * Typing in an input with data-live-filter="#table-id" hides rows on the current page
 * that don't match. Press Enter (or "Filter") to search the whole database on the server.
 */
(function () {
  "use strict";
  document.querySelectorAll("[data-live-filter]").forEach(function (input) {
    var table = document.querySelector(input.getAttribute("data-live-filter"));
    if (!table) return;
    var rows = table.querySelectorAll("tbody tr[data-filter-text]");
    var empty = table.parentElement.querySelector("[data-live-filter-empty]");
    var timer;

    function apply() {
      var term = input.value.trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (row) {
        var match = !term || row.getAttribute("data-filter-text").indexOf(term) !== -1;
        row.classList.toggle("hidden", !match);
        if (match) shown++;
      });
      if (empty) empty.classList.toggle("hidden", shown !== 0 || rows.length === 0);
    }

    input.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(apply, 150); });
  });
})();
