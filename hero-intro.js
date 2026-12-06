/* Home hero with anime.js v4: count-up of the live satellite totals (opening 8 keeps its own title entrance in ms-hero.js). */

import { animate } from 'https://cdn.jsdelivr.net/npm/animejs@4.5.0/+esm';
const motion = matchMedia('(prefers-reduced-motion: no-preference)').matches;

/* ---- satellite count: a mirror of po-hero's label, so its own updates never fight the count-up ---- */
const lab = document.getElementById('t-real-count');
let counted = false;
if (lab) {
  const mir = document.createElement('span'); mir.className = 'sky-count'; mir.setAttribute('aria-hidden', 'true');
  lab.after(mir); lab.classList.add('sky-sr');
  const RE = /((?<=GPS |IGSO )\d+|\d+(?=\s*顆))/;
  const sync = () => {
    const txt = lab.textContent;
    const parts = txt.split(RE);
    mir.replaceChildren(...parts.map((s, i) => { if (i % 2) { const b = document.createElement('b'); b.dataset.n = s; b.textContent = s; return b; } return document.createTextNode(s); }));
    if (!counted && RE.test(txt) && motion) {
      counted = true;
      const bs = [...mir.querySelectorAll('b')], o = { p: 0 };
      bs.forEach(b => b.textContent = '0');
      animate(o, { p: 1, duration: 1800, delay: 300, ease: 'outCubic', onUpdate: () => bs.forEach(b => b.textContent = Math.round(+b.dataset.n * o.p)) });
    } else if (RE.test(txt)) counted = true;
  };
  sync();
  let seen = lab.textContent;
  new MutationObserver(() => { if (lab.textContent === seen) return; seen = lab.textContent; sync(); })
    .observe(lab, { childList: true, characterData: true, subtree: true });
}
