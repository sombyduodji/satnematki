"use strict";
// Small phones lying sideways. Below 700 px of width the styles use the upright layout, where the list and the question push the
// game down and its buttons end up below the screen. So such a phone lays the page out 700 px wide and shrinks it to fit, and
// gets the wide layout with everything in its place. Upright, the page has the phone's own width again. In fullscreen Chrome on
// Android doesn't shrink the page, so the round's own styles allow for the small width as well (style.css, WIDE_LAYOUT in world.js).
(function () {
  const WIDE = 700; // where the wide layout begins, in style.css, menu.css, menu-soft.css and world.js
  const LAID_OUT = WIDE + 1; // a pixel to spare: some phones round 700 down to 699.99, and neither the wide nor the upright styles hold there
  const NARROWEST = 500; // half a screen beside another app: shrunk to that, nothing could be read
  const meta = document.querySelector("meta[name=viewport]");
  if (!meta || !matchMedia("(pointer: coarse)").matches) return;
  const usual = meta.content;
  let shrunk = false;
  // How the phone is held, not the window's shape: an upright phone's window is wide too while its keyboard is up.
  const sideways = () => screen.orientation?.type?.startsWith("landscape") ?? Math.abs(window.orientation ?? 0) === 90;
  function fit() {
    // While shrunk, the window's width reads about 700, so it stays that way until the phone is turned upright.
    const small = window.innerWidth > window.innerHeight && window.innerWidth >= NARROWEST && window.innerWidth < WIDE;
    const wanted = sideways() && (shrunk || small);
    if (wanted === shrunk) return;
    shrunk = wanted;
    meta.content = shrunk ? `width=${LAID_OUT}` : usual;
  }
  fit();
  window.addEventListener("resize", fit);
  screen.orientation?.addEventListener?.("change", fit);
})();
