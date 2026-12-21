/**
 * legal.js — Terms / Privacy pages: highlights the section you are reading in the
 * "On this page" list.
 */
(function () {
  "use strict";
  var toc = document.querySelector("[data-legal-toc]");
  if (!toc || !("IntersectionObserver" in window)) return;
  var links = {};
  toc.querySelectorAll('a[href^="#"]').forEach(function (a) { links[a.getAttribute("href").slice(1)] = a; });
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) return;
      Object.keys(links).forEach(function (id) { links[id].classList.toggle("is-active", id === entry.target.id); });
    });
  }, { rootMargin: "-30% 0px -60% 0px" });
  Object.keys(links).forEach(function (id) { var el = document.getElementById(id); if (el) io.observe(el); });
})();
