// Header groups: 專案 ▾ and 實驗室 ▾ open a small menu of their pages. A click (or tap) toggles one, hovering opens it
// on a computer (in CSS), and a click elsewhere, Escape or scrolling the page closes it.
(() => {
  const nav = document.getElementById('site-nav');
  if (!nav) return;
  const groups = [...nav.querySelectorAll('.nav-group')];
  const set = (g, open) => {
    g.classList.toggle('is-open', open);
    g.querySelector('.nav-group-btn').setAttribute('aria-expanded', String(open));
  };
  const closeAll = except => groups.forEach(g => { if (g !== except) set(g, false); });
  groups.forEach(g => {
    const btn = g.querySelector('.nav-group-btn');
    btn.addEventListener('click', e => {
      e.stopPropagation();
      const open = !g.classList.contains('is-open');
      closeAll(g);
      set(g, open);
    });
    // Leaving a hovered group with the mouse also forgets a click-opened state, so two menus never stay up.
    g.addEventListener('mouseleave', () => { if (matchMedia('(hover: hover)').matches) set(g, false); });
  });
  document.addEventListener('click', e => { if (!e.target.closest('.nav-group')) closeAll(); });
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    const open = groups.find(g => g.classList.contains('is-open'));
    if (open) { set(open, false); open.querySelector('.nav-group-btn').focus(); }
  });
  nav.addEventListener('focusout', e => {
    const g = e.target.closest('.nav-group');
    if (g && !g.contains(e.relatedTarget)) set(g, false);
  });
  addEventListener('scroll', () => closeAll(), { passive: true });
})();
