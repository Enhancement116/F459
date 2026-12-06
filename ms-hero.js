// Opening variants 5–7 (see ms-hero.css). Runs before landing.js so the parts it adds are translated
// and the preview switcher is wired by landing.js's own setHero.
(() => {
  const hero = document.querySelector('.sc-hero');
  if (!hero) return;
  const pin = hero.querySelector('.pin'), copy = hero.querySelector('.hero-copy'), ht = hero.querySelector('.ht');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const el = (tag, cls, html) => { const n = document.createElement(tag); if (cls) n.className = cls; if (html != null) n.innerHTML = html; return n; };
  const bi = (n, zh, en) => { n.dataset.zh = zh; n.dataset.en = en; n.innerHTML = zh; return n; };

  // Where the secondary CTA scrolls to: the first chapter.
  const next = document.querySelector('.sc-every');
  if (next && !next.id) next.id = 'everywhere';

  // ---- Parts the variants switch on.
  const cta = el('div', 'ms-cta');
  const a1 = el('a', 'ms-btn ms-btn--solid'); a1.href = './project/';
  a1.append(bi(el('span'), '看它如何運作', 'See how it works'), el('b', null, '→'));
  a1.lastChild.setAttribute('aria-hidden', 'true');
  const a2 = bi(el('a', 'ms-btn ms-btn--glass ms-glass'), '為什麼需要 GeoTrust', 'Why GeoTrust'); a2.href = '#everywhere';
  cta.append(a1, a2);

  const chips = el('ul', 'ms-chips');
  [['#ff9f7a', 'GPS L1 C/A', 'GPS L1 C/A'], ['#70e3ed', '北斗 B1I', 'BeiDou B1I'], ['#f6c775', '可控', 'Controlled'], ['#bd9aff', '可重播', 'Repeatable']].forEach(([c, zh, en]) => {
    const li = el('li', 'ms-glass'); li.style.setProperty('--c', c);
    li.append(el('i'), bi(el('span'), zh, en)); chips.append(li);
  });
  // One wrapper for chips + buttons: invisible (display:contents) except in 8, where it becomes a glass bar.
  const hud = el('div', 'ms-hud'); hud.append(chips, cta);
  copy.append(hud);

  const ghost = el('p', 'ms-ghost', 'SKY'); ghost.setAttribute('aria-hidden', 'true');
  const tl = bi(el('p', 'ms-corner ms-corner--tl'), '<i>01</i>N 22.758° · E 120.338° · 亞洲・高雄', '<i>01</i>N 22.758° · E 120.338° · Asia · Kaohsiung');
  const tr = el('p', 'ms-corner ms-corner--tr'); tr.innerHTML = '<i>02</i><span class="ms-clock">GPST —</span>';
  const bl = bi(el('p', 'ms-corner ms-corner--bl'), '<i>03</i>L1 1575.42 MHz · B1I 1561.098 MHz', '<i>03</i>L1 1575.42 MHz · B1I 1561.098 MHz');
  [ghost, tl, tr, bl].forEach(n => n.setAttribute('aria-hidden', 'true'));
  pin.prepend(ghost); pin.append(tl, tr, bl);

  // GPS time runs 18 s ahead of UTC (leap seconds since 1980).
  const clock = tr.querySelector('.ms-clock');
  const tick = () => {
    if (['6', '8'].includes(hero.dataset.hero)) clock.textContent = 'GPST ' + new Date(Date.now() + 18000).toISOString().slice(0, 19).replace('T', ' ');
  };
  setInterval(tick, 1000);

  // ---- Entrances, replayed whenever the variant (or language) changes.
  // What the "noise" spells while a line decodes: who made it, weighted F459 4 : NKUST 3 : CCE 2.
  const TOKENS = [['F459', 4], ['NKUST', 3], ['CCE', 2]];
  const TOKEN_SUM = TOKENS.reduce((s, [, w]) => s + w, 0);
  const pickToken = () => { let r = Math.random() * TOKEN_SUM; for (const [t, w] of TOKENS) { if ((r -= w) < 0) return t; } return TOKENS[0][0]; };
  // Full-width forms for CJK lines, so each letter takes the same 1em as the character it stands in for.
  const wide = s => s.replace(/[!-~]/g, c => String.fromCharCode(c.charCodeAt(0) + 0xfee0)).replace(/ /g, '　');
  // A random run of names, weighted, never the same name twice in a row.
  const sequence = n => { const out = []; while (out.length < n) { const t = pickToken(); if (t !== out[out.length - 1]) out.push(t); } return out; };
  let timers = [];
  const stop = () => { timers.forEach(clearTimeout); timers = []; };
  const later = (fn, ms) => timers.push(setTimeout(fn, ms));

  // Decode a line as whole words: the line flashes complete lab names one after another, then shows its real text.
  // A name is never cut; `onFinal` runs as the real text lands (8 uses it for the scan-line wipe).
  const decode = (node, { delay = 0, steps = 4, every = 100, onFinal, write = (n, t) => { n.textContent = t; } } = {}) => {
    const text = node.textContent; if (!text.trim()) return delay;
    const cjk = [...text].some(c => c.charCodeAt(0) > 0x2e80);
    const prefix = (text.match(/^>\s*/) || [''])[0]; // keep the prompt of a command line
    const words = sequence(steps).map(t => prefix + (cjk ? wide(t) : t));
    node.textContent = words[0];
    words.slice(1).forEach((w, i) => later(() => { node.textContent = w; }, delay + (i + 1) * every));
    const end = delay + steps * every;
    later(() => { write(node, text); onFinal && onFinal(); }, end);
    return end;
  };

  // Split a line into blur-in pieces: words for Latin text, characters for CJK.
  const split = node => {
    const text = node.textContent;
    const parts = /\s/.test(text.trim()) ? text.split(/(\s+)/) : [...text];
    node.textContent = '';
    let i = 0;
    parts.forEach(p => {
      if (/^\s+$/.test(p)) { node.append(p); return; }
      const s = el('span', 'ms-ch'); s.textContent = p; s.style.setProperty('--i', i++); node.append(s);
    });
    return i;
  };

  // ---- 8 has two layouts, chosen by the screen's shape (taller than 1.15 : 1 is portrait).
  //   landscape · one-line title whose middle is the screen's middle, stack on the left, bar under the text;
  //   portrait  · centred: the title written vertically as one column in the middle, the platform line and the
  //               description centred under it, the Earth centred below, the bar pinned to the bottom.
  const PORTRAIT = 1.15;
  const portrait = () => hero.dataset.hero === '8' && innerHeight / innerWidth > PORTRAIT;
  const setOrient = () => {
    const o = portrait() ? 'portrait' : 'landscape';
    hero.dataset.orient = o;
    if (o === 'portrait' && hud.parentNode !== pin) pin.append(hud);
    if (o === 'landscape' && hud.parentNode !== copy) copy.append(hud);
    if (o === 'landscape') hud.style.removeProperty('bottom');
    return o;
  };
  // Both layouts write the title as plain text (portrait sets it vertically in CSS).
  const writeTitle = (node, t) => { node.textContent = t; };
  let titleLanded = true; // false while the title is flashing names

  // Find the largest scale at which everything fits its layout: the title keeps its line count, nothing is wider
  // than the screen, the text stays below the header and corner labels, and nothing touches the satellite legend,
  // the preview bar or (portrait) the bottom bar. Children are measured from offsets, not transforms, so running
  // entrances never skew the result; the real lines of the current language are measured, never a flashing name.
  const fit = () => {
    if (hero.dataset.hero !== '8') {
      hero.style.removeProperty('--ms-k'); copy.style.removeProperty('top');
      hero.removeAttribute('data-orient'); if (hud.parentNode !== copy) copy.append(hud); hud.style.removeProperty('bottom');
      return;
    }
    const o = setOrient();
    const vh = innerHeight, gap = Math.max(14, vh * 0.02);
    const header = document.querySelector('header'), corners = [...hero.querySelectorAll('.ms-corner')].filter(n => n.offsetParent);
    const topLimit = Math.max(header ? header.getBoundingClientRect().bottom : 0, ...corners.map(n => n.getBoundingClientRect().bottom)) + gap;
    const cap = hero.querySelector('.rig-cap'), capH = cap && getComputedStyle(cap).display !== 'none' ? cap.getBoundingClientRect().height + gap : 0;
    const obstacles = [hero.querySelector('.rig-cap'), document.querySelector('.hero-switch')]
      .filter(n => n && getComputedStyle(n).display !== 'none')
      .map(n => n.getBoundingClientRect()).filter(r => r.width && r.height);
    const tb = ht.querySelector('.t-b'), ts = ht.querySelector('.t-s');
    const parts = [ts, tb, ht.querySelector('.t-m'), copy.querySelector('.hero-sub'), hud.parentNode === copy ? hud : null].filter(Boolean);
    const pinTop = pin.getBoundingClientRect().top;
    const boxes = () => { const c = copy.getBoundingClientRect();
      return parts.filter(p => p.offsetWidth).map(p => ({ l: c.left + p.offsetLeft, t: c.top + p.offsetTop, r: c.left + p.offsetLeft + p.offsetWidth, b: c.top + p.offsetTop + p.offsetHeight })); };
    const touch = (b, ob) => b.l < ob.right + gap && b.r > ob.left - gap && b.t < ob.bottom + gap && b.b > ob.top - gap;
    const hits = bs => obstacles.some(ob => bs.some(b => touch(b, ob)));

    const shown = [ts.textContent, tb.innerHTML];
    hero.classList.add('ms-measure');
    if (finals.lang === root.lang) { ts.textContent = finals.s; writeTitle(tb, finals.b); }

    const tryK = k => {
      hero.style.setProperty('--ms-k', k.toFixed(4));
      const fs = parseFloat(getComputedStyle(tb).fontSize);
      const fitsLines = o === 'landscape'
        ? tb.offsetHeight <= fs * 1.3 && tb.offsetWidth <= copy.clientWidth + 1   // one line
        : tb.offsetWidth <= fs * 1.4;                                            // one vertical column
      // Every line inside the block's width (the block's own scrollWidth also counts passing light sweeps from fx.js).
      const inside = bs => { const c = copy.getBoundingClientRect(); return bs.every(b => b.r <= c.right + 1 && b.l >= c.left - 1); };
      if (o === 'landscape') {
        // The whole block (prompt line to the button bar) sits centred in the space under the header.
        const vis = parts.filter(p => p.offsetWidth);
        const bt = Math.min(...vis.map(p => p.offsetTop)), bb = Math.max(...vis.map(p => p.offsetTop + p.offsetHeight));
        copy.style.top = ((topLimit + vh - gap) / 2 - (bt + bb) / 2) + 'px';
        const bs = boxes();
        // The satellite caption's text arrives later and only grows sideways, so landscape reserves its full height
        // along the bottom instead of dodging its current width: the title keeps one size from the decode onwards.
        return fitsLines && inside(bs) && Math.min(...bs.map(b => b.t)) >= topLimit + pinTop && Math.max(...bs.map(b => b.b)) <= vh + pinTop - gap - capH;
      }
      // Portrait: the bar from the bottom, lifted over whatever sits along the bottom edge; the text from the top.
      copy.style.top = topLimit + 'px';
      let bottom = gap; hud.style.bottom = bottom + 'px';
      const hudBox = () => { const l = hud.offsetLeft, b = vh - bottom + pinTop; return { l, r: l + hud.offsetWidth, t: b - hud.offsetHeight, b }; };
      for (let i = 0; i < obstacles.length; i++) {
        const ob = obstacles.find(x => touch(hudBox(), x));
        if (!ob) break;
        bottom = Math.max(bottom, vh - ob.top + gap); hud.style.bottom = bottom + 'px';
      }
      const hb = hudBox(), bs = boxes();
      // Balance: the title must not crowd the sky; it takes at most half the height.
      const calm = tb.offsetHeight <= vh * 0.5;
      // No two parts of the text may touch each other either.
      const apart = bs.every((x, i) => bs.every((y, j) => j <= i || x.r <= y.l || y.r <= x.l || x.b <= y.t || y.b <= x.t));
      return calm && apart && fitsLines && inside(bs) && !hits(bs) && !hits([hb]) && Math.max(...bs.map(b => b.b)) <= hb.t - gap * 2 + 1
        && Math.min(...bs.map(b => b.t)) >= topLimit + pinTop - 1 && hb.t >= topLimit + pinTop; // 1px: layout rounds positions
    };
    let lo = 0.1, hi = 2.4;
    for (let i = 0; i < 16; i++) { const mid = (lo + hi) / 2; if (tryK(mid)) lo = mid; else hi = mid; }
    tryK(lo);
    hero.classList.remove('ms-measure');
    ts.textContent = shown[0];
    if (titleLanded && finals.lang === root.lang) writeTitle(tb, finals.b); else tb.innerHTML = shown[1];
  };
  // The real lines of the variant on screen, recorded by play() before any flashing starts.
  const root = document.documentElement;
  let finals = {};
  let fitTimer = 0;
  addEventListener('resize', () => { clearTimeout(fitTimer); fitTimer = setTimeout(fit, 120); });
  document.fonts && document.fonts.ready.then(fit);
  // The legend's text arrives with the ephemeris, after the first fit; refit when it (or the preview bar) changes size.
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => { clearTimeout(fitTimer); fitTimer = setTimeout(fit, 60); });
    [hero.querySelector('.rig-cap'), document.querySelector('.hero-switch')].forEach(n => n && ro.observe(n));
  }

  const play = () => {
    stop();
    hero.classList.remove('ms-play', 'ms-play6', 'ms-play7', 'ms-play8');
    ht.querySelector('.t-b')?.classList.remove('ms-reveal');
    hero.querySelectorAll('.ms-rise').forEach(n => n.classList.remove('ms-rise'));
    const v = hero.dataset.hero;
    finals = { lang: root.lang, s: ht.querySelector('.t-s').textContent, b: ht.querySelector('.t-b').textContent };
    titleLanded = true;
    tick();
    fit();
    if (reduce || !['5', '6', '7', '8'].includes(v)) return;
    void hero.offsetWidth; // restart the CSS animations
    const tb = ht.querySelector('.t-b');
    if (v === '5') {
      const n = split(tb);
      const after = 150 + n * 90 + 200;
      [[ht.querySelector('.t-s'), 0], [ht.querySelector('.t-m'), after], [copy.querySelector('.hero-sub'), after + 150], [cta, after + 300]].forEach(([node, d]) => {
        if (!node) return; node.classList.add('ms-rise'); node.style.setProperty('--d', d + 'ms');
      });
      hero.classList.add('ms-play');
    } else if (v === '6') {
      hero.classList.add('ms-play6');
    } else if (v === '8') {
      // Fusion: both lines flash whole lab names, then the title is wiped in behind a scan line and the rest rises.
      const WIPE = 450;
      hero.classList.add('ms-play', 'ms-play8');
      decode(ht.querySelector('.t-s'), { delay: 0, steps: 3, every: 110 });
      titleLanded = false;
      const land = decode(tb, { delay: 0, steps: 4, every: 120, write: writeTitle,
        onFinal: () => { titleLanded = true; void tb.offsetWidth; tb.classList.add('ms-reveal'); } });
      const done = land + WIPE;
      [[ht.querySelector('.t-m'), done - 200], [copy.querySelector('.hero-sub'), done - 50], [hud, done + 100]].forEach(([node, d]) => {
        if (!node) return; node.classList.add('ms-rise'); node.style.setProperty('--d', d + 'ms');
      });
      hero.style.setProperty('--ms-wipe', WIPE + 'ms');
      later(fit, done + 900);
    } else {
      hero.classList.add('ms-play7');
      decode(ht.querySelector('.t-s'), { delay: 0, steps: 3, every: 110 });
      decode(tb, { delay: 0, steps: 4, every: 120 });
    }
  };
  // landing.js sets data-hero first and then the words, all in one go; the observer runs after both.
  new MutationObserver(play).observe(hero, { attributes: true, attributeFilter: ['data-hero'] });
})();
