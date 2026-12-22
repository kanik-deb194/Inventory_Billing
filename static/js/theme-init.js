/**
 * theme-init.js — runs in <head> BEFORE the page is drawn (tiny and blocking on purpose),
 * so there's never a flash of the wrong theme.
 *  - applies the saved light/dark theme (or the system preference)
 *  - decides whether to show the splash loader (first visit of a session to home/dashboard/login)
 *  - marks that JavaScript is available (.js) for reveal animations
 */
(function () {
  var html = document.documentElement;
  html.classList.add("js");
  try {
    var saved = localStorage.getItem("stockease-theme");
    var dark = saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    if (dark) html.classList.add("dark");
  } catch (e) { /* private mode: keep light */ }

  // Animations follow the device's "reduce motion" setting unless the visitor picked otherwise
  // with the header button (saved in this browser).
  try {
    var motion = localStorage.getItem("stockease-motion");
    if (motion === "on" || motion === "off") html.classList.add("motion-" + motion);
  } catch (e) { /* private mode: follow the device */ }
  window.prefersLessMotion = function () {
    if (html.classList.contains("motion-off")) return true;
    return !html.classList.contains("motion-on") && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  };

  var wantsSplash = document.querySelector('meta[name="stockease-splash"]');
  try {
    if (wantsSplash && !sessionStorage.getItem("stockease-splash-seen")) {
      html.classList.add("show-splash");
      sessionStorage.setItem("stockease-splash-seen", "1");
    }
  } catch (e) { /* ignore */ }
})();
