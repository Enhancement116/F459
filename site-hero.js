/* Subpage hero title: play the home page's scan-wipe once the fonts are in (skipped under reduced motion). */
(function () {
  var h = document.querySelector(':is(.po-hero-copy,.tk-hero-top,.tq-hero,.dv-head>div)>h1');
  if (!h || !matchMedia('(prefers-reduced-motion: no-preference)').matches) return;
  var go = function () { h.classList.add('sh-reveal'); };
  (document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve()).then(go, go);
})();

/* Chapter step bar (.pcn-bar): tucks away while reading down the page, comes back on the first scroll up. */
(function () {
  var bar = document.querySelector('.pcn-bar');
  if (!bar) return;
  var root = document.documentElement, last = scrollY, down = 0, up = 0, tick = false;
  function set(hide) { if (hide && bar.contains(document.activeElement)) return; root.classList.toggle('pcn-tuck', hide); }
  function run() {
    tick = false;
    var y = scrollY, d = y - last; last = y;
    if (y < 200) { down = up = 0; set(false); return; }
    if (d > 0) { down += d; up = 0; if (down > 120) set(true); }
    else if (d < 0) { up -= d; down = 0; if (up > 40) set(false); }
  }
  addEventListener('scroll', function () { if (!tick) { tick = true; requestAnimationFrame(run); } }, { passive: true });
  bar.addEventListener('focusin', function () { set(false); });
})();
