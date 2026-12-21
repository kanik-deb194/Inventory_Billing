/**
 * image-fallback.js
 * Ground rule: "Never show a broken image."
 * Loaded (not deferred) in <body> so it catches errors from the very first images.
 * Any <img> that fails to load is swapped for the placeholder in <body data-placeholder-img>.
 */
(function () {
  "use strict";
  var FALLBACK_FLAG = "data-fallback-applied";

  function placeholder() {
    return (document.body && document.body.getAttribute("data-placeholder-img")) || "/static/images/placeholder-product.svg";
  }

  function fix(img) {
    if (!img || img.tagName !== "IMG" || img.hasAttribute(FALLBACK_FLAG)) return;
    img.setAttribute(FALLBACK_FLAG, "1");          // only once, avoids an endless loop
    img.src = img.getAttribute("data-fallback") || placeholder();
  }

  // Error events don't bubble, so listen in the capture phase.
  document.addEventListener("error", function (e) { fix(e.target); }, true);

  // Images that already failed before this script ran.
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("img").forEach(function (img) {
      if (img.complete && img.naturalWidth === 0 && img.getAttribute("src")) fix(img);
    });
  });
})();
