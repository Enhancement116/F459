// 延伸應用 page: the two live pictures (a drone forced down on its own route by a fake no-fly zone, and the real sky over NKUST for teaching).
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const en = () => document.documentElement.lang === 'en';
  const L = (zh, e) => (en() ? e : zh);
  const MINT = '#8affdd', AMBER = '#f6c775', INK = '#eef6ff', DIM = '#7f93ab';

  // A canvas that follows its box size and the screen's pixel density, and only runs while on screen.
  // base: the width the drawing was designed for; wider canvases draw the same picture scaled up (up to 1.7×),
  // so a big screen gets bigger text and figures instead of more empty space.
  function stage(canvas, draw, base) {
    const ctx = canvas.getContext('2d');
    let w = 0, h = 0, on = false, t0 = performance.now(), raf = 0;
    const fit = () => {
      const r = canvas.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, 2);
      canvas.width = Math.round(r.width * d); canvas.height = Math.round(r.height * d);
      const k = base ? Math.max(1, Math.min(1.7, r.width / base)) : 1;
      w = r.width / k; h = r.height / k;
      ctx.setTransform(d * k, 0, 0, d * k, 0, 0);
      if (!on || reduce) draw(ctx, w, h, reduce ? 7.5 : (performance.now() - t0) / 1000);
    };
    const loop = now => { draw(ctx, w, h, (now - t0) / 1000); if (on) raf = requestAnimationFrame(loop); };
    new ResizeObserver(fit).observe(canvas);
    if (!reduce) new IntersectionObserver(es => {
      const v = es[0].isIntersecting;
      if (v && !on) { on = true; raf = requestAnimationFrame(loop); } else if (!v) { on = false; cancelAnimationFrame(raf); }
    }, { threshold: 0.05 }).observe(canvas);
    fit();
  }
  const font = (px, bold) => `${bold ? 700 : 500} ${px}px "Noto Sans TC", system-ui, sans-serif`;
  const pill = (ctx, x, y, text, color, px = 12) => {
    ctx.font = font(px, true); const tw = ctx.measureText(text).width, ph = px + 10;
    ctx.fillStyle = color + '22'; ctx.strokeStyle = color + '99'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.roundRect(x, y, tw + 18, ph, ph / 2); ctx.fill(); ctx.stroke();
    ctx.fillStyle = color; ctx.textBaseline = 'middle'; ctx.fillText(text, x + 9, y + ph / 2 + 0.5);
    return tw + 18;
  };

  // ---------- 1. Drone: the planned route, where the drone really is, and where the fake signal says it is
  const route = [[0.08, 0.50], [0.28, 0.46], [0.44, 0.54], [0.60, 0.42], [0.74, 0.38], [0.86, 0.32]];
  const seg = route.slice(1).map((p, i) => Math.hypot(p[0] - route[i][0], p[1] - route[i][1]));
  const total = seg.reduce((a, b) => a + b, 0);
  const along = f => { // point and heading at fraction f of the route
    let d = f * total;
    for (let i = 0; i < seg.length; i++) {
      if (d <= seg[i] || i === seg.length - 1) {
        const a = route[i], b = route[i + 1], k = Math.min(d / seg[i], 1);
        return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, Math.atan2(b[1] - a[1], b[0] - a[0])];
      }
      d -= seg[i];
    }
  };
  const blocks = Array.from({ length: 34 }, (_, i) => { const r = Math.sin(i * 91.7) * 43758.5; const q = r - Math.floor(r); return [((i * 0.137) % 1), ((i * 0.293 + q * 0.2) % 1), 0.03 + q * 0.05, 0.02 + ((q * 7) % 1) * 0.04]; });
  // Timeline (s): flies the planned route → the fake signal puts its position inside a no-fly zone → the flight
  // controller believes it is there and forces a landing on the spot, still on its route: the mission just stops.
  const CYCLE = 15, SPOOF = 5, NOFLY = 5, LAND = 6.2, DOWN = 9.8, ROUTE_M = 1200;
  const RED = '#ff6b6b';
  const ZONE = [0.47, 0.27, 0.13]; // no-fly zone: centre x, y (fractions) and radius (fraction of height)
  const realAt = tt => { // real position at time tt: always on the route, and it stops once the landing begins
    const ff = Math.min(Math.min(tt, LAND) / (CYCLE - 2), 1), [ax, ay, ah] = along(ff);
    return [ax, ay, ah, ff];
  };
  function drawDrone(ctx, w, h, t) {
    const T = t % CYCLE;
    ctx.clearRect(0, 0, w, h);
    // map: grid, city blocks, a river
    ctx.fillStyle = '#06101c'; ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = '#ffffff0d'; ctx.lineWidth = 1;
    for (let x = 0; x < w; x += 28) { ctx.beginPath(); ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, h); ctx.stroke(); }
    for (let y = 0; y < h; y += 28) { ctx.beginPath(); ctx.moveTo(0, y + 0.5); ctx.lineTo(w, y + 0.5); ctx.stroke(); }
    ctx.fillStyle = '#ffffff0a'; blocks.forEach(([x, y, bw, bh]) => ctx.fillRect(x * w, y * h, bw * w, bh * h));
    ctx.strokeStyle = '#3b82f633'; ctx.lineWidth = 14; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(0, h * 0.30); ctx.bezierCurveTo(w * 0.3, h * 0.18, w * 0.5, h * 0.98, w, h * 0.86); ctx.stroke();
    // no-fly zone (hatched red circle)
    const narrow = w < 440, zone = narrow ? [ZONE[0] + 0.03, ZONE[1] + 0.04, 0.105] : ZONE;
    const zx = zone[0] * w, zy = zone[1] * h, zr = zone[2] * h, hot = T >= NOFLY && T < DOWN + 2;
    ctx.save(); ctx.beginPath(); ctx.arc(zx, zy, zr, 0, 7); ctx.clip();
    ctx.fillStyle = hot ? RED + '33' : RED + '14'; ctx.fillRect(zx - zr, zy - zr, zr * 2, zr * 2);
    ctx.strokeStyle = RED + (hot ? '66' : '33'); ctx.lineWidth = 1.5;
    for (let k = -zr * 2; k < zr * 2; k += 9) { ctx.beginPath(); ctx.moveTo(zx + k, zy - zr); ctx.lineTo(zx + k + zr * 2, zy + zr); ctx.stroke(); }
    ctx.restore();
    ctx.strokeStyle = RED + (hot ? 'ee' : '88'); ctx.lineWidth = hot ? 2.5 : 1.5; ctx.setLineDash([6, 4]);
    ctx.beginPath(); ctx.arc(zx, zy, zr, 0, 7); ctx.stroke(); ctx.setLineDash([]);
    ctx.font = font(12, true); ctx.fillStyle = RED; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(L('禁飛區', 'No-fly zone'), zx, zy + zr + 12); ctx.textAlign = 'left';
    // planned route
    ctx.setLineDash([7, 7]); ctx.lineDashOffset = -t * 18; ctx.strokeStyle = MINT + 'aa'; ctx.lineWidth = 2;
    ctx.beginPath(); route.forEach((p, i) => { const x = p[0] * w, y = p[1] * h; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); ctx.stroke(); ctx.setLineDash([]);
    [[route[0], L('起點', 'Start')], [route[route.length - 1], L('終點', 'Goal')]].forEach(([p, s]) => {
      const x = p[0] * w, y = p[1] * h; ctx.fillStyle = MINT; ctx.beginPath(); ctx.arc(x, y, 5, 0, 7); ctx.fill();
      ctx.font = font(13, true); ctx.fillStyle = INK; ctx.textBaseline = 'alphabetic';
      const tw = ctx.measureText(s).width; ctx.fillText(s, x + 9 + tw > w - 8 ? x - 9 - tw : x + 9, y + 20);
    });
    // real path so far
    ctx.strokeStyle = INK + 'cc'; ctx.lineWidth = 2.5; ctx.beginPath();
    for (let s = 0; s <= 70; s++) { const [X, Y] = realAt((Math.min(T, LAND) * s) / 70); s ? ctx.lineTo(X * w, Y * h) : ctx.moveTo(X * w, Y * h); }
    ctx.stroke();
    const [rx, ry, hd, done] = realAt(T);
    // where the device believes it is: on the route, then pushed into the no-fly zone
    const [bx0, by0] = along(Math.min(Math.min(T, NOFLY) / (CYCLE - 2), 1));
    const jk = Math.min(Math.max((T - NOFLY) / 0.9, 0), 1), je = jk * jk * (3 - 2 * jk);
    const bx = bx0 + (zone[0] + 0.02 - bx0) * je, by = by0 + (zone[1] + 0.01 - by0) * je;
    const pull = Math.max(0, T - SPOOF);
    if (pull > 0) {
      ctx.setLineDash([3, 4]); ctx.strokeStyle = (T >= NOFLY ? RED : AMBER) + 'cc'; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(bx * w, by * h); ctx.lineTo(rx * w, ry * h); ctx.stroke(); ctx.setLineDash([]);
    }
    const pulse = 0.5 + 0.5 * Math.sin(t * 6), gc = T >= NOFLY ? RED : AMBER;
    ctx.strokeStyle = gc; ctx.lineWidth = 2; ctx.globalAlpha = pull > 0 ? 0.6 + 0.4 * pulse : 0;
    ctx.beginPath(); ctx.arc(bx * w, by * h, 9 + pulse * 4, 0, 7); ctx.stroke(); ctx.globalAlpha = 1;
    // the drone, seen from above: it shrinks and its rotors slow as it comes down
    const dk = Math.min(Math.max((T - LAND) / (DOWN - LAND), 0), 1), alt = Math.round(120 * (1 - dk));
    const X = rx * w, Y = ry * h, sc = 1 - dk * 0.45, spin = T < DOWN ? t * 40 * (1 - dk * 0.6) : 0;
    if (dk > 0) { // shadow on the ground, closing in as it lands
      ctx.fillStyle = '#000000aa'; ctx.beginPath(); ctx.ellipse(X + 18 * (1 - dk), Y + 22 * (1 - dk), 13 * sc, 7 * sc, 0, 0, 7); ctx.fill();
    }
    ctx.save(); ctx.translate(X, Y); ctx.rotate(hd + Math.PI / 4); ctx.scale(sc, sc);
    const body = T >= DOWN ? RED : INK;
    ctx.shadowColor = T >= NOFLY ? RED : MINT; ctx.shadowBlur = 16; ctx.strokeStyle = body; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.moveTo(-11, -11); ctx.lineTo(11, 11); ctx.moveTo(11, -11); ctx.lineTo(-11, 11); ctx.stroke(); ctx.shadowBlur = 0;
    [[-11, -11], [11, 11], [11, -11], [-11, 11]].forEach(([px, py], i) => {
      ctx.strokeStyle = MINT + '88'; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.arc(px, py, 6.5, 0, 7); ctx.stroke();
      ctx.save(); ctx.translate(px, py); ctx.rotate(spin * (i % 2 ? 1 : -1)); ctx.strokeStyle = MINT; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(-6, 0); ctx.lineTo(6, 0); ctx.stroke(); ctx.restore();
    });
    ctx.fillStyle = body; ctx.beginPath(); ctx.roundRect(-5, -5, 10, 10, 3); ctx.fill();
    ctx.restore();
    if (T >= DOWN) { // landing spot
      const m = Math.round((1 - done) * ROUTE_M / 10) * 10, a = Math.min((T - DOWN) / 0.6, 1);
      ctx.globalAlpha = a; ctx.strokeStyle = RED; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(X, Y, 20 + 3 * pulse, 0, 7); ctx.stroke();
      ctx.font = font(13, true); ctx.fillStyle = RED; ctx.textBaseline = 'middle';
      const lab = L(`迫降 · 距終點 ${m} m`, `Forced down · ${m} m short`), lw = ctx.measureText(lab).width;
      ctx.fillText(lab, X + 28 + lw > w - 10 ? X - 28 - lw : X + 28, Y); ctx.globalAlpha = 1;
    }
    // status, clock and altitude
    ctx.textBaseline = 'alphabetic';
    const st = T < SPOOF ? [L('正常航行', 'On route'), MINT]
      : T < LAND ? [L('誤判位於禁飛區', 'Thinks it is in a no-fly zone'), RED] : T < DOWN ? [L('強制降落中', 'Forced landing'), RED] : [L('已迫降', 'Forced down'), RED];
    const w1 = pill(ctx, 14, 14, `T+${T.toFixed(1)} s`, INK, 13);
    pill(ctx, narrow ? 14 : 14 + w1 + 8, narrow ? 78 : 14, L(`高度 ${alt} m`, `Alt ${alt} m`), alt < 120 ? RED : INK, 13);
    pill(ctx, 14, 46, st[0], st[1], 13);
    // event log: what happened, in order
    const log = [[SPOOF, L('假訊號介入：位置被放進禁飛區', 'Fake signal: position placed in a no-fly zone'), RED],
      [LAND, L('飛控誤判，觸發強制降落', 'Flight controller is fooled; forced landing'), RED],
      [DOWN, L('在航線上降落，任務中斷', 'Lands on its route; mission stopped'), RED]].filter(e => T >= e[0]).slice(narrow ? -1 : 0); // a phone shows only the latest
    const fs = narrow ? 14 : w > 560 ? 17 : 15, rh = Math.round(fs * 1.6), tx = 26 + Math.round(fs * 2.6);
    ctx.font = font(fs, true);
    if (log.length) { // lower left, on its own panel, above the legend
      const lw = Math.min(w - 16, Math.max(...log.map(e => ctx.measureText(e[1]).width)) + tx + 12), top = h - 62 - log.length * rh;
      ctx.fillStyle = '#081320ee'; ctx.beginPath(); ctx.roundRect(8, top - 8, lw, log.length * rh + 10, 10); ctx.fill();
    }
    log.forEach(([ts, s, c], i) => {
      const y = h - 62 - (log.length - 1 - i) * rh - 6; ctx.fillStyle = c; ctx.beginPath(); ctx.arc(20, y - fs * 0.35, 4, 0, 7); ctx.fill();
      ctx.font = font(fs); ctx.fillStyle = DIM; ctx.fillText(`${ts.toFixed(1)}s`, 30, y);
      ctx.font = font(fs, true); ctx.fillStyle = INK; ctx.fillText(s, tx, y);
    });
    // satellite signal strength: real ones vary, fake ones are suspiciously equal and strong
    const n = 8, bw = 9, gap = 5, pwid = n * (bw + gap) - gap + 20, bxp = w - pwid - 4, byp = 22, bh = 42;
    ctx.fillStyle = '#0b1726cc'; ctx.beginPath(); ctx.roundRect(bxp - 10, byp - 10, pwid, bh + 32, 10); ctx.fill();
    for (let i = 0; i < n; i++) {
      const real = 0.35 + 0.5 * Math.abs(Math.sin(i * 1.7 + 0.3)) + Math.sin(t * 1.3 + i) * 0.04;
      const v = pull > 0 ? real + (0.92 - real) * Math.min(pull / 1.2, 1) : real;
      ctx.fillStyle = '#ffffff14'; ctx.fillRect(bxp + i * (bw + gap), byp, bw, bh);
      ctx.fillStyle = pull > 0 ? AMBER : MINT; ctx.fillRect(bxp + i * (bw + gap), byp + bh * (1 - v), bw, bh * v);
    }
    ctx.font = font(11); ctx.fillStyle = DIM; ctx.fillText(L('衛星訊號強度 C/N0', 'Signal C/N0'), bxp, byp + bh + 16);
    // legend
    ctx.font = font(13);
    const items = [[MINT, L('規劃航線', 'Planned route'), 'dash'], [INK, L('實際位置', 'Where it really is'), 'line'], [AMBER, L('設備以為的位置', 'Where it thinks it is'), 'ring']];
    const rows = [[]]; let used = 14; // wrap onto a second line when the legend would run into the corner tag
    items.forEach(it => { const iw = 22 + ctx.measureText(it[1]).width + 16; if (used + iw > w - 96 && rows[rows.length - 1].length) { rows.push([]); used = 14; } rows[rows.length - 1].push(it); used += iw; });
    rows.forEach((row, ri) => { const ly = h - 18 - (rows.length - 1 - ri) * 22; let lx = 14; row.forEach(([c, s, k]) => {
      ctx.strokeStyle = c; ctx.lineWidth = 2;
      if (k === 'ring') { ctx.beginPath(); ctx.arc(lx + 8, ly - 4, 5, 0, 7); ctx.stroke(); }
      else { ctx.setLineDash(k === 'dash' ? [4, 3] : []); ctx.beginPath(); ctx.moveTo(lx, ly - 4); ctx.lineTo(lx + 16, ly - 4); ctx.stroke(); ctx.setLineDash([]); }
      ctx.fillStyle = '#c7d5e6'; ctx.fillText(s, lx + 22, ly); lx += 22 + ctx.measureText(s).width + 16;
    }); });
  }

  // ---------- 2. Classroom sky: the real GPS and BeiDou sky over NKUST from the day's broadcast ephemeris, and the
  // same "follow one satellite" example as the technical page, stepped through 時刻 → 軌道 → 傳播 → 波形.
  const D2R = Math.PI / 180, C_LIGHT = 299792458, F_L1 = 1575.42e6;
  const LAT = 22.75843215402263 * D2R, LON = 120.33823886027615 * D2R, RE = 6378137;
  const UP = [Math.cos(LAT) * Math.cos(LON), Math.cos(LAT) * Math.sin(LON), Math.sin(LAT)];
  const EAST = [-Math.sin(LON), Math.cos(LON), 0];
  const NORTH = [-Math.sin(LAT) * Math.cos(LON), -Math.sin(LAT) * Math.sin(LON), Math.cos(LAT)];
  const SITE = UP.map(v => v * RE);
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const look = p => { const d = p.map((v, i) => v - SITE[i]), n = Math.hypot(...d); return { el: Math.asin(dot(d, UP) / n) / D2R, az: Math.atan2(dot(d, EAST), dot(d, NORTH)) / D2R, range: n }; };
  // GPS C/A code (IS-GPS-200 G2 phase taps), the real chips of the followed satellite
  const TAPS = [[2,6],[3,7],[4,8],[5,9],[1,9],[2,10],[1,8],[2,9],[3,10],[2,3],[3,4],[5,6],[6,7],[7,8],[8,9],[9,10],[1,4],[2,5],[3,6],[4,7],[5,8],[6,9],[1,3],[4,6],[5,7],[6,8],[7,9],[8,10],[1,6],[2,7],[3,8],[4,9]];
  const caCode = prn => { const g1 = Array(10).fill(1), g2 = Array(10).fill(1), [a, b] = TAPS[prn - 1], out = [];
    for (let i = 0; i < 1023; i++) { out.push(g1[9] ^ g2[a - 1] ^ g2[b - 1]); const f1 = g1[2] ^ g1[9], f2 = g2[1] ^ g2[2] ^ g2[5] ^ g2[7] ^ g2[8] ^ g2[9]; g1.pop(); g1.unshift(f1); g2.pop(); g2.unshift(f2); }
    return out; };
  const sky = { data: null, t0: 4 * 3600, follow: null, chips: null };
  const satPos = (id, list, t) => { let best = list[0]; for (const r of list) if (Math.abs(t - r[0]) < Math.abs(t - best[0])) best = r;
    return GnssOrbit.position(GnssOrbit.fromRecord(id[0], +id.slice(1), best.slice(1)), t - best[0]); };
  const SIM = 30; // simulated seconds per real second, so the satellites visibly cross the sky
  const simTime = t => sky.data ? GnssOrbit.wrap(sky.data, sky.t0 + t * SIM) : sky.t0 + t * SIM;
  function visible(t) {
    const out = [];
    for (const [id, list] of Object.entries(sky.data.sats)) {
      if (id[0] !== 'G' && id[0] !== 'C') continue;
      const eph = GnssOrbit.fromRecord(id[0], +id.slice(1), list[0].slice(1));
      if (eph.kind === 'GEO') continue; // the platform's BeiDou signal covers MEO and IGSO only
      const p = satPos(id, list, t), l = look(p);
      if (l.el >= 12) out.push({ id, ...l, p, list });
    }
    return out;
  }
  if (window.GnssOrbit) {
    const base = new URL('data/', document.querySelector('script[src*="gnss-orbit.js"]')?.src || location.href).href;
    GnssOrbit.latest(base).then(data => {
      const sp = GnssOrbit.span(data);
      sky.t0 = Math.min(Math.max(4 * 3600, sp.from), sp.to - 1);
      sky.data = data;
      // the technical page's example: the rising GPS satellite closest to 45°
      const now = visible(sky.t0).filter(s => s.id[0] === 'G');
      const rising = now.filter(s => look(satPos(s.id, s.list, sky.t0 + 60)).el > s.el);
      const pick = (rising.length ? rising : now).sort((a, b) => Math.abs(a.el - 45) - Math.abs(b.el - 45))[0];
      if (pick) { sky.follow = pick.id; sky.chips = caCode(+pick.id.slice(1)); }
    }).catch(() => {});
  }
  const STEP = 3.2; // seconds per teaching step
  function drawSky(ctx, w, h, t) {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#06101c'; ctx.fillRect(0, 0, w, h);
    const wide = w > 560, R = Math.min(wide ? h * 0.40 : w * 0.40, wide ? w * 0.21 : h * 0.27);
    const cx = wide ? R + 34 : w / 2, cy = wide ? h / 2 + 4 : R + 30;
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, R); g.addColorStop(0, '#0e2236'); g.addColorStop(1, '#081422');
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.fill();
    ctx.strokeStyle = '#ffffff1f'; ctx.lineWidth = 1;
    [1, 2 / 3, 1 / 3].forEach(k => { ctx.beginPath(); ctx.arc(cx, cy, R * k, 0, 7); ctx.stroke(); });
    ctx.beginPath(); ctx.moveTo(cx - R, cy); ctx.lineTo(cx + R, cy); ctx.moveTo(cx, cy - R); ctx.lineTo(cx, cy + R); ctx.stroke();
    ctx.font = font(12, true); ctx.fillStyle = DIM; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    [['N', 0, -1], ['E', 1, 0], ['S', 0, 1], ['W', -1, 0]].forEach(([s, x, y]) => ctx.fillText(s, cx + x * (R + 13), cy + y * (R + 13)));
    ctx.font = font(10); ctx.fillText('30°', cx + 12, cy - R * 2 / 3 + 8); ctx.fillText('60°', cx + 12, cy - R / 3 + 8);
    const xy = s => { const r = R * (1 - s.el / 90), a = s.az * D2R; return [cx + Math.sin(a) * r, cy - Math.cos(a) * r]; };
    if (!sky.data) {
      ctx.font = font(14); ctx.fillStyle = DIM; ctx.fillText(L('載入今日星曆中…', 'Loading today’s ephemeris…'), cx, cy);
      ctx.textAlign = 'left'; return;
    }
    const tm = simTime(t), sats = visible(tm), step = Math.floor(t / STEP) % 4, sk = (t % STEP) / STEP;
    const F = sats.find(s => s.id === sky.follow) || null;
    // every satellite in view, each sending its signal down
    sats.forEach((s, i) => {
      const [x, y] = xy(s), c = s.id[0] === 'G' ? MINT : AMBER, me = F && s.id === F.id;
      ctx.strokeStyle = c + (me ? '66' : '22'); ctx.lineWidth = me ? 1.5 : 1; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(cx, cy); ctx.stroke();
      if (!me) for (let k = 0; k < 2; k++) { const q = (t * 0.45 + i * 0.17 + k / 2) % 1; ctx.fillStyle = c; ctx.globalAlpha = 0.9 - q * 0.6; ctx.beginPath(); ctx.arc(x + (cx - x) * q, y + (cy - y) * q, 1.6, 0, 7); ctx.fill(); }
      ctx.globalAlpha = me ? 1 : 0.85; ctx.shadowColor = c; ctx.shadowBlur = me ? 14 : 8; ctx.fillStyle = c;
      ctx.beginPath(); ctx.arc(x, y, me ? 6 : 4, 0, 7); ctx.fill(); ctx.shadowBlur = 0; ctx.globalAlpha = 1;
      ctx.font = font(me ? 12 : 10, true); ctx.fillStyle = me ? INK : '#c7d5e6'; ctx.fillText(s.id, x, y - (me ? 14 : 11));
    });
    // the followed satellite: what this step is about, drawn on the sky
    if (F) {
      const [x, y] = xy(F), ms = F.range / C_LIGHT * 1000;
      ctx.strokeStyle = INK; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(x, y, 12 + 2 * Math.sin(t * 5), 0, 7); ctx.stroke();
      if (step === 1) { // orbit: azimuth line and elevation ring
        ctx.setLineDash([4, 4]); ctx.strokeStyle = MINT + 'aa';
        ctx.beginPath(); ctx.arc(cx, cy, R * (1 - F.el / 90), 0, 7); ctx.stroke(); ctx.setLineDash([]);
      }
      if (step === 0 || step === 2) { // the signal travelling down, with its flight time
        const q = sk, px = x + (cx - x) * q, py = y + (cy - y) * q;
        ctx.fillStyle = INK; ctx.shadowColor = MINT; ctx.shadowBlur = 12; ctx.beginPath(); ctx.arc(px, py, 3.5, 0, 7); ctx.fill(); ctx.shadowBlur = 0;
        ctx.font = font(12, true); ctx.fillStyle = MINT; ctx.textAlign = 'left'; ctx.fillText(`${(ms * q).toFixed(1)} ms`, px + 8, py - 8); ctx.textAlign = 'center';
      }
    }
    const pr = 6 + 3 * Math.sin(t * 4);
    ctx.strokeStyle = INK + '66'; ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(cx, cy, pr + 6, 0, 7); ctx.stroke();
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(cx, cy, 5, 0, 7); ctx.fill();
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    // readout
    const px = wide ? cx + R + 46 : 18, pw = wide ? w - px - 20 : w - 36;
    let py = wide ? Math.max(30, cy - R + 4) : cy + R + 42;
    const tw = ((tm + 8 * 3600 - (sky.data.leapSeconds || 18)) % 86400 + 86400) % 86400;
    const hms = [3600, 60, 1].map(d => String(Math.floor(tw / d) % (d === 3600 ? 24 : 60)).padStart(2, '0')).join(':');
    const nG = sats.filter(s => s.id[0] === 'G').length, nC = sats.length - nG;
    ctx.font = font(12, true); ctx.fillStyle = MINT; ctx.fillText(L('高科大上空 · 真實廣播星曆', 'Over NKUST · real broadcast ephemeris'), px, py);
    ctx.font = font(11); ctx.fillStyle = DIM; ctx.fillText(sky.data.date, px, py + 16); py += 10;
    py += 24; ctx.font = font(13); ctx.fillStyle = DIM;
    ctx.fillText(L('台灣時間', 'Taiwan time'), px, py); ctx.fillText(L('仰角 12° 以上', 'Above 12°'), px + Math.min(130, pw * 0.45), py);
    py += 22; ctx.font = font(wide ? 19 : 17, true); ctx.fillStyle = INK;
    ctx.fillText(hms, px, py); ctx.fillText(`GPS ${nG} · ${L('北斗', 'BDS')} ${nC}`, px + Math.min(130, pw * 0.45), py);
    if (!F) return;
    // follow one satellite through the four steps
    py += 30; ctx.strokeStyle = '#ffffff1f'; ctx.beginPath(); ctx.moveTo(px, py - 12); ctx.lineTo(px + pw, py - 12); ctx.stroke();
    ctx.font = font(wide ? 16 : 15, true); ctx.fillStyle = INK; ctx.fillText(L(`跟著 ${F.id} 走`, `Follow ${F.id}`), px, py + 6);
    py += 22;
    const names = [L('01 時刻', '01 Time'), L('02 軌道', '02 Orbit'), L('03 傳播', '03 Travel'), L('04 波形', '04 Waveform')];
    let cxp = px; ctx.font = font(13, true);
    names.forEach((n, i) => {
      const nw = ctx.measureText(n).width + 18, on = i === step;
      ctx.fillStyle = on ? MINT : '#ffffff10'; ctx.beginPath(); ctx.roundRect(cxp, py, nw, 26, 13); ctx.fill();
      if (on) { ctx.fillStyle = '#ffffff55'; ctx.fillRect(cxp + 10, py + 22, (nw - 20) * sk, 2); }
      ctx.fillStyle = on ? '#06101c' : '#c7d5e6'; ctx.textBaseline = 'middle'; ctx.fillText(n, cxp + 9, py + 13.5); ctx.textBaseline = 'alphabetic';
      cxp += nw + 6;
    });
    py += 52;
    const ms = F.range / C_LIGHT * 1000, km = Math.round(F.range / 1000);
    const p2 = satPos(F.id, F.list, tm + 1), rr = Math.hypot(...p2.map((v, i) => v - SITE[i])) - F.range, dop = -rr / C_LIGHT * F_L1;
    const big = [
      L(`發射時刻 = 接收 − ${ms.toFixed(1)} ms`, `Sent = received − ${ms.toFixed(1)} ms`),
      L(`仰角 ${F.el.toFixed(1)}° · 方位 ${((F.az + 360) % 360).toFixed(0)}°`, `Elevation ${F.el.toFixed(1)}° · azimuth ${((F.az + 360) % 360).toFixed(0)}°`),
      `${km.toLocaleString('en-US')} km · ${ms.toFixed(1)} ms · ${dop >= 0 ? '+' : '−'}${Math.abs(dop / 1000).toFixed(2)} kHz`,
      L(`PRN ${+F.id.slice(1)} 的 C/A 碼`, `C/A code of PRN ${+F.id.slice(1)}`),
    ][step];
    const note = [
      L('此刻收到的，是衛星幾十毫秒前送出的訊號。', 'What arrives now left the satellite tens of milliseconds ago.'),
      L('把發射時刻代入星曆，就得到衛星此刻的位置。', 'Put the send time into the ephemeris to get where the satellite is.'),
      L(dop >= 0 ? '距離除以光速；衛星正在靠近，頻率偏高。' : '距離除以光速；衛星正在遠離，頻率偏低。', dop >= 0 ? 'Distance over light speed; approaching, so the frequency is higher.' : 'Distance over light speed; moving away, so the frequency is lower.'),
      L('1023 個碼片，每 1 ms 重複一次；這是它真正的開頭。', '1023 chips repeating every 1 ms; these are its real first chips.'),
    ][step];
    let fs = wide ? (pw > 380 ? 20 : 18) : 17;
    ctx.font = font(fs, true); ctx.fillStyle = INK;
    while (ctx.measureText(big).width > pw && fs > 12) ctx.font = font(--fs, true);
    ctx.fillText(big, px, py);
    py += 24; ctx.font = font(13); ctx.fillStyle = '#9fb4c8';
    // wrap the note to the panel width
    let line = '';
    for (const ch of note) { if (ctx.measureText(line + ch).width > pw) { ctx.fillText(line, px, py); py += 19; line = ''; } line += ch; }
    ctx.fillText(line, px, py);
    if (step === 3 && sky.chips) { // the real chips, scrolling
      const wy = py + 16, wh = 28, chip = 8, n = Math.floor(pw / chip), off = Math.floor(t * 12) % 1023;
      if (wy + wh < h - 4) {
        ctx.strokeStyle = MINT; ctx.lineWidth = 1.6; ctx.beginPath();
        for (let i = 0; i < n; i++) { const v = sky.chips[(off + i) % 1023], y = wy + (v ? 0 : wh), x = px + i * chip; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); ctx.lineTo(x + chip, y); }
        ctx.stroke();
        ctx.font = font(11); ctx.fillStyle = DIM; ctx.fillText(L(`碼片 ${off + 1}–${off + n} / 1023`, `chips ${off + 1}–${off + n} of 1023`), px, wy + wh + 16);
      }
    }
  }

  // ---------- 3. The classroom: professor at the screen, the SDR on the lecture desk, a receiver on every student desk.
  // 0–12 s lecture (the real sky, one satellite step by step) → 12–18 s hands-on: the professor turns on a fake
  // signal and every receiver in the room is pulled away → 18–25 s discussion: RAIM finds the odd satellite out.
  const CLASS_CYCLE = 25, LECT = 12, FAKE = 18;
  const person = (ctx, x, y, s, shirt, back) => { // a seated or standing figure, s = head radius
    ctx.fillStyle = shirt; ctx.beginPath(); ctx.ellipse(x, y + s * 2.7, s * 2.1, s * 1.7, 0, Math.PI, 0); ctx.fill();
    ctx.fillRect(x - s * 2.1, y + s * 2.7, s * 4.2, s * 1.2);
    ctx.fillStyle = back ? '#2a3a4e' : '#d9b99b'; ctx.beginPath(); ctx.arc(x, y, s, 0, 7); ctx.fill();
    if (back) { ctx.fillStyle = '#121c28'; ctx.beginPath(); ctx.arc(x, y - s * 0.15, s * 1.02, Math.PI * 1.05, Math.PI * 1.95); ctx.fill(); }
    else { ctx.fillStyle = '#1b232e'; ctx.beginPath(); ctx.arc(x, y - s * 0.35, s * 0.98, Math.PI, 0); ctx.fill(); }
  };
  function drawClass(ctx, w, h, t) {
    const T = t % CLASS_CYCLE, phase = T < LECT ? 0 : T < FAKE ? 1 : 2, u = Math.min(w / 720, h / 440);
    ctx.clearRect(0, 0, w, h);
    // room: wall, floor with perspective lines, ceiling light
    const floorY = h * 0.56;
    let g = ctx.createLinearGradient(0, 0, 0, floorY); g.addColorStop(0, '#0d1826'); g.addColorStop(1, '#122133');
    ctx.fillStyle = g; ctx.fillRect(0, 0, w, floorY);
    g = ctx.createLinearGradient(0, floorY, 0, h); g.addColorStop(0, '#0b141f'); g.addColorStop(1, '#060c14');
    ctx.fillStyle = g; ctx.fillRect(0, floorY, w, h - floorY);
    ctx.strokeStyle = '#ffffff0c'; ctx.lineWidth = 1;
    for (let i = -6; i <= 6; i++) { ctx.beginPath(); ctx.moveTo(w / 2 + i * w * 0.06, floorY); ctx.lineTo(w / 2 + i * w * 0.24, h); ctx.stroke(); }
    for (let k = 1; k < 5; k++) { const y = floorY + (h - floorY) * (k / 5) ** 1.6; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }
    // projection screen with its light cone
    const sx = w * 0.06, sy = h * 0.05, sw = w * 0.62, sh = h * 0.44;
    g = ctx.createLinearGradient(sx + sw / 2, 0, sx + sw / 2, sy + sh); g.addColorStop(0, '#8affdd00'); g.addColorStop(1, '#8affdd10');
    ctx.fillStyle = g; ctx.beginPath(); ctx.moveTo(sx + sw * 0.46, 0); ctx.lineTo(sx + sw * 0.54, 0); ctx.lineTo(sx + sw, sy + sh); ctx.lineTo(sx, sy + sh); ctx.fill();
    ctx.fillStyle = '#e8eef5'; ctx.fillRect(sx - 4, sy - 4, sw + 8, sh + 8);
    ctx.fillStyle = '#07111d'; ctx.fillRect(sx, sy, sw, sh);
    // on the screen: the real sky over NKUST and the satellite being taught
    const R = sh * 0.40, dcx = sx + R + sh * 0.08, dcy = sy + sh * 0.52;
    ctx.strokeStyle = '#ffffff22'; [1, 2 / 3, 1 / 3].forEach(k => { ctx.beginPath(); ctx.arc(dcx, dcy, R * k, 0, 7); ctx.stroke(); });
    ctx.beginPath(); ctx.moveTo(dcx - R, dcy); ctx.lineTo(dcx + R, dcy); ctx.moveTo(dcx, dcy - R); ctx.lineTo(dcx, dcy + R); ctx.stroke();
    let target = [dcx, dcy];
    const sats = sky.data ? visible(simTime(t)) : [], F = sats.find(s => s.id === sky.follow);
    const step = Math.min(3, Math.floor(T / (LECT / 4)));
    sats.forEach(s => {
      const r = R * (1 - s.el / 90), a = s.az * D2R, x = dcx + Math.sin(a) * r, y = dcy - Math.cos(a) * r, me = F && s.id === F.id;
      const bad = phase > 0 && me, c = bad ? RED : s.id[0] === 'G' ? MINT : AMBER;
      ctx.fillStyle = c; ctx.beginPath(); ctx.arc(x, y, (me ? 3.6 : 2.4) * Math.max(u, 0.7), 0, 7); ctx.fill();
      if (me) { target = [x, y]; ctx.strokeStyle = c; ctx.lineWidth = 1.3; ctx.beginPath(); ctx.arc(x, y, 8 * Math.max(u, 0.7), 0, 7); ctx.stroke();
        ctx.font = font(Math.max(10, 11 * u), true); ctx.fillStyle = INK; ctx.textAlign = 'center'; ctx.fillText(s.id, x, y - 11 * Math.max(u, 0.7)); ctx.textAlign = 'left'; }
    });
    if (!sky.data) { ctx.font = font(12); ctx.fillStyle = DIM; ctx.textAlign = 'center'; ctx.fillText(L('載入今日星曆中…', 'Loading ephemeris…'), dcx, dcy); ctx.textAlign = 'left'; }
    // slide text beside the sky
    const tx = dcx + R + sh * 0.08, tw = sx + sw - tx - sh * 0.06; let ty = sy + sh * 0.16;
    const fit = (s, px, bold) => { let f = px; ctx.font = font(f, bold); while (ctx.measureText(s).width > tw && f > 9) ctx.font = font(--f, bold); return f; };
    const fitTxt = (s, px, bold, color) => { fit(s, px, bold); ctx.fillStyle = color; ctx.fillText(s, tx, ty); };
    fitTxt(L('高科大上空 · 真實廣播星曆', 'Over NKUST · real ephemeris'), 11 * u + 2, true, MINT); ty += sh * 0.15;
    if (phase === 0 && F) {
      const ms = F.range / C_LIGHT * 1000, km = Math.round(F.range / 1000);
      const names = [L('01 時刻', '01 Time'), L('02 軌道', '02 Orbit'), L('03 傳播', '03 Travel'), L('04 波形', '04 Waveform')];
      const vals = [L(`接收 − ${ms.toFixed(1)} ms`, `received − ${ms.toFixed(1)} ms`), L(`仰角 ${F.el.toFixed(1)}°`, `elevation ${F.el.toFixed(1)}°`), `${km.toLocaleString('en-US')} km`, L(`PRN ${+F.id.slice(1)} C/A 碼`, `PRN ${+F.id.slice(1)} C/A code`)];
      fitTxt(L(`跟著 ${F.id} 走 · ${names[step]}`, `Follow ${F.id} · ${names[step]}`), 14 * u + 3, true, INK); ty += sh * 0.17;
      fitTxt(vals[step], 18 * u + 4, true, MINT); ty += sh * 0.12;
      if (step === 3 && sky.chips) { // real chips on the slide
        const ch = Math.max(3, tw / 40), off = Math.floor(t * 10) % 1023, hh = sh * 0.08;
        ctx.strokeStyle = MINT; ctx.lineWidth = 1.4; ctx.beginPath();
        for (let i = 0; i < 40; i++) { const y = ty + (sky.chips[(off + i) % 1023] ? 0 : hh), x = tx + i * ch; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); ctx.lineTo(x + ch, y); }
        ctx.stroke();
      }
    } else if (phase === 1) {
      fitTxt(L('課堂實作：送出假訊號', 'Hands-on: a fake signal'), 14 * u + 3, true, RED); ty += sh * 0.17;
      fitTxt(L(`${F ? F.id : 'G31'} 的距離被改掉`, `${F ? F.id : 'G31'}’s range is altered`), 13 * u + 3, false, INK); ty += sh * 0.14;
      fitTxt(L('全班的接收機一起被帶走', 'Every receiver in the room is led away'), 12 * u + 2, false, '#c7d5e6');
      target = [tx + tw * 0.3, sy + sh * 0.5];
    } else {
      fitTxt(L('討論：RAIM 找出異常衛星', 'Discussion: RAIM finds the odd one out'), 14 * u + 3, true, MINT); ty += sh * 0.17;
      fitTxt(L(`${F ? F.id : 'G31'} 殘差過大 → 剔除`, `${F ? F.id : 'G31'} residual too large → excluded`), 13 * u + 3, true, AMBER); ty += sh * 0.14;
      fitTxt(L('用剩下的衛星重新定位', 'Solve again with the rest'), 12 * u + 2, false, '#c7d5e6');
      if (F) { // cross out the bad satellite on the sky
        const [x, y] = target, k = 7 * Math.max(u, 0.7); ctx.strokeStyle = RED; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x - k, y - k); ctx.lineTo(x + k, y + k); ctx.moveTo(x + k, y - k); ctx.lineTo(x - k, y + k); ctx.stroke();
      }
    }
    // the professor beside the screen, pointing at what is being taught
    const px = w * 0.78, py = h * 0.30, ps = 11 * u + 2, wob = Math.sin(t * 1.6) * 0.04;
    person(ctx, px, py, ps, '#2b4a6b', false);
    const hx = px - ps * 1.6, hy = py + ps * 2.4;
    ctx.strokeStyle = '#2b4a6b'; ctx.lineWidth = ps * 0.7; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(px - ps * 1.4, py + ps * 2.2); ctx.lineTo(hx - ps * 0.6, hy - ps * 1.2); ctx.stroke();
    const ang = Math.atan2(target[1] - (hy - ps * 1.2), target[0] - (hx - ps * 0.6)) + wob;
    const len = Math.min(Math.hypot(target[0] - hx, target[1] - hy) * 0.55, w * 0.22);
    ctx.strokeStyle = '#c9a36a'; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(hx - ps * 0.6, hy - ps * 1.2);
    const ex = hx - ps * 0.6 + Math.cos(ang) * len, ey = hy - ps * 1.2 + Math.sin(ang) * len; ctx.lineTo(ex, ey); ctx.stroke();
    ctx.fillStyle = RED; ctx.shadowColor = RED; ctx.shadowBlur = 10; ctx.beginPath(); ctx.arc(target[0], target[1], 2.2, 0, 7); ctx.fill(); ctx.shadowBlur = 0; // laser dot
    ctx.lineCap = 'butt';
    ctx.font = font(Math.max(11, 11 * u + 1), true); ctx.fillStyle = '#c7d5e6'; ctx.textAlign = 'center'; ctx.fillText(L('教授', 'Professor'), px, py - ps * 1.5); ctx.textAlign = 'left';
    // lecture desk: laptop and the SDR (USRP B210), cables running to the students
    const dx = w * 0.72, dy = h * 0.50, dw = w * 0.26, dh = h * 0.035;
    ctx.fillStyle = '#3a2c20'; ctx.fillRect(dx, dy, dw, dh); ctx.fillStyle = '#2a1f17'; ctx.fillRect(dx + dw * 0.08, dy + dh, dw * 0.84, h * 0.06);
    const lw2 = dw * 0.38, lh2 = lw2 * 0.6, lx = dx + dw * 0.06, ly = dy - lh2;
    ctx.fillStyle = '#9aa7b6'; ctx.fillRect(lx - 3, ly - 3, lw2 + 6, lh2 + 3);
    ctx.fillStyle = phase === 0 ? '#06221d' : '#2a0b0b'; ctx.fillRect(lx, ly, lw2, lh2);
    ctx.font = font(Math.max(9, 9 * u + 1), true); ctx.fillStyle = phase === 0 ? MINT : RED;
    ctx.fillText(phase === 0 ? L('SDR 輸出中', 'SDR live') : L('假訊號 ON', 'Fake ON'), lx + 4, ly + lh2 * 0.55);
    const bx = dx + dw * 0.56, bw = dw * 0.32, bh = dh * 1.6;
    ctx.fillStyle = '#b8c2cc'; ctx.fillRect(bx, dy - bh, bw, bh); ctx.fillStyle = '#1d4ed8'; ctx.fillRect(bx + bw * 0.08, dy - bh * 0.6, bw * 0.3, bh * 0.25);
    ctx.fillStyle = (Math.floor(t * 3) % 2 ? MINT : '#1f6f5c'); ctx.beginPath(); ctx.arc(bx + bw * 0.82, dy - bh * 0.5, 2.2, 0, 7); ctx.fill();
    ctx.font = font(Math.max(9, 9 * u), true); ctx.fillStyle = '#c7d5e6'; ctx.fillText('USRP B210', bx - 2, dy - bh - 5);
    // students in two rows, seen from behind, each with a receiver on the desk
    const rows = w < 460 ? [[0.20, 0.50, 0.80], [0.20, 0.50, 0.80]] : [[0.16, 0.36, 0.56], [0.10, 0.32, 0.54, 0.76]];
    const rowY = [h * 0.68, h * 0.86], rowS = [9 * u + 2, 12 * u + 3];
    let n = 0;
    rows.forEach((row, ri) => row.forEach(fx => {
      const x = w * fx, y = rowY[ri], s = rowS[ri], i = n++;
      // cable from the SDR to this desk
      const q = (t * 0.6 + i * 0.13) % 1, cx0 = bx + bw * 0.5, cy0 = dy, cx1 = x, cy1 = y - s * 0.4;
      ctx.strokeStyle = (phase === 0 ? MINT : RED) + '30'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(cx0, cy0);
      ctx.quadraticCurveTo(cx0, floorY + (y - floorY) * 0.6, cx1, cy1); ctx.stroke();
      const qx = (1 - q) ** 2 * cx0 + 2 * (1 - q) * q * cx0 + q * q * cx1, qy = (1 - q) ** 2 * cy0 + 2 * (1 - q) * q * (floorY + (y - floorY) * 0.6) + q * q * cy1;
      ctx.fillStyle = phase === 0 ? MINT : RED; ctx.beginPath(); ctx.arc(qx, qy, 1.6, 0, 7); ctx.fill();
      // the student's laptop screen (facing them, so facing us over their shoulder)
      const sw2 = s * 4.6, sh2 = s * 2.6, scx = x - sw2 / 2, scy = y - s * 3.4;
      const lag = i * 0.25, st = phase === 1 && T - LECT > lag ? 'fake' : phase === 2 && T - FAKE > lag ? 'found' : phase === 0 ? 'ok' : phase === 1 ? 'ok' : 'fake';
      const col = st === 'ok' ? MINT : st === 'fake' ? RED : AMBER;
      ctx.fillStyle = '#9aa7b6'; ctx.fillRect(scx - 2, scy - 2, sw2 + 4, sh2 + 4);
      ctx.fillStyle = st === 'ok' ? '#06221d' : st === 'fake' ? '#2a0b0b' : '#2a2008'; ctx.fillRect(scx, scy, sw2, sh2);
      const f1 = Math.max(8, s * 0.72);
      ctx.font = font(f1, true); ctx.fillStyle = col; ctx.textAlign = 'center';
      const l1 = st === 'ok' ? L('定位 ✓', 'Fix ✓') : st === 'fake' ? L('被帶走', 'Led away') : L('異常衛星', 'Odd sat');
      const l2 = st === 'ok' ? '22.758°N' : st === 'fake' ? `+${(1.2 + 2 * Math.min((T - LECT - lag) / 4, 1)).toFixed(1)} km` : (F ? F.id : 'G31') + ' ✕';
      ctx.fillText(l1, x, scy + sh2 * 0.42); ctx.font = font(f1 * 0.92); ctx.fillText(l2, x, scy + sh2 * 0.82); ctx.textAlign = 'left';
      ctx.fillStyle = '#3a2c20'; ctx.fillRect(x - s * 3.4, y - s * 0.6, s * 6.8, s * 0.7); // desk edge
      person(ctx, x, y + s * 0.9, s, ri ? '#1e3550' : '#22344a', true);
    }));
    // caption
    const cap = [L('講解：投影幕上是今天真實的衛星天空', 'Lecture: today’s real satellite sky on the screen'),
      L('實作：教授送出假訊號，全班的接收機同時被帶走', 'Hands-on: the professor sends a fake signal; every receiver is led away'),
      L('討論：RAIM 找出被竄改的衛星並剔除', 'Discussion: RAIM finds the tampered satellite and leaves it out')][phase];
    ctx.font = font(Math.max(12, 13 * u + 1), true);
    let cw = ctx.measureText(cap).width; const maxw = w - 120; let cf = Math.max(12, 13 * u + 1);
    while (cw > maxw && cf > 10) { ctx.font = font(--cf, true); cw = ctx.measureText(cap).width; }
    ctx.fillStyle = '#081320ee'; ctx.beginPath(); ctx.roundRect(10, h - cf - 22, cw + 24, cf + 14, 8); ctx.fill();
    ctx.fillStyle = phase === 1 ? RED : phase === 2 ? AMBER : MINT; ctx.fillRect(10, h - cf - 22, 3, cf + 14);
    ctx.fillStyle = INK; ctx.textBaseline = 'middle'; ctx.fillText(cap, 22, h - cf / 2 - 15); ctx.textBaseline = 'alphabetic';
  }

  // ---------- 4. Small loops on the four teaching cards
  const ease = k => k * k * (3 - 2 * k);
  const clamp01 = k => Math.max(0, Math.min(1, k));
  const bg = (ctx, w, h) => { ctx.clearRect(0, 0, w, h); ctx.fillStyle = '#06101c'; ctx.fillRect(0, 0, w, h); };
  const label = (ctx, s, x, y, c = DIM, px = 11, bold = false, align = 'center') => { ctx.font = font(px, bold); ctx.fillStyle = c; ctx.textAlign = align; ctx.textBaseline = 'middle'; ctx.fillText(s, x, y); ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'; };
  const arrow = (ctx, x0, x1, y, c, on) => { ctx.strokeStyle = c + (on ? 'ff' : '44'); ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.lineTo(x1 - 5, y - 4); ctx.moveTo(x1, y); ctx.lineTo(x1 - 5, y + 4); ctx.stroke(); };
  const phone = (ctx, x, y, s, screen, l1, l2, c) => {
    ctx.fillStyle = '#9aa7b6'; ctx.beginPath(); ctx.roundRect(x - s * 0.5, y - s * 0.85, s, s * 1.7, s * 0.14); ctx.fill();
    ctx.fillStyle = screen; ctx.beginPath(); ctx.roundRect(x - s * 0.42, y - s * 0.75, s * 0.84, s * 1.5, s * 0.1); ctx.fill();
    label(ctx, l1, x, y - s * 0.18, c, Math.max(9, s * 0.22), true); label(ctx, l2, x, y + s * 0.22, c, Math.max(8, s * 0.18));
  };
  // 學生: a formula becomes a signal, the signal becomes a fix — and then the fix gets fooled
  function miniStudent(ctx, w, h, t) {
    bg(ctx, w, h); const T = t % 7, st = T < 1.6 ? 0 : T < 3.2 ? 1 : T < 5 ? 2 : 3, y = h * 0.46;
    const x1 = w * 0.17, x2 = w * 0.5, x3 = w * 0.83;
    label(ctx, 'τ = ρ / c', x1, y, st === 0 ? INK : DIM, Math.min(18, w * 0.07), true);
    label(ctx, L('公式', 'Formula'), x1, h * 0.82, st === 0 ? MINT : DIM, 11, true);
    arrow(ctx, x1 + w * 0.12, x2 - w * 0.13, y, MINT, st >= 1);
    // waveform
    const ww = w * 0.2, wh = h * 0.24, chip = ww / 10, sh = (t * 30) % chip;
    ctx.save(); ctx.beginPath(); ctx.rect(x2 - ww / 2, y - wh, ww, wh * 2); ctx.clip();
    ctx.strokeStyle = st >= 1 ? MINT : DIM + '88'; ctx.lineWidth = 1.6; ctx.beginPath();
    for (let i = -1; i < 12; i++) { const b = Math.sin((Math.floor(t * 30 / chip) + i) * 12.9898) * 43758.5; const v = b - Math.floor(b) > 0.5; const xx = x2 - ww / 2 + i * chip - sh, yy = y + (v ? -wh / 2 : wh / 2); i < 0 ? ctx.moveTo(xx, yy) : ctx.lineTo(xx, yy); ctx.lineTo(xx + chip, yy); }
    ctx.stroke(); ctx.restore();
    label(ctx, L('訊號', 'Signal'), x2, h * 0.82, st === 1 ? MINT : DIM, 11, true);
    arrow(ctx, x2 + w * 0.13, x3 - w * 0.1, y, st === 3 ? RED : MINT, st >= 2);
    const fooled = st === 3, s = Math.min(h * 0.5, w * 0.14);
    phone(ctx, x3, y, s, st < 2 ? '#0b1726' : fooled ? '#2a0b0b' : '#06221d', st < 2 ? '…' : fooled ? L('被騙走', 'Fooled') : L('定位 ✓', 'Fix ✓'), st < 2 ? '' : fooled ? '+2.4 km' : '22.758°N', fooled ? RED : MINT);
    label(ctx, L('接收機', 'Receiver'), x3, h * 0.82 + (s * 0.85 > h * 0.32 ? 6 : 0), st >= 2 ? (fooled ? RED : MINT) : DIM, 11, true);
  }
  // 教授: one platform, two uses — the lecture slide and the research plot take turns
  function miniProf(ctx, w, h, t) {
    bg(ctx, w, h); const on = Math.floor(t / 3) % 2, k = ease(clamp01((t % 3) / 0.5));
    const bw = w * 0.28, bh = h * 0.56, ly = h * 0.12, lx = w * 0.04, rx = w - w * 0.04 - bw, cx = w / 2;
    ctx.font = font(12, true); const pw = Math.max(w * 0.15, ctx.measureText('GeoTrust').width + 18), py0 = ly + bh / 2;
    // centre: the platform
    ctx.fillStyle = '#0b1726'; ctx.strokeStyle = MINT + '88'; ctx.lineWidth = 1; ctx.beginPath(); ctx.roundRect(cx - pw / 2, py0 - 15, pw, 30, 6); ctx.fill(); ctx.stroke();
    label(ctx, 'GeoTrust', cx, py0, MINT, 12, true);
    [[lx, L('上課', 'Lecture'), 0], [rx, L('研究', 'Research'), 1]].forEach(([x, s, i]) => {
      const act = on === i, a = act ? k : 1 - k;
      ctx.fillStyle = '#081422'; ctx.strokeStyle = act ? MINT : '#ffffff22'; ctx.lineWidth = act ? 1.6 : 1;
      ctx.beginPath(); ctx.roundRect(x, ly, bw, bh, 6); ctx.fill(); ctx.stroke();
      ctx.save(); ctx.globalAlpha = 0.35 + 0.65 * a;
      if (i === 0) { // sky dome on a slide, a satellite going round
        const r = Math.min(bw, bh) * 0.34, dx = x + bw / 2, dy = ly + bh / 2;
        ctx.strokeStyle = '#ffffff33'; ctx.beginPath(); ctx.arc(dx, dy, r, 0, 7); ctx.stroke(); ctx.beginPath(); ctx.arc(dx, dy, r / 2, 0, 7); ctx.stroke();
        const an = t * 0.8; ctx.fillStyle = MINT; ctx.beginPath(); ctx.arc(dx + Math.cos(an) * r * 0.7, dy + Math.sin(an) * r * 0.7, 3, 0, 7); ctx.fill();
      } else { // a residual plot being drawn
        ctx.strokeStyle = '#ffffff22'; ctx.beginPath(); ctx.moveTo(x + 8, ly + bh - 8); ctx.lineTo(x + bw - 6, ly + bh - 8); ctx.moveTo(x + 8, ly + 6); ctx.lineTo(x + 8, ly + bh - 8); ctx.stroke();
        const n = Math.floor(((t * 12) % 40)); ctx.strokeStyle = AMBER; ctx.lineWidth = 1.4; ctx.beginPath();
        for (let j = 0; j <= Math.max(n, 2); j++) { const xx = x + 10 + (bw - 18) * j / 40, yy = ly + bh * 0.6 - Math.sin(j * 0.5) * bh * 0.12 - (j > 24 ? (j - 24) * bh * 0.025 : 0); j ? ctx.lineTo(xx, yy) : ctx.moveTo(xx, yy); }
        ctx.stroke();
      }
      ctx.restore();
      label(ctx, s, x + bw / 2, ly + bh + (h - ly - bh) / 2, act ? MINT : DIM, 12, true);
      arrow(ctx, i === 0 ? cx - pw / 2 - 4 : cx + pw / 2 + 4, i === 0 ? x + bw + 6 : x - 6, py0, MINT, act);
    });
  }
  // 學校: the price drops by two orders of magnitude, and the signal stays in the cable
  function miniSchool(ctx, w, h, t) {
    bg(ctx, w, h); const T = t % 6, k = ease(clamp01(T / 1.6)), x0 = w * 0.06, full = w * 0.88;
    const rows = [[L('傳統模擬器', 'Traditional'), 'US$20k–500k+', full, AMBER, h * 0.2], ['GeoTrust', 'US$3.8k–5.5k', full * 0.09, MINT, h * 0.48]];
    rows.forEach(([n, p, len, c, y]) => {
      label(ctx, n, x0, y - 10, c, 12, true, 'left');
      ctx.fillStyle = '#ffffff10'; ctx.fillRect(x0, y, full, 9);
      ctx.fillStyle = c; ctx.fillRect(x0, y, len * k, 9);
      label(ctx, p, x0 + full, y - 10, c, 12, true, 'right');
    });
    // cable, not air
    const cy = h * 0.8, ax = w * 0.1, bx2 = w * 0.34;
    ctx.fillStyle = '#b8c2cc'; ctx.fillRect(ax - 9, cy - 6, 18, 12); ctx.fillStyle = '#9aa7b6'; ctx.fillRect(bx2 - 6, cy - 10, 12, 20);
    ctx.strokeStyle = MINT + '88'; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(ax + 9, cy); ctx.lineTo(bx2 - 6, cy); ctx.stroke();
    const q = (t * 0.8) % 1; ctx.fillStyle = MINT; ctx.beginPath(); ctx.arc(ax + 9 + (bx2 - ax - 15) * q, cy, 2.5, 0, 7); ctx.fill();
    label(ctx, L('纜線傳導', 'By cable'), bx2 + 14, cy, MINT, 12, true, 'left');
    const tx = w * 0.66; ctx.strokeStyle = DIM; ctx.lineWidth = 1.5;
    for (let r = 6; r <= 16; r += 5) { ctx.beginPath(); ctx.arc(tx, cy, r, -Math.PI * 0.75, -Math.PI * 0.25); ctx.stroke(); }
    ctx.strokeStyle = RED; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(tx - 12, cy - 18); ctx.lineTo(tx + 12, cy + 2); ctx.moveTo(tx + 12, cy - 18); ctx.lineTo(tx - 12, cy + 2); ctx.stroke();
    label(ctx, L('不對空發射', 'Not over the air'), tx + 20, cy - 8, RED, 12, true, 'left');
  }
  // 產業: from the lab to drones, cars and base stations
  function miniIndustry(ctx, w, h, t) {
    bg(ctx, w, h); const sx = w * 0.14, sy = h * 0.5, act = Math.floor(t / 1.6) % 3;
    // student with a cap
    ctx.fillStyle = '#d9b99b'; ctx.beginPath(); ctx.arc(sx, sy - 6, 8, 0, 7); ctx.fill();
    ctx.fillStyle = '#2b4a6b'; ctx.beginPath(); ctx.ellipse(sx, sy + 14, 12, 9, 0, Math.PI, 0); ctx.fill();
    ctx.fillStyle = '#1b232e'; ctx.beginPath(); ctx.moveTo(sx - 12, sy - 13); ctx.lineTo(sx, sy - 19); ctx.lineTo(sx + 12, sy - 13); ctx.lineTo(sx, sy - 8); ctx.fill();
    label(ctx, L('學生', 'Student'), sx, h * 0.86, MINT, 11, true);
    ctx.font = font(11, true); const lab = Math.max(...[L('無人機', 'Drones'), L('車用', 'Auto'), L('通訊', 'Telecom')].map(x => ctx.measureText(x).width)), exx = w - lab - 26;
    const ends = [[exx, h * 0.2, L('無人機', 'Drones')], [exx, h * 0.5, L('車用', 'Auto')], [exx, h * 0.8, L('通訊', 'Telecom')]];
    ends.forEach(([ex, ey, s], i) => {
      const on = i === act, c = on ? MINT : '#ffffff33';
      ctx.strokeStyle = c; ctx.lineWidth = on ? 1.6 : 1; ctx.beginPath(); ctx.moveTo(sx + 16, sy); ctx.bezierCurveTo(w * 0.45, sy, w * 0.5, ey, ex - 18, ey); ctx.stroke();
      if (on) { const q = ease(clamp01((t % 1.6) / 1.2)), mt = 1 - q;
        const px = mt ** 3 * (sx + 16) + 3 * mt * mt * q * w * 0.45 + 3 * mt * q * q * w * 0.5 + q ** 3 * (ex - 18);
        const py = mt ** 3 * sy + 3 * mt * mt * q * sy + 3 * mt * q * q * ey + q ** 3 * ey;
        ctx.fillStyle = MINT; ctx.shadowColor = MINT; ctx.shadowBlur = 8; ctx.beginPath(); ctx.arc(px, py, 3, 0, 7); ctx.fill(); ctx.shadowBlur = 0; }
      ctx.strokeStyle = on ? INK : DIM; ctx.lineWidth = 1.5; ctx.fillStyle = on ? INK : DIM;
      if (i === 0) { ctx.beginPath(); ctx.moveTo(ex - 7, ey - 7); ctx.lineTo(ex + 7, ey + 7); ctx.moveTo(ex + 7, ey - 7); ctx.lineTo(ex - 7, ey + 7); ctx.stroke(); [[-7, -7], [7, 7], [7, -7], [-7, 7]].forEach(([a, b]) => { ctx.beginPath(); ctx.arc(ex + a, ey + b, 3.5, 0, 7); ctx.stroke(); }); }
      else if (i === 1) { ctx.beginPath(); ctx.roundRect(ex - 10, ey - 4, 20, 8, 3); ctx.fill(); ctx.fillRect(ex - 6, ey - 8, 11, 5); ctx.fillStyle = '#06101c'; ctx.beginPath(); ctx.arc(ex - 6, ey + 4, 2.5, 0, 7); ctx.arc(ex + 6, ey + 4, 2.5, 0, 7); ctx.fill(); }
      else { ctx.beginPath(); ctx.moveTo(ex, ey - 9); ctx.lineTo(ex - 6, ey + 8); ctx.moveTo(ex, ey - 9); ctx.lineTo(ex + 6, ey + 8); ctx.moveTo(ex - 4, ey + 2); ctx.lineTo(ex + 4, ey + 2); ctx.stroke(); }
      label(ctx, s, ex + 16, ey, on ? MINT : DIM, 11, true, 'left');
    });
  }

  const DRAW = { drone: drawDrone, sky: drawSky, class: drawClass, student: miniStudent, prof: miniProf, school: miniSchool, industry: miniIndustry };
  const BASE = { drone: 600, sky: 640, class: 600, student: 230, prof: 230, school: 230, industry: 230 };
  document.querySelectorAll('canvas[data-uses]').forEach(c => stage(c, DRAW[c.dataset.uses], BASE[c.dataset.uses]));

  // Blocks rise in as they scroll into view
  if (!reduce) {
    const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } }), { threshold: 0.12 });
    document.querySelectorAll('.gd-rise').forEach(el => io.observe(el));
  } else document.querySelectorAll('.gd-rise').forEach(el => el.classList.add('is-in'));
})();
