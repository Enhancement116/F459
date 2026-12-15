/* Load <model-viewer> (~0.9 MB) only when a model is about to scroll into view, or once the page is idle on wider screens. */
(() => {
  const SRC = 'https://cdn.jsdelivr.net/npm/@google/model-viewer@4.0.0/dist/model-viewer.min.js';
  let done = false;
  const load = () => {
    if (done) return; done = true;
    const s = document.createElement('script'); s.type = 'module'; s.src = SRC; document.head.appendChild(s);
  };
  const start = () => {
    const els = document.querySelectorAll('model-viewer');
    if (!els.length) return;
    if (!('IntersectionObserver' in window)) { load(); return; }
    const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { io.disconnect(); load(); } }, { rootMargin: '900px 0px' });
    els.forEach(e => io.observe(e));
    if (matchMedia('(min-width:761px)').matches) {
      const idle = () => ('requestIdleCallback' in window ? requestIdleCallback(load, { timeout: 5000 }) : load());
      if (document.readyState === 'complete') setTimeout(idle, 2500); else addEventListener('load', () => setTimeout(idle, 2500), { once: true });
    }
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true }); else start();
})();
