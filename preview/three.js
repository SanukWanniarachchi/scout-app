/* Green, Kettle and Ronin: a few rendered parts each, moved by the same springs as the crew (crew.js), with faces drawn live.
   A round part has 49 pictures from left to right; turning his head only picks another picture. Units as in crew.js: feet at y = 222, middle at x = 120. */
(() => {
const { sin, cos, abs, min, max, PI, floor, sqrt, round, hypot, exp, pow } = Math, { clamp, ease, GROUND, FOOT, tool } = Trio, { mul, go, about, place, mark, line, BIT } = tool;
const U = 78, MX = 120, MY = 132.3, N = 49, MOST = .6, ST = sin(.069), CT = cos(.069), LIT = '#ffdf9f', DOT = '#fffaf0';
const BREATH = { w: 208, h: 160, cols: 8, n: 48, fps: 20, size: 1.2 }, HOLES = []; for (let c = 0; c < 6; c++) for (const up of [0, 1]) HOLES.push([(c < 3 ? -.36 : .36) + (c % 3 - 1) * .15, -.32 + up * .17, c, up]); // the film made by tools/bake_steam.py, and where the holes are
Trio.look = { green: '3', kettle: '3', ronin: '3' };
// a point on him (figure units, z towards you), seen when he is turned by q
const spot = (x, y, z, q) => { const X = x * cos(q) + z * sin(q), Z = z * cos(q) - x * sin(q); return [MX + X * U, MY - (y * CT - Z * ST) * U, Z]; };
const turnOf = (v, extra = 0) => clamp(v.ny * .4 + v.cy * .16 + extra, -MOST, MOST);
// between two pictures they blend evenly, so a slow turn never sticks and then jumps
function pictures(q) { const f = (q / MOST + 1) / 2 * (N - 1), i = min(N - 1, floor(f)), r = clamp(f - i, 0, 1), n = min(N - 1, i + 1); return { i: r > .97 ? n : i, n: r > .03 && r <= .97 ? n : -1, r, q: ((i + r) / (N - 1) * 2 - 1) * MOST }; }

class Figure extends Trio.Actor {
  solve(dt) {
    const v = this.v, o = this.o = {}, roll = this.roll ? ease(this.roll) * PI * 2 : 0, q = o.q = this.settle(turnOf(v, this.drag || 0), dt), ron = this.kind === 'ronin', pot = this.kind === 'kettle';
    const root = o.root = mul(about(MX, GROUND, v.rot, v.sc * (1 - v.sq * .55), v.sc * (1 + v.sq), v.x, -v.y), about(MX, MY, roll)), body = o.body = mul(root, about(MX, 205, 0, 1 - v.breath * .004, 1 + v.breath * .011, v.bx, v.by));
    const head = o.head = mul(body, about(MX, MY + 20, (v.br + v.hr) * .85, 1, 1, v.hx + v.ny * 1.2, v.hy * .55));
    const hp = go(head, MX, MY - 47), lag = this.swing('hat', hp[0], hp[1], dt, { k: 160, z: .42, pull: .0006, most: .13 }); o.hat = mul(head, about(MX, MY - (pot ? 31 : 47), lag * (pot ? .5 : 1) + v.ny * .02, 1, 1, v.ny * (ron ? .8 : 1.4), v.nx * (pot ? .6 : 3) - v.u * (ron ? 15 : 26) - max(0, abs(v.breath) - 1) * 1.5));
    if (pot) { const k = go(o.hat, MX, MY - 68), w = this.sw.plume, s = this.sw.tip;
      // the plume stands up, so the air pushes it back: it streams behind him, lifts when he drops and is pressed down when he jumps. The tip is softer and comes after
      const a = this.swing('plume', k[0], k[1], dt, { k: 105, z: .24, pull: -.0016, most: .42, rest: w ? clamp(w.vy * -.0011, -.3, .3) : 0 }), b = this.swing('tip', k[0], k[1], dt, { k: 58, z: .17, pull: -.0032, most: .7, rest: .035 * sin(this.t * 1.5) + (s ? clamp(s.vy * -.0024, -.6, .6) : 0) });
      o.plume = mul(o.hat, about(MX, MY - 68, clamp(a, -.6, .6))); o.bend = clamp(b, -.8, .8) * 40; this.glow(dt); this.breathe(dt, go(head, MX, 104)); }
    if (this.kind === 'green') { const h = spot(.66, -.25, .6, q), g = go(head, h[0], h[1]), a = this.swing('bag', g[0], g[1], dt, { k: 80, z: .22, pull: .004, most: .7 }); o.bag = mul(head, about(h[0], h[1], a)); }
    for (const s of ['R', 'L']) { const k = s === 'R' ? 1 : -1, T = [MX + k * v[s + 'X'] + sin(q) * 22, v[s + 'Y']]; o['T' + s] = o['E' + s] = o['grip' + s] = T; this.wrist(s, k, dt); o['hand' + s] = mul(body, place(0, 0, T[0], T[1], 0)); o['foot' + s] = mul(root, place(0, 0, MX + k * (25.7 + v[s + 'FX']) + sin(q) * 11, 212.7 - v[s + 'FY'], k * v[s + 'FA'])); }
  }
  // Kettle's twelve holes, six on each side: a fire inside that shows what he is saying, or how far he is with a job
  glow(dt) {
    const t = this.t, id = this.v.sign > .2 ? this.held.S : null, all = this.lamps = this.lamps || HOLES.map(() => 0), job = this.mood === 'work';
    HOLES.forEach((h, i) => { const c = h[2], up = h[3]; let b = 0; if (job) b = clamp(this.prog * 12 - c * 2 - up, 0, 1) * (.85 + .15 * sin(t * 7 + i)); else if (id === 'sound') b = clamp((this.voice * (.5 + .6 * abs(sin(t * 6 + c * 1.1))) - up * .38) * 2.4, .06, 1); else if (id === 'dots') b = max(0, sin(t * 5 - c * .9)); else if (id === 'yes' || id === 'star') b = .75 + .25 * sin(t * 8 - abs(c - 2.5) * 1.3); else if (id === 'stop') b = sin(t * 9) > 0 ? 1 : .15; else if (id === 'no') b = .2 + .12 * sin(t * 2 + i); else if (id === 'what') b = max(.12, sin(t * 3.4 - c * .8 - up));
      all[i] += (b - all[i]) * (1 - exp(-dt * (b > all[i] ? 16 : 7))); });
  }
  // one breath of steam when his lid opens, and no more until it has been shut for a moment
  breathe(dt, at) {
    const u = this.v.u, all = this.breaths = this.breaths || []; this.shut = u < .12 ? (this.shut ?? 1) + dt : 0; if (this.shut > .8) this.full = true;
    if (u > .3 && this.full && this.age > .05) { this.full = false; all.push({ t: 0, x: at[0], y: at[1], s: .62, far: 0 }); }
    for (const b of all) { b.t += dt; const x = this.vx * 45 * dt, y = this.vy * 45 * dt; b.x -= x; b.y += y; b.far += hypot(x, y); if (b.t < .35) b.s = max(b.s, min(1, u)); } if (all[0] && all[0].t > BREATH.n / BREATH.fps) all.shift();
  }
  // two pictures only mix while he turns; once he slows down he slides onto the nearest one, so he is never blurred at rest
  settle(q, dt) {
    const one = 2 * MOST / (N - 1), f = q / one, s = this.rest = this.rest || { f, e: 0 }, slow = abs(f - s.f) < 1.5 * dt; s.f = f;
    s.e += ((slow ? round(f) - f : 0) - s.e) * (1 - exp(-dt * 7)); return clamp((f + s.e) * one, -MOST, MOST);
  }
  // His hands are blobs. When a gesture needs fingers they grow out of the blob, and shrink back into it before another gesture
  wrist(s, k, dt) {
    this.wr = this.wr || {}; const w = this.wr[s] = this.wr[s] || { kind: 'open', g: 0, a: 0 }, want = this.hand[s], on = want === 'open' || want === 'point' || want === 'thumb';
    if (on && (want === w.kind || w.g < .02)) { w.kind = want; w.a = this.v[s + 'A']; w.g = min(1, w.g + dt / .13); } else w.g = max(0, w.g - dt / .09);
  }
}
Trio.Actor = Figure;

/* ---------- pictures ---------- */
// Only the look and the size on screen are loaded, and away from the page's own work, so nothing stutters. Until a new look is ready he keeps the old one.
const sheets = {}, SIZES = [2, 1, .5, .25], worn = {};
function picture(url, w, h) {
  const o = { resizeWidth: w, resizeHeight: h, resizeQuality: 'high' };
  if (location.protocol !== 'file:') return fetch(url).then(r => { if (!r.ok) throw new Error(url); return r.blob(); }).then(b => createImageBitmap(b, o));
  const im = new Image(); im.src = url; return im.decode().then(() => createImageBitmap(im, o));
}
function sheet(kind, look, need) {
  const A = THREE_ATLAS[kind], s = sheets[kind + '-' + look] || (sheets[kind + '-' + look] = {}); let k = SIZES[0]; for (const q of SIZES) if (q >= need * .8) k = q;
  if (!s[k]) { s[k] = { at: null }; const get = n => picture(`three/${kind}-${look}.webp`, Math.ceil(A.w * k / A.k), Math.ceil(A.h * k / A.k)).then(b => s[k].at = [k, b], () => n < 5 && setTimeout(get, 200 * (n + 1), n + 1)); get(0); }
  return s[k].at || Object.values(s).find(q => q.at)?.at || null;
}
let film = null; function steam() { if (!film) { film = { im: null }; const get = n => picture('three/steam.webp', BREATH.w * BREATH.cols, BREATH.h * Math.ceil(BREATH.n / BREATH.cols)).then(b => film.im = b, () => n < 5 && setTimeout(get, 200 * (n + 1), n + 1)); get(0); } return film.im; }
function dressed(kind, look, need) { const now = sheet(kind, look, need); if (now) { worn[kind] = look; return now; } return worn[kind] ? sheet(kind, worn[kind], need) : null; }
class Pen {
  set(g, kind, sh, base) { this.g = g; this.sh = sh; this.A = THREE_ATLAS[kind]; this.parts = this.A.parts; this.f = sh[0] / this.A.k; this.base = base; return this; }
  at(m) { const q = this.now = mul(this.base, m); this.g.setTransform(q[0], q[1], q[2], q[3], q[4], q[5]); return this; }
  put(name, n = 0, x = 0, y = 0) { const p = this.parts[name], f = this.f, c = p.at[n] || p.at[0], K = this.A.k; this.g.drawImage(this.sh[1], c[0] * f, c[1] * f, p.w * f, p.h * f, p.x + x, p.y + y, p.w / K, p.h / K); return this; }
  round(name, pic, x = MX, y = MY) { this.put(name, pic.i, x, y); if (pic.n >= 0) { const a = this.g.globalAlpha; this.g.globalAlpha = a * pic.r; this.put(name, pic.n, x, y); this.g.globalAlpha = a; } return this; }
  // a picture that bends more and more towards its end, in slices that join up. by: how far the tip moves down
  bent(name, pic, by) {
    if (abs(by) < .3) return this.round(name, pic); const g = this.g, f = this.f, K = this.A.k, p = this.parts[name], n = 8, X = p.x + MX, Y = p.y + MY, W = p.w / K, H = p.h / K, x0 = MX + 3, m = g.globalAlpha, T = this.now, one = (X + W - x0) / n, down = i => by * pow(max(0, i) / n, 1.7); let x = x0;
    for (let i = -1; i < n; i++) { const l = i < 0 ? X : x0 + i * one, w = i < 0 ? x0 - X : one, slope = i < 0 ? 0 : (down(i + 1) - down(i)) / one, sx = sqrt(max(.3, 1 - slope * slope)), more = i < n - 1 ? 1 : 0, at = i < 0 ? l : x, M = mul(T, [sx, slope, 0, 1, at, i < 0 ? 0 : down(i)]); g.setTransform(M[0], M[1], M[2], M[3], M[4], M[5]); if (i >= 0) x += one * sx;
      for (const [q, a] of [[pic.i, 1], [pic.n, pic.r]]) if (q >= 0) { const c = p.at[q]; g.globalAlpha = m * a; g.drawImage(this.sh[1], c[0] * f + (l - X) * K * f, c[1] * f, (w + more) * K * f, p.h * f, 0, Y, w + more, H); } } g.globalAlpha = m; return this;
  }
  // the nearest of 16 lit pictures, turned the last few degrees, so a hand moves smoothly and the light stays put. k: 1 on your right, -1 on your left
  hand(m, w, k) {
    const t = w.g - 1, big = .45 + .75 * (1 + 2.2 * t * t * t + 1.2 * t * t); this.at(m).put('blob'); if (w.g < .02) return this;
    if (w.kind === 'thumb') return this.at(mul(m, about(0, 0, 0, big))).put('thumb', k > 0 ? 1 : 0);
    const step = PI / 8, n = round(k * w.a / step); return this.at(mul(m, about(0, 0, n * step - k * w.a, big))).put(w.kind, (n % 16 + 16) % 16 + (k < 0 ? 16 : 0));
  }
}

/* ---------- Green's face: 18 x 12 dots that can show anything ---------- */
const SIGNS = { yes: ['........', '.......#', '......##', '#....##.', '##..##..', '.####...', '..##....', '........'], no: ['##....##', '###..###', '.######.', '..####..', '..####..', '.######.', '###..###', '##....##'], stop: ['...##...', '...##...', '...##...', '...##...', '...##...', '........', '...##...', '...##...'], what: ['..####..', '.##..##.', '.....##.', '....##..', '...##...', '...##...', '........', '...##...'], star: ['...##...', '...##...', '########', '.######.', '..####..', '.######.', '.##..##.', '.#....#.'], heart: ['.##..##.', '########', '########', '########', '.######.', '..####..', '...##...', '........'], bag: ['..####..', '..#..#..', '########', '########', '###..###', '########', '########', '........'] };
function dotted(a, i, j) { // how bright one dot is, for a sign that moves
  const id = a.held.S, t = a.t; if (id === 'sound') { const h = .6 + 5.6 * a.voice * (.35 + .65 * abs(sin(t * 6 + i * .85) * cos(t * 2.3 + i * .37))); return abs(i + .5) < 7.6 && (i & 1) === 0 && abs(j + .5) < h ? 1 : 0; }
  if (id === 'dots') { for (let n = -1; n < 2; n++) { const x = n * 4, y = 1.6 * max(0, sin(t * 5 - n * .9)); if (hypot(i + .5 - x, j + .5 - y) < 1.35) return 1; } return 0; }
  if (id === 'game') { const w = abs(((t * 9) % 28) - 14) - 7, h = abs(((t * 6.4) % 16) - 8) - 4; if (abs(i + .5 - w) < .9 && abs(j + .5 - h) < .9) return 1; if ((i === -9 || i === 8) && abs(j + .5 - h * .8) < 2) return 1; return 0; }
  if (id === 'arrow') { const d = a.aim[0] < 0 ? -1 : 1, x = (i + .5) * d - ((t * 7) % 5) + 2.5, y = abs(j + .5); return y < 4.2 && abs(((x + y) % 5 + 5) % 5) < 1.5 ? 1 : 0; }
  const s = SIGNS[id]; return s && s[3 - j]?.[i + 4] === '#' ? 1 : 0;
}
function faceDots(g, a, v, q, dy) {
  const open = clamp(v.eo, 0, 1.3), arc = v.es > .5, whole = n => round(n / .062) * .062, lx = whole(v.lx * .085), ly = whole(-v.ly * .06 - dy), // his eyes move by whole dots, so they keep their shape
     paths = [new Path2D(), new Path2D()], sign = v.sign; let any = 0;
  for (let j = -6; j < 6; j++) for (let i = -9; i < 9; i++) {
    const x = (i + .5) * .062, y = (j + .5) * .062; if (abs(x) > .56 || abs(y) > .34) continue; const pick = abs(sin(i * 12.99 + j * 78.2) * 437.5) % 1; let b = 0;
    if (a.held.S && sign > .12 + pick * .7) b = dotted(a, i, j);
    else {
      const X = x - lx, Y = y - ly, ex = abs(X) - .248, ey = Y - .075, s = X < 0 ? -1 : 1;
      if (arc) { const e = abs(ex), to = e < .06 ? .08 : e < .122 ? .018 : -.044; b = e < .16 && abs(ey - to) < .032 ? 1 : 0; } else if (open < .2) b = abs(ey + .01) < .033 && abs(ex) < .11 ? .9 : 0;
      else { const d = hypot(ex / .108, ey / (.16 * open)); b = d < 1 ? 1 : 0; if (abs(v.ea) > .1) { const lid = .15 * open - abs(v.ea) * .11 + (v.ea > 0 ? ex : -ex) * 1.1 * abs(v.ea); if (ey > lid) b = 0; } }
      if (v.w > .4) { const r = floor((i + 7) / 14 * 100) / 100; if (j === -4 && i >= -7 && i < 7) b = r < a.prog ? 1 : .3; } // a row that fills up while he works
      else { const mw = .17 + .02 * v.ms, mo = clamp(v.mo, 0, 1), mid = -.21 + 3.4 * v.ms * X * X - .035 * v.ms; if (abs(X) < mw) { if (mo < .12) { if (abs(Y - mid) < .034) b = 1; } else { const h = .05 + mo * .13, c = -.19; const e = hypot(X / (mw * .85), (Y - c) / h); if (e < 1.05) b = 1; } } }
    }
    if (b < .1) continue; const p = spot(x, y, sqrt(max(.01, .837 - x * x - y * y)), q), z = max(.2, p[2] / .915), P = paths[b > .6 ? 0 : 1]; P.moveTo(p[0] + 2.05 * z, p[1]); P.ellipse(p[0], p[1], 2.05 * z, 2.05, 0, 0, 7); any++;
  }
  if (!any) return; g.fillStyle = DOT; g.fill(paths[0]); g.globalAlpha = .34; g.fill(paths[1]); g.globalAlpha = 1;
}
/* ---------- the glowing eyes in Kettle's slot and under Ronin's helmet ---------- */
function lamp(g, x, y, w, h, s, v) { // s: 1 for his left eye, on your right
  const open = clamp(v.eo, 0, 1.3); g.fillStyle = g.strokeStyle = LIT; g.beginPath();
  if (v.es > .5) { g.moveTo(x - w * 1.05, y + h * .4); g.quadraticCurveTo(x, y - h * 1.05, x + w * 1.05, y + h * .4); return line(g, w * .55, LIT); }
  if (open < .16) { g.moveTo(x - w, y + h * .1); g.quadraticCurveTo(x, y + h * .4, x + w, y + h * .1); return line(g, w * .42, LIT); }
  const c = clamp(v.ea, -1, 1), H = h * open; if (abs(c) > .06) { g.save(); const top = y - H * (1.05 - abs(c) * .75), e = w * 1.5, t = c * H * .6; g.moveTo(x - e, top + s * t); g.lineTo(x + e, top - s * t); g.lineTo(x + e, y + H * 1.4); g.lineTo(x - e, y + H * 1.4); g.closePath(); g.clip(); g.beginPath(); g.ellipse(x, y, w, H, 0, 0, 7); g.fill(); g.restore(); return; }
  g.ellipse(x, y, w, H, 0, 0, 7); g.fill();
}
// Kettle's signs are polished brass. They rise out of the pot and turn in the light; beads count the time while he thinks and dance to your voice
function brass(pen, a, id, s) {
  const e = min(1, s), t = a.t, base = mul(a.o.root, place(0, 0, 92 - 46 * e, 98 - 76 * e + 2.5 * sin(t * 2.3), .05 * sin(t * 1.9), 1.12 * s)), n = id === 'dots' ? 3 : id === 'sound' ? 5 : 0; if (!n) return pen.parts[id] && pen.at(base).put(id, round((sin(t * 1.5) + 1) * 12));
  for (let i = 0; i < n; i++) { const c = i - (n - 1) / 2, y = n === 3 ? -9 * max(0, sin(t * 5 - i * .9)) : -15 * a.voice * sin(t * 7 + i * 1.25); pen.at(mul(base, about(0, 0, 0, n === 3 ? 1 : .8, n === 3 ? 1 : .8, c * (n === 3 ? 21 : 15.5), y))).put('bead'); }
}
function fire(g, a, q) { HOLES.forEach((h, i) => { const b = a.lamps[i]; if (b < .04) return; const p = spot(h[0], h[1], sqrt(max(.02, .74 - h[0] * h[0])), q); g.globalAlpha = b; g.fillStyle = '#ff9d3c'; g.beginPath(); g.arc(p[0], p[1], 2.7, 0, 7); g.fill(); g.fillStyle = '#ffe2a6'; g.beginPath(); g.arc(p[0], p[1], 1.4, 0, 7); g.fill(); }); g.globalAlpha = 1; }
const FACE = {
  green(g, a, v, q) { faceDots(g, a, v, q, v.nx * .035); },
  kettle(g, a, v, q) { const z = x => sqrt(max(.02, .72 - x * x)); g.save(); g.beginPath(); for (let i = -10; i <= 10; i++) { const x = i * .062, p = spot(x, .3, z(x), q); g[i > -10 ? 'lineTo' : 'moveTo'](p[0], p[1]); } for (let i = 10; i >= -10; i--) { const x = i * .062, p = spot(x, .025, z(x), q); g.lineTo(p[0], p[1]); } g.closePath(); g.clip();
    for (const s of [-1, 1]) { const x = s * .315 + v.lx * .075, p = spot(x, .16 - v.ly * .035 - v.nx * .02, z(x), q), w = 8 * max(.25, p[2] / z(x)); lamp(g, p[0], p[1], w, 8.4, s, v); } g.restore(); },
  ronin(g, a, v, q) { const z = x => sqrt(max(.02, .74 - x * x)), dy = -v.ly * .035 - v.nx * .035; for (const s of [-1, 1]) { const x = s * .215 + v.lx * .07, p = spot(x, -.03 + dy, z(x), q); lamp(g, p[0], p[1], 6.7 * max(.25, p[2] / z(x)), 9.8, s, v); }
    const m = v.lx * .05, L = spot(m - .1, -.215 + dy, z(m - .1), q), R = spot(m + .1, -.215 + dy, z(m + .1), q), x = (L[0] + R[0]) / 2, y = (L[1] + R[1]) / 2, w = (R[0] - L[0]) / 2, o = clamp(v.mo, 0, 1); g.beginPath(); if (o < .1) { g.moveTo(L[0], y - v.ms * 2.4); g.quadraticCurveTo(x, y + v.ms * 5, R[0], y - v.ms * 2.4); line(g, 3, LIT); } else { g.fillStyle = LIT; g.ellipse(x, y + 1, w * (.62 + .3 * max(0, v.ms)), 2 + o * 7, 0, 0, 7); g.fill(); } },
};

/* ---------- things he holds that need more than one picture ---------- */
const THING = {
  blade(pen, a, g) { pen.put('rusty'); const y = 6 - a.prog * 112; g.save(); g.beginPath(); g.rect(-24, y, 48, 60 - y); g.clip(); pen.put('katana'); g.restore(); },
  sheet(pen, a) { if (a.held.C === 'sheet') return pen.put('sheet'); pen.put('sheet', 0, 0, -20); },
  glass(pen, a, g) { g.globalAlpha = .34; g.fillStyle = '#cfe9f5'; g.beginPath(); g.arc(0, -34.300, 20, 0, 7); g.fill(); g.globalAlpha = .75; g.beginPath(); g.arc(0, -34.300, 14.500, 3.5, 4.5); line(g, 2.4, '#fff'); g.globalAlpha = 1; pen.put('glass'); },
  fan(pen, a, g, v) { pen.put('fan'); const id = a.held.S; if (id && v.sign > .05) mark(g, id, 0, -39, 13 * v.sign, id === 'sound' || id === 'dots' ? '#34518c' : null, a); },
};
class Painter extends Trio.Painter {
  constructor(c) { super(c); this.pen = new Pen(); }
  draw(a, height, at, o = {}) {
    const g = this.g, s = height * this.k / 220, kind = a.kind, sh = dressed(kind, o.look || Trio.look[kind], s); if (!sh || a.v.sc < .02) return; const v = a.v; if (abs((a.drag || 0) - clamp(-(o.turn || 0) * .55, -MOST, MOST)) > .001) { a.drag = clamp(-(o.turn || 0) * .55, -MOST, MOST); a.solve(.0001); }
    const base = [s, 0, 0, s, at[0] * this.k + (height * 1.5 * this.k) / 2 - 120 * s, at[1] * this.k + height * 1.5 * this.k * (1 - FOOT) - GROUND * s], pen = this.pen.set(g, kind, sh, base), q = a.o, pic = pictures(q.q); g.imageSmoothingQuality = 'low'; g.globalAlpha = 1;
    const near = clamp(1 - (a.air || 0) * 1.3 - v.y / 130, 0, 1) * clamp(v.sc, 0, 1); if (near > .03) { pen.at([1, 0, 0, 1, v.x, 0]); g.fillStyle = '#0b0d16'; const flat = (o.look || Trio.look[kind]) === '7'; for (const [w, h, al] of flat ? [[66, 7, .26]] : [[80, 9, .08], [66, 7, .11], [50, 5, .15]]) { g.globalAlpha = al * near; g.beginPath(); g.ellipse(MX, 219, w * (.7 + near * .3), h, 0, 0, 7); g.fill(); } g.globalAlpha = 1; }
    // the steam goes behind the lid and, thinner, in front of it
    const blow = al => { const im = steam(); if (im) for (const b of a.breaths) { const f = b.t * BREATH.fps, i = floor(f), r = f - i, B = BREATH, z = B.size * (.8 + .2 * b.s); pen.at([1, 0, 0, 1, b.x, b.y]); for (const [n, w] of [[i, 1 - r], [i + 1, r]]) if (n < B.n && w > .02) { g.globalAlpha = al * w * b.s * max(0, 1 - b.far / 46); g.drawImage(im, n % B.cols * B.w, floor(n / B.cols) * B.h, B.w, B.h, -B.w * z / 2, -B.h * z, B.w * z, B.h * z); } g.globalAlpha = 1; } };
    const feet = () => { for (const S of ['L', 'R']) pen.at(q['foot' + S]).put('foot', pic.i); };
    if (kind === 'ronin') { const bare = a.held.R === 'katana' && v.RI > .3 || a.held.L === 'katana' && v.LI > .3 || a.held.C === 'blade' && v.pg > .3, k = -sin(pic.q) * 26; pen.at(mul(q.head, place(0, 0, MX - 80 + k, MY + 58, 1.07))).put('scabbard'); if (!bare) pen.at(mul(q.head, place(0, 0, MX + 84 + k, MY - 34, 1.07 + PI))).put('katana'); }
    if (kind === 'kettle') feet(); pen.at(q.head).round('body', pic); FACE[kind](g, a, v, pic.q); if (kind === 'kettle') fire(g, a, pic.q); else feet();
    if (kind === 'green') { pen.at(q.bag).round('bag', pic); pen.at(q.hat).round('hat', pic); } else if (kind === 'ronin') pen.at(q.hat).round('helmet', pic); else { blow(1); pen.at(q.hat).round('lid', pic); pen.at(q.plume).bent('plume', pic, q.bend); blow(.4); }
    if (kind === 'kettle' && a.held.S && v.sign > .03) brass(pen, a, a.held.S, v.sign);
    const thing = it => THING[it] ? THING[it](pen, a, g, v) : pen.put(it);
    if (v.pg > .02 && a.held.C) { pen.at(mul(q.body, place(0, 0, MX + v.pgx + sin(q.q) * 24, 172 + v.pgy, v.pgr, v.pg))); thing(a.held.C); }
    for (const S of ['L', 'R']) { const k = S === 'R' ? 1 : -1, it = a.held[S], T = q['T' + S], z = v[S + 'I']; if (it && z > .02) { pen.at(mul(q.body, place(0, 0, T[0], T[1], k * v[S + 'N'], z))); thing(it); } pen.hand(q['hand' + S], a.wr[S], k); }
    for (const f of a.fx) { const k = f.t / f.life; pen.at(about(f.x, f.y, f.r, f.s * min(1, f.t / .08 + .2))); g.translate(f.x, f.y); if (f.k === 'steam' || f.k === 'dust') { g.globalAlpha = .92 * (1 - k * k); g.scale(.34, .34); pen.put('puff'); } else if (f.k === 'sheet') { g.globalAlpha = 1 - k ** 6; pen.put('sheet'); } else BIT[f.k](g, f, k); g.globalAlpha = 1; }
  }
}
Trio.Painter = Painter; Trio.three = { spot, pictures, sheet, Pen, FACE, THING, LIT };
})();
