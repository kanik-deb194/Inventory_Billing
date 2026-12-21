/**
 * invoice-search.js — invoice search by customer or date (billing/invoice_list.html).
 *  - submits automatically when a date is picked
 *  - submits after the user stops typing for a moment
 *  - stops "From" being after "To"
 */
(function () {
  "use strict";
  var form = document.querySelector("form[data-invoice-search]");
  if (!form) return;
  var from = form.querySelector("#date_from");
  var to = form.querySelector("#date_to");
  var q = form.querySelector("#q");
  var timer;

  function datesValid() {
    if (from && to && from.value && to.value && from.value > to.value) {
      if (window.showToast) window.showToast("The 'From' date must be before the 'To' date.", "error");
      return false;
    }
    return true;
  }

  if (from && to) {
    from.addEventListener("change", function () { to.min = from.value; if (datesValid()) form.submit(); });
    to.addEventListener("change", function () { from.max = to.value; if (datesValid()) form.submit(); });
    if (from.value) to.min = from.value;
    if (to.value) from.max = to.value;
  }
  if (q) {
    var initial = q.value;
    q.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        var v = q.value.trim();
        if (v !== initial && (v.length === 0 || v.length >= 2)) form.submit();
      }, 600);
    });
    // Keep the cursor in the search box after the page reloads.
    if (initial) { q.focus(); q.setSelectionRange(initial.length, initial.length); }
  }
  form.addEventListener("submit", function (e) { if (!datesValid()) e.preventDefault(); });
})();
