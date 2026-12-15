// Project overview hero: the real Earth (Natural Earth borders) seen from above the western Pacific, with the
// GPS and BeiDou satellites that NKUST can actually see, computed from the current broadcast ephemerides
// (data/latest.json).
// The Earth is drawn once; only the satellite layer is redrawn, a few times per second, while on screen.
(() => {
  const canvas = document.getElementById('po-hero-cv');
  if (!canvas || !window.d3 || !window.topojson || !window.GnssOrbit) return;
  const ctx = canvas.getContext('2d');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  // The home page reuses this view as its hero: data-* on the canvas set where the data lives, how fast the clock
  // runs (1 = real time), where the Earth sits across the width, its size, how many satellites to show, and an
  // element that takes the visible count instead of the corner text.
  const opt = canvas.dataset;
  const DATA_BASE = opt.data || '../data/';
  const SPEED = opt.speed ? +opt.speed : 120;
  const CX = opt.cx ? +opt.cx : 0.5;
  const SCALE = opt.scale ? +opt.scale : 1;
  const MAX = opt.max ? +opt.max : 9;
  const labelEl = opt.label ? document.getElementById(opt.label) : null;
  // data-palette="orbit" colours satellites as the live globe does: GPS orange, BeiDou by orbit class.
  const ORBIT_PAL = { GPS: '#ff9f7a', MEO: '#70e3ed', IGSO: '#bd9aff', GEO: '#f6c775' };
  const colourOf = s => opt.palette === 'orbit' ? (s.sys === 'G' ? ORBIT_PAL.GPS : ORBIT_PAL[s.recs[0].eph.kind] || ORBIT_PAL.MEO) : s.sys === 'G' ? '#70b7ff' : '#f6c775';
  const WORLD_URL = (matchMedia('(max-width:760px)').matches ? 'https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-110m.json' : 'https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-50m.json');
  const RE = 6378137, K = 0.231, D2R = Math.PI / 180;
  const LAT0 = 22.75843215402263, LON0 = 120.33823886027615; // NKUST
  const VIEW_LAT = -14, VIEW_LON = 124;                         // NKUST sits near the upper limb
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const enu = (la, lo) => {
    la *= D2R; lo *= D2R;
    return {
      east: [-Math.sin(lo), Math.cos(lo), 0],
      north: [-Math.sin(la) * Math.cos(lo), -Math.sin(la) * Math.sin(lo), Math.cos(la)],
      up: [Math.cos(la) * Math.cos(lo), Math.cos(la) * Math.sin(lo), Math.sin(la)],
    };
  };
  const view = enu(VIEW_LAT, VIEW_LON), site = enu(LAT0, LON0);
  const SITE = site.up.map(v => v * RE);
  let W = 0, H = 0, dpr = 1, R = 0, cx = 0, cy = 0, earth = null, world = null, sats = [], visible = true, t0 = 0, data = null;

  function layout() {
    const r = canvas.getBoundingClientRect();
    dpr = Math.min(devicePixelRatio || 1, 2);
    W = r.width; H = r.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    R = Math.min(W * 0.46, H * 0.56) * SCALE; cx = W * CX; cy = H + R * 0.18;
  }
  function project(p) {
    const r = Math.hypot(p[0], p[1], p[2]), u = p.map(v => v / r), s = R * (1 + (r / RE - 1) * K);
    return { x: cx + dot(u, view.east) * s, y: cy - dot(u, view.north) * s, front: dot(u, view.up) >= 0 };
  }
  // The Earth layer: ocean, land, coastlines, graticule, atmosphere — painted once per size.
  function paintEarth() {
    earth = document.createElement('canvas');
    earth.width = canvas.width; earth.height = canvas.height;
    const e = earth.getContext('2d');
    e.setTransform(dpr, 0, 0, dpr, 0, 0);
    const proj = d3.geoOrthographic().rotate([-VIEW_LON, -VIEW_LAT]).scale(R).translate([cx, cy]).clipAngle(90);
    const path = d3.geoPath(proj, e);
    if (tex) { paintReal(e, path); return; }
    const atm = e.createRadialGradient(cx, cy, R * 0.98, cx, cy, R * 1.12);
    atm.addColorStop(0, 'rgba(110,180,255,.35)'); atm.addColorStop(1, 'rgba(110,180,255,0)');
    e.fillStyle = atm; e.beginPath(); e.arc(cx, cy, R * 1.12, 0, Math.PI * 2); e.fill();
    const ocean = e.createRadialGradient(cx - R * 0.3, cy - R * 0.5, R * 0.1, cx, cy, R);
    ocean.addColorStop(0, '#1b5a93'); ocean.addColorStop(0.6, '#0d3460'); ocean.addColorStop(1, '#061a33');
    e.fillStyle = ocean; e.beginPath(); path({ type: 'Sphere' }); e.fill();
    e.strokeStyle = 'rgba(160,200,255,.08)'; e.lineWidth = 0.6; e.beginPath(); path(d3.geoGraticule10()); e.stroke();
    if (world) {
      e.fillStyle = '#2e5a43'; e.beginPath(); path(world.land); e.fill();
      e.strokeStyle = 'rgba(190,230,210,.35)'; e.lineWidth = 0.6; e.beginPath(); path(world.coast); e.stroke();
      e.strokeStyle = 'rgba(190,230,210,.18)'; e.beginPath(); path(world.borders); e.stroke();
      e.fillStyle = '#4a8f68'; e.beginPath(); path(world.taiwan); e.fill();
    }
    // Shade toward the limb for depth.
    const shade = e.createRadialGradient(cx - R * 0.25, cy - R * 0.55, R * 0.2, cx, cy, R);
    shade.addColorStop(0, 'rgba(0,0,0,0)'); shade.addColorStop(1, 'rgba(0,8,20,.55)');
    e.fillStyle = shade; e.beginPath(); path({ type: 'Sphere' }); e.fill();
  }
  // ---- Realistic Earth (data-real="1"): an equirectangular surface texture is built once, in small chunks so the
  // page never stalls, from the Natural Earth land mask plus noise (biomes by latitude, continental shelf, clouds).
  // Each size then samples it through the same orthographic view, lit from the upper left, with a sea glint and
  // an atmosphere rim. Until the texture is ready the flat drawing below stands in.
  const TW = 2048, TH = 1024;
  let tex = null, texBusy = false;
  const h3 = (x, y, z) => { let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(z, 1274126177); h = Math.imul(h ^ (h >>> 13), 1103515245); return ((h ^ (h >>> 16)) >>> 0) / 4294967295; };
  const vnoise = (x, y, z) => {
    const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z), xf = x - xi, yf = y - yi, zf = z - zi;
    const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf), w = zf * zf * (3 - 2 * zf);
    const l = (a, b, t) => a + (b - a) * t;
    return l(l(l(h3(xi, yi, zi), h3(xi + 1, yi, zi), u), l(h3(xi, yi + 1, zi), h3(xi + 1, yi + 1, zi), u), v),
             l(l(h3(xi, yi, zi + 1), h3(xi + 1, yi, zi + 1), u), l(h3(xi, yi + 1, zi + 1), h3(xi + 1, yi + 1, zi + 1), u), v), w);
  };
  const fbm = (x, y, z, o) => { let s = 0, a = 0.5, f = 1, n = 0; for (let i = 0; i < o; i++) { s += a * vnoise(x * f, y * f, z * f); n += a; f *= 2.03; a *= 0.5; } return s / n; };
  const sstep = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  const mix = (a, b, t) => a + (b - a) * t;
  function buildTexture() {
    if (texBusy || tex || !world || !opt.real) return;
    texBusy = true;
    const mk = blur => { const c = document.createElement('canvas'); c.width = TW; c.height = TH; const g = c.getContext('2d');
      const pr = d3.geoEquirectangular().scale(TW / (2 * Math.PI)).translate([TW / 2, TH / 2]);
      if (blur) g.filter = `blur(${blur}px)`; g.fillStyle = '#fff'; g.beginPath(); d3.geoPath(pr, g)(world.land); g.fill();
      return g.getImageData(0, 0, TW, TH).data; };
    const m = mk(0), mb = mk(14);
    const out = new Uint8ClampedArray(TW * TH * 4);   // rgb = surface colour, a = land (for the sea glint)
    const cl = new Uint8ClampedArray(TW * TH);        // cloud cover
    let j = 0;
    const rows = () => {
      const end = Math.min(TH, j + 12);
      for (; j < end; j++) {
        const lat = 90 - (j + 0.5) / TH * 180, la = lat * D2R, alat = Math.abs(lat), cla = Math.cos(la), sla = Math.sin(la);
        for (let i = 0; i < TW; i++) {
          const lo = ((i + 0.5) / TW * 360 - 180) * D2R, X = cla * Math.cos(lo), Y = cla * Math.sin(lo), Z = sla;
          const k = j * TW + i, land = m[k * 4] / 255, inland = mb[k * 4] / 255;
          const n1 = fbm(X * 4 + 11, Y * 4, Z * 4, 4), n2 = fbm(X * 11, Y * 11 + 5, Z * 11, 3);
          // land: forest / grassland, deserts around 15–35° and deep inside the mid-latitude continents, tundra, ice
          let arid = sstep(0, 1, 1 - Math.abs(alat - 24) / 13) * (0.55 + (n1 - 0.5) * 1.4);
          arid += sstep(0.82, 0.97, inland) * sstep(0, 1, 1 - Math.abs(alat - 42) / 11) * 0.9;
          arid = Math.min(1, Math.max(0, arid));
          const cold = sstep(52, 70, alat + (n1 - 0.5) * 14), ice = lat < -62 ? 1 : sstep(70, 80, alat + (n2 - 0.5) * 8);
          let r = mix(40, 86, n2), g = mix(66, 104, n2), b = mix(36, 56, n2);
          r = mix(r, mix(150, 186, n1), arid); g = mix(g, mix(118, 152, n1), arid); b = mix(b, mix(80, 104, n1), arid);
          r = mix(r, 104, cold); g = mix(g, 106, cold); b = mix(b, 92, cold);
          r = mix(r, 226, ice); g = mix(g, 233, ice); b = mix(b, 238, ice);
          const jit = 0.86 + 0.28 * n2; r *= jit; g *= jit; b *= jit;
          // sea: deep blue, lighter over the continental shelf, pale sea ice near the poles
          const shelf = sstep(0.1, 0.55, inland) * (1 - land);
          let sr = mix(6, 22, shelf), sg = mix(24, 74, shelf), sb = mix(54, 108, shelf);
          const sn = 0.92 + 0.16 * n1; sr *= sn; sg *= sn; sb *= sn;
          const sice = sstep(72, 82, alat + (n2 - 0.5) * 6); sr = mix(sr, 200, sice); sg = mix(sg, 212, sice); sb = mix(sb, 222, sice);
          const L = sstep(0.35, 0.65, land), o = k * 4;
          out[o] = mix(sr, r, L); out[o + 1] = mix(sg, g, L); out[o + 2] = mix(sb, b, L); out[o + 3] = Math.max(L, sice) * 255;
          // clouds: patchy, thicker along the mid-latitude storm tracks and the tropics
          const belt = 0.75 + 0.25 * Math.cos(la * 6);
          cl[k] = sstep(0.5, 0.78, fbm(X * 3.1 + 3, Y * 3.1 + 1, Z * 3.1 + 2, 5) * belt + 0.06) * 210;
        }
      }
      if (j < TH) setTimeout(rows, 0);
      else { tex = { out, cl }; texBusy = false; paintEarth(); draw(performance.now()); }
    };
    setTimeout(rows, 0);
  }
  function paintReal(e, path) {
    const q = Math.min(dpr, 1.5);
    const x0 = Math.max(0, Math.floor(cx - R)), x1 = Math.min(W, Math.ceil(cx + R)), y0 = Math.max(0, Math.floor(cy - R)), y1 = Math.min(H, Math.ceil(cy + R));
    if (x1 <= x0 || y1 <= y0) return;
    // atmosphere glow behind the disc
    const glow = e.createRadialGradient(cx, cy, R * 0.97, cx, cy, R * 1.09);
    glow.addColorStop(0, 'rgba(120,185,255,.55)'); glow.addColorStop(0.35, 'rgba(90,150,255,.22)'); glow.addColorStop(1, 'rgba(80,140,255,0)');
    e.fillStyle = glow; e.beginPath(); e.arc(cx, cy, R * 1.09, 0, Math.PI * 2); e.fill();
    const w = Math.ceil((x1 - x0) * q), h = Math.ceil((y1 - y0) * q), img = new ImageData(w, h), d = img.data;
    const p0 = VIEW_LAT * D2R, sp0 = Math.sin(p0), cp0 = Math.cos(p0), l0 = VIEW_LON * D2R;
    let L = [-0.52, 0.6, 0.6]; const ln = Math.hypot(...L); L = L.map(v => v / ln);
    let Hh = [L[0], L[1], L[2] + 1]; const hn = Math.hypot(...Hh); Hh = Hh.map(v => v / hn);
    const { out, cl } = tex;
    for (let jj = 0; jj < h; jj++) {
      const py = (cy - (y0 + (jj + 0.5) / q)) / R;
      for (let ii = 0; ii < w; ii++) {
        const px = ((x0 + (ii + 0.5) / q) - cx) / R, r2 = px * px + py * py;
        if (r2 >= 1) continue;
        const z = Math.sqrt(1 - r2);
        const lat = Math.asin(Math.min(1, Math.max(-1, z * sp0 + py * cp0))), lon = l0 + Math.atan2(px, z * cp0 - py * sp0);
        let u = ((lon / Math.PI + 1) / 2) % 1; if (u < 0) u += 1;
        const fx = u * TW - 0.5, fy = (0.5 - lat / Math.PI) * TH - 0.5;
        const ix = Math.floor(fx), iy = Math.max(0, Math.min(TH - 2, Math.floor(fy))), tx = fx - ix, ty = Math.min(1, Math.max(0, fy - iy));
        const a0 = ((ix % TW) + TW) % TW, a1 = (a0 + 1) % TW;
        const k00 = iy * TW + a0, k10 = iy * TW + a1, k01 = k00 + TW, k11 = k10 + TW;
        const smp = c => mix(mix(out[k00 * 4 + c], out[k10 * 4 + c], tx), mix(out[k01 * 4 + c], out[k11 * 4 + c], tx), ty);
        let r = smp(0), g = smp(1), b = smp(2); const landA = smp(3) / 255;
        const cloud = mix(mix(cl[k00], cl[k10], tx), mix(cl[k01], cl[k11], tx), ty) / 255;
        const lam = px * L[0] + py * L[1] + z * L[2];
        const light = 0.16 + 1.0 * Math.pow(Math.max(0, lam), 0.85) + 0.12 * sstep(-0.25, 0.1, lam);
        r *= light; g *= light; b *= light;
        const cw = 236 * Math.max(0.14, light * 0.96); r = mix(r, cw, cloud); g = mix(g, cw, cloud); b = mix(b, cw * 1.03, cloud);
        const spec = Math.pow(Math.max(0, px * Hh[0] + py * Hh[1] + z * Hh[2]), 60) * 0.55 * (1 - landA) * (1 - cloud);
        r += spec * 210; g += spec * 225; b += spec * 255;
        const rim = Math.pow(1 - z, 2.4) * 0.65, day = 0.3 + 0.7 * sstep(-0.3, 0.4, lam);
        r = mix(r, 80 * day, rim); g = mix(g, 150 * day, rim); b = mix(b, 255 * day, rim);
        const o = (jj * w + ii) * 4;
        d[o] = r; d[o + 1] = g; d[o + 2] = b; d[o + 3] = Math.min(1, (1 - Math.sqrt(r2)) * R * q) * 255;
      }
    }
    const t = document.createElement('canvas'); t.width = w; t.height = h; t.getContext('2d').putImageData(img, 0, 0);
    e.imageSmoothingQuality = 'high'; e.drawImage(t, x0, y0, x1 - x0, y1 - y0);
    // Country borders and coastlines, faint so the surface still reads as a photo
    if (world) {
      e.lineJoin = 'round';
      e.strokeStyle = 'rgba(235,245,255,.16)'; e.lineWidth = 0.7; e.beginPath(); path(world.coast); e.stroke();
      e.strokeStyle = 'rgba(255,236,200,.38)'; e.lineWidth = 0.8; e.setLineDash([3, 2]); e.beginPath(); path(world.borders); e.stroke(); e.setLineDash([]);
    }
    // Taiwan outlined so the site still reads
    if (world) { e.strokeStyle = 'rgba(138,255,221,.55)'; e.lineWidth = 1; e.beginPath(); path(world.taiwan); e.stroke(); }
  }
  function lookEl(p) {
    const d = [p[0] - SITE[0], p[1] - SITE[1], p[2] - SITE[2]];
    return Math.asin(dot(d, site.up) / Math.hypot(d[0], d[1], d[2])) / D2R;
  }
  function positionAt(s, t) {
    let best = s.recs[0];
    for (const r of s.recs) if (Math.abs(t - r.rel) < Math.abs(t - best.rel)) best = r;
    return GnssOrbit.position(best.eph, t - best.rel);
  }
  function draw(now) {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (earth && earth.width && earth.height) ctx.drawImage(earth, 0, 0, W, H);
    const nk = project(SITE);
    // Real satellites above NKUST now (the clock runs SPEED× on the ephemeris day; 1 is real time).
    const t = data ? GnssOrbit.wrap(data, t0 + (reduced ? 0 : (now / 1000) * SPEED)) : 0;
    const above = sats.map(s => {
      const p = positionAt(s, t);
      return { s, p, el: lookEl(p), q: project(p) };
    }).filter(o => o.el > 12);
    const seen = above.filter(o => o.q.y > 14 && o.q.x > 14 && o.q.x < W - 14).sort((a, b) => b.el - a.el).slice(0, MAX);
    seen.forEach(({ s, q }, i) => {
      const col = colourOf(s);
      ctx.setLineDash([3, 5]); ctx.lineDashOffset = -(now / 60) % 8;
      ctx.strokeStyle = col + '88'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(q.x, q.y); ctx.lineTo(nk.x, nk.y); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = col; ctx.fillRect(q.x - 5, q.y - 3.5, 10, 7);
      ctx.globalAlpha = 0.75; ctx.fillRect(q.x - 15, q.y - 2, 8, 4); ctx.fillRect(q.x + 7, q.y - 2, 8, 4); ctx.globalAlpha = 1;
      ctx.fillStyle = '#e6eef8'; ctx.font = "600 10px 'JetBrains Mono',Consolas,monospace"; ctx.textAlign = 'center';
      ctx.fillText(s.prn, q.x, q.y - 9);
    });
    // NKUST receiver.
    const pulse = reduced ? 0 : (now / 1400) % 1;
    ctx.strokeStyle = `rgba(138,255,221,${1 - pulse})`; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.arc(nk.x, nk.y, 6 + pulse * 18, 0, Math.PI * 2); ctx.stroke();
    ctx.fillStyle = '#8affdd'; ctx.beginPath(); ctx.arc(nk.x, nk.y, 4, 0, Math.PI * 2); ctx.fill();
    ctx.font = "700 11px 'Noto Sans TC',sans-serif"; ctx.textAlign = 'left'; ctx.fillStyle = '#e6fff8';
    ctx.fillText(document.documentElement.lang === 'en' ? 'Asia · Kaohsiung' : '亞洲・高雄', nk.x + 9, nk.y + 4);
    if (sats.length) {
      const g = seen.filter(o => o.s.sys === 'G').length, c = seen.length - g;
      if (labelEl) {
        // The count covers every satellite above 12°, including any that fall outside the drawing.
        const ag = above.filter(o => o.s.sys === 'G').length, ac = above.length - ag;
        const en = document.documentElement.lang === 'en';
        const text = en ? `Ephemeris ${day} · above 12° in Asia · Kaohsiung now: GPS ${ag} · BeiDou MEO/IGSO ${ac}` : `${day} 廣播星曆 · 亞洲・高雄 此刻仰角 12° 以上：GPS ${ag} 顆 · 北斗（MEO、IGSO）${ac} 顆`;
        if (labelEl.textContent !== text) labelEl.textContent = text;
      } else {
        ctx.textAlign = 'right'; ctx.fillStyle = 'rgba(200,220,240,.75)'; ctx.font = "600 10px Orbitron,sans-serif";
        ctx.fillText(`${day} · GPS ${g} · BDS ${c}`, W - 6, H - 8);
      }
    }
  }
  let last = 0;
  // The loop sleeps while the globe is off screen or the tab is hidden, and wakes when it is back.
  let running = false;
  function frame(now) {
    if (!visible || document.hidden) { running = false; return; }
    if (now - last > 120) { last = now; draw(now); }
    requestAnimationFrame(frame);
  }
  const wake = () => { if (!running && visible && !document.hidden) { running = true; requestAnimationFrame(frame); } };
  new IntersectionObserver(e => { visible = e[0].isIntersecting; wake(); }).observe(canvas);
  document.addEventListener('visibilitychange', wake);
  new ResizeObserver(() => { layout(); paintEarth(); draw(performance.now()); }).observe(canvas);
  layout(); paintEarth();
  (GnssOrbit.json ? GnssOrbit.json(WORLD_URL) : fetch(WORLD_URL).then(r => r.json())).then(topo => {
    const obj = topo.objects.countries;
    world = {
      land: topojson.merge(topo, obj.geometries),
      coast: topojson.mesh(topo, obj, (a, b) => a === b),
      borders: topojson.mesh(topo, obj, (a, b) => a !== b),
      taiwan: topojson.feature(topo, { type: 'GeometryCollection', geometries: obj.geometries.filter(g => g.id === '158') }),
    };
    paintEarth();
    buildTexture();
  }).catch(() => {});
  let day = '';
  GnssOrbit.latest(DATA_BASE).then(json => {
    data = json;
    day = data.date;
    sats = Object.entries(data.sats).map(([prn, list]) => {
      const sys = prn[0], prnNum = Number(prn.slice(1));
      return { prn, sys, recs: list.map(([rel, ...values]) => ({ rel, eph: GnssOrbit.fromRecord(sys, prnNum, values) })) };
    }).filter(s => s.recs[0].eph.kind !== 'GEO');   // the platform's BeiDou signals cover MEO and IGSO
    // Start at the time of day it is now, on the ephemeris day.
    const d = new Date();
    t0 = (d.getUTCHours() * 3600 + d.getUTCMinutes() * 60 + d.getUTCSeconds() + 18) % 86400;
  }).catch(() => {});
  wake();
})();
