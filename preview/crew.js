/* The crew: flat painted pieces on a small skeleton that pass for solid figures.
   A pose is a list of numbers; springs carry every number to its new place, so nothing ever jumps. Units: a figure is about 220 tall, feet at y = 222, middle at x = 120. */
const Trio = (() => {
const { sin, cos, abs, min, max, PI, floor, sqrt, exp, atan2, hypot, sign, random } = Math;
const clamp = (v, a, b) => max(a, min(b, v)), mix = (a, b, t) => a + (b - a) * t, ease = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); }, RAD = PI / 180;
const SPAN = 3.3, FOOT = .13, GROUND = 222, LIMB = 24;
/* ---------- small flat matrices [a b c d e f] ---------- */
const mul = (m, n) => [m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3], m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5]], go = (m, x, y) => [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]];
// turn and stretch about (px, py), then move by (x, y)
const about = (px, py, r, sx = 1, sy = sx, x = 0, y = 0) => { const c = cos(r), s = sin(r); return [c * sx, s * sx, -s * sy, c * sy, px + x - c * sx * px + s * sy * py, py + y - s * sx * px - c * sy * py]; };
// put the point (px, py) of a piece at (x, y)
const place = (px, py, x, y, r, sx = 1, sy = sx) => about(px, py, r, sx, sy, x - px, y - py);
/* ---------- a pose ---------- */
const BASE = { x: 0, y: 0, rot: 0, sq: 0, sc: 1, bx: 0, by: 0, br: 0, hx: 0, hy: 0, hr: 0, lx: 0, ly: 0, ny: 0, nx: 0, cy: 0, breath: 0, eo: 1, es: 0, ea: 0, mo: 0, ms: .35, bw: 0, ba: 0, pg: 0, pgx: 0, pgy: 0, pgr: 0, sign: 0, u: 0, w: 0, heat: 0,
  RX: 50, RY: 188, RA: 0, RW: 0, RI: 0, RN: 0, RFX: 0, RFY: 0, RFA: 0, LX: 50, LY: 188, LA: 0, LW: 0, LI: 0, LN: 0, LFX: 0, LFY: 0, LFA: 0 };
const KEYS = Object.keys(BASE), STIFF = { eo: 900, es: 700, mo: 900, lx: 320, ly: 320, RX: 210, RY: 210, LX: 210, LY: 210, pg: 260, RI: 420, LI: 420, sign: 260, u: 220 }, LOOSE = { eo: 1, es: 1, mo: 1, RI: 1, LI: 1, pg: .8, u: .62, sign: .6 };
// pictures a second once a calm task is under way; quick moves and the first half second get 60
const CALM = { idle: 24, read: 30, think: 30, listen: 30, talk: 30, work: 30, bag: 30, ask: 30, warn: 30, fail: 30, point: 30 };
class Actor {
  constructor(kind, opts = {}) {
    this.kind = kind; this.act = Trio.acts[kind]; this.v = Object.assign({}, BASE); this.d = {}; KEYS.forEach(k => this.d[k] = 0);
    Object.assign(this, { t: opts.t ?? random() * 9, age: 0, mood: 'idle', until: 0, next: 'idle', look: null, voice: 0, prog: 0, calm: !!opts.calm, alive: opts.alive !== false, blink: 0, quirk: null, vx: 0, vy: 0, stride: 0, aim: [1, .2], bagOpen: 0, extra: {}, energy: 1, air: 0, fx: [], sw: {}, was: {}, held: { R: null, L: null, C: null, S: null }, want: {}, hand: { R: 'fist', L: 'fist' }, ticks: {}, elbow: {} });
    this.blinkAt = this.t + 1.5; this.glance = [0, 0]; this.glanceAt = this.t + 1; this.quirkAt = this.t + 5 + random() * 5; for (let i = 0; i < 90; i++) this._step(1 / 60); this.fx = []; this.solve(1 / 60);
  }
  feel(mood, seconds, then) { if (!this.act[mood]) mood = 'idle'; if (mood !== this.mood) { this.from = this.mood; this.age = 0; this.ticks = {}; this.quirk = null; this.quirkAt = this.t + 6 + random() * 8; if (this.mood === 'sleep') this.blink = .25; } this.mood = mood; this.until = seconds ? this.t + seconds : 0; this.next = then || 'idle'; }
  kick(k, v) { if (k in this.d) this.d[k] += v * (k === 'y' ? 60 : 1); }
  fps() { const m = this.mood; if (this.wr) return m === 'sleep' ? 30 : 60; if (m === 'sleep') return this.energy > 3 ? 30 : 15; return CALM[m] && !(this.age < .5) && !this.quirk ? CALM[m] : 60; }
  // true once each time another "gap" seconds have gone by in this act
  every(name, gap, late = 0) { const n = floor((this.age - late) / gap), was = this.ticks[name] ?? -1; this.ticks[name] = n; return n >= 0 && n !== was; }
  puff(k, x, y, o = {}) { if (this.fx.length < 26) this.fx.push(Object.assign({ k, x, y, vx: 0, vy: -30, g: 0, life: 1, s: 1, r: 0, vr: 0, grow: 0 }, o, { t: 0 })); }
  step(dt) { dt = min(dt, .1); const n = max(1, Math.ceil(dt / .0112)); let e = 0; for (let i = 0; i < n; i++) e = this._step(dt / n); this.energy = e * .1; for (const f of this.fx) { f.t += dt; f.vy += f.g * dt; f.x += f.vx * dt; f.y += f.vy * dt; f.r += f.vr * dt; f.s += f.grow * dt; } this.fx = this.fx.filter(f => f.t < f.life); this.solve(dt); }
  _step(dt) {
    this.t += dt; this.age += dt; const t = this.t, a = this.act; if (this.until && t > this.until) this.feel(this.next);
    const p = Object.assign({ stiff: 1 }, BASE); this.want = { R: null, L: null, C: null, S: null }; p.k = { R: 'fist', L: 'fist' }; a.stand(p, this, t); const awake = this.mood !== 'sleep' && this.mood !== 'held';
    if (this.mood === 'idle') {
      if (this.quirk) { const q = a.quirks[this.quirk[0]], s = t - this.quirk[1]; if (s > q[0]) { this.quirk = null; this.quirkAt = t + 6 + random() * 9; } else { const keep = this.age; this.age = s; q[1](p, this, s, t); this.age = keep + 0; } }
      else if (this.alive && !this.calm && t > this.quirkAt) { const l = Object.keys(a.quirks); let k = l[floor(random() * l.length)]; if (k === this.lastQuirk) k = l[(l.indexOf(k) + 1) % l.length]; this.lastQuirk = k; this.quirk = [k, t]; this.ticks = {}; }
      if (this.alive && !this.look && !this.quirk) { if (t > this.glanceAt) { const home = random() < .45; this.glance = home ? [0, 0] : [random() * 1.6 - .8, random() * .9 - .4]; this.glanceAt = t + .8 + random() * 3; if (!home && random() < .3) this.blink = .13; } p.lx += this.glance[0]; p.ly += this.glance[1]; p.ny += this.glance[0] * .5; p.nx += this.glance[1] * .3; }
    } else a[this.mood](p, this, this.age, t);
    if (this.look && awake && !p.own) { const k = this.look[2] ?? 1; p.lx = this.look[0] * k; p.ly = this.look[1] * k; p.ny += this.look[0] * .75 * k; p.nx += this.look[1] * .5 * k; p.cy += this.look[0] * .3 * k; p.hr += this.look[0] * .035 * k; }
    if (this.alive && t > this.blinkAt) { this.blink = .12; this.blinkAt = t + (random() < .18 ? .26 : 1.9 + random() * 3.6); } if (this.blink > 0) { this.blink -= dt; p.eo = min(p.eo, .04); }
    for (const k in this.extra) p[k] = (p[k] || 0) + this.extra[k];
    // a thing in a hand shrinks away before another one takes its place
    for (const [q, key] of [['R', 'RI'], ['L', 'LI'], ['C', 'pg'], ['S', 'sign']]) { const w = this.want[q]; if (w && w !== this.held[q]) { if (this.v[key] < .06) { this.held[q] = w; } else p[key] = -.15; } else if (!w) p[key] = 0; if (w === this.held[q] && w && p[key] === 0) p[key] = 1; }
    if (this.roll) { this.roll += dt / .62; if (this.roll >= 1) this.roll = 0; }
    for (const q of ['RN', 'LN', 'RA', 'LA']) { const gap = this.v[q] - p[q]; if (abs(gap) > 4.4) this.v[q] -= sign(gap) * PI * 2; } // the short way round
    let e = 0; const v = this.v, d = this.d; for (const k of KEYS) { let s = (STIFF[k] || 150) * p.stiff; const z = LOOSE[k] || .74; if (s > 950) s = 950; d[k] += ((p[k] - v[k]) * s - d[k] * 2 * z * sqrt(s)) * dt; v[k] += d[k] * dt; e += abs(d[k]) * (abs(BASE[k]) > 30 || 'xyby'.includes(k) || k.includes('F') && !k.includes('FA') ? .02 : 1); }
    if (v.RI < 0) v.RI = d.RI = 0; if (v.LI < 0) v.LI = d.LI = 0; if (v.pg < 0) v.pg = d.pg = 0; if (v.sign < 0) v.sign = d.sign = 0;
    this.hand = p.k; this.stride += abs(this.vx) * dt * 5.2; return e;
  }
  // a hanging thing: trails behind the movement of its hook, then swings out
  swing(name, x, y, dt, { k = 90, z = .22, pull = .006, rest = 0, most = 1 } = {}) { const s = this.sw[name] = this.sw[name] || { a: rest, v: 0, x, y, vx: 0, vy: 0 }; const m = 1 - exp(-dt * 18); s.vx += (clamp((x - s.x) / dt + this.vx * 100, -600, 600) - s.vx) * m; s.vy += (clamp((y - s.y) / dt - this.vy * 100, -600, 600) - s.vy) * m; s.x = x; s.y = y; const n = max(1, Math.ceil(dt / .012)), h = dt / n; for (let i = 0; i < n; i++) { s.v += ((clamp(s.vx * pull, -most, most) + rest - s.a) * k - s.v * 2 * z * sqrt(k)) * h; s.a += s.v * h; } return clamp(s.a, -1.7, 1.7); }
  solve(dt) { // where every bone is
    const v = this.v, o = this.o = {}, roll = this.roll ? ease(this.roll) * PI * 2 : 0; const root = o.root = mul(about(120, GROUND, v.rot, v.sc * (1 - v.sq * .55), v.sc * (1 + v.sq), v.x, -v.y), about(120, 128, roll));
    const body = o.body = mul(root, about(120, 200, v.br, 1 - abs(v.cy) * .04, 1 + v.breath * .012, v.bx, v.by)); o.head = mul(body, about(120, 152, v.hr, 1 - abs(v.ny) * .03, 1, v.hx + v.ny * 1.6, v.hy - v.breath * .9));
    for (const s of ['R', 'L']) {
      const k = s === 'R' ? 1 : -1, T = [120 + k * v[s + 'X'], v[s + 'Y']], S = [120 + k * 31 + v.cy * 2.5, 155 - v.breath * .8]; let dx = T[0] - S[0], dy = T[1] - S[1]; const reach = clamp((hypot(dx, dy) - 40) / 40, 0, 1) * .16; S[0] += dx * reach; S[1] += dy * reach; dx = T[0] - S[0]; dy = T[1] - S[1]; let L = max(hypot(dx, dy), 3); const l = max(LIMB, L / 1.96), most = l * 1.96; L = min(L, most);
      const base = atan2(dy, dx), bend = Math.acos(clamp(L / (2 * l), -1, 1)); let e = base + bend * k; const was = this.elbow[s]; if (was !== undefined) { const gap = atan2(sin(e - was), cos(e - was)); e = was + clamp(gap, -15 * dt, 15 * dt); } this.elbow[s] = e; const E = [S[0] + cos(e) * l, S[1] + sin(e) * l]; const out = (P, Q) => atan2(-(Q[0] - P[0]), Q[1] - P[1]);
      const ra = out(S, E), rf = out(E, T), want = -k * v[s + 'A'], wr = rf + atan2(sin(want - rf), cos(want - rf)) * clamp(v[s + 'W'], 0, 1); o['S' + s] = S; o['E' + s] = E; o['T' + s] = T; o['arm' + s] = mul(body, place(120, 97, S[0], S[1], ra, 1, l / LIMB)); o['pad' + s] = mul(body, place(120, 100, S[0], S[1], ra * .55)); o['fore' + s] = mul(body, place(120, 99, E[0], E[1], rf, 1, clamp(hypot(T[0] - E[0], T[1] - E[1]) / LIMB, .45, 2))); o['hand' + s] = mul(body, place(120, 100, T[0], T[1], wr)); o['grip' + s] = [T[0] - sin(wr) * 10, T[1] + cos(wr) * 10];
      const ank = [120 + k * (18 + v[s + 'FX']), 204 - v[s + 'FY']], hip = go(about(120, 200, v.br, 1, 1, v.bx, v.by), 120 + k * 15, 194), far = hypot(ank[0] - hip[0], ank[1] - hip[1]); o['foot' + s] = mul(root, place(118, 100, ank[0], ank[1], k * v[s + 'FA'])); o['leg' + s] = mul(root, place(120, 122, ank[0], ank[1] + 3, atan2(-(ank[0] - hip[0]), max(6, ank[1] - hip[1])), 1, max(1, far / 25)));
    }
    Trio.looks[this.kind].hang?.(this, o, dt);
  }
}
/* ---------- painting ---------- */
const sheets = {}; function sheet(kind, need) { // the picture of all his pieces, at the size that fits
  let s = sheets[kind]; if (!s) { s = sheets[kind] = { at: [] }; const im = new Image(); im.onload = () => { let c = im, k = CAST_ATLAS[kind].k; const all = [], still = x => createImageBitmap(x).catch(() => x), keep = (k, x) => all.push(still(x).then(b => [k, b])); keep(k, im); // fixed pictures stay on the graphics chip; canvases would be copied for every drawing
    for (let i = 0; i < 3; i++) { const n = document.createElement('canvas'); n.width = Math.ceil(c.width / 2); n.height = Math.ceil(c.height / 2); const g = n.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(c, 0, 0, n.width, n.height); k /= 2; keep(k, n); c = n; } Promise.all(all).then(l => { s.at = l; s.ready = true; Trio.onload?.(); }); }; im.src = 'cast/' + kind + '.png'; }
  if (!s.ready) return null; let pick = s.at[0]; for (const m of s.at) if (m[0] >= need * .8) pick = m; return pick;
}
class Pen { // draws pieces by name
  set(g, a, k, sh, base) { this.g = g; this.a = a; this.k = k; this.sh = sh; this.parts = CAST_ATLAS[a.kind].parts; this.base = base; return this; }
  at(m) { const q = mul(this.base, m); this.g.setTransform(q[0], q[1], q[2], q[3], q[4], q[5]); return this; }
  put(name, x = 0, y = 0) { const p = this.parts[name], f = this.sh[0] / CAST_ATLAS[this.a.kind].k, K = CAST_ATLAS[this.a.kind].k; this.g.drawImage(this.sh[1], p[0] * f, p[1] * f, p[2] * f, p[3] * f, p[4] + x, p[5] + y, p[2] / K, p[3] / K); return this; }
}
const INK = '#171a22', line = (g, w, c) => { g.lineWidth = w; g.strokeStyle = c; g.lineCap = g.lineJoin = 'round'; g.stroke(); };
function eyes(g, a, f) {
  const v = a.v, open = clamp(v.eo, 0, 1.35), arc = v.es > .5, tall = f.h * open * max(.08, abs(v.es * 2 - 1)); g.fillStyle = g.strokeStyle = f.lit || INK;
  for (const n of [0, 1]) { const s = n ? 1 : -1, x = f.x[n] + v.lx * f.w * .42 + v.ny * f.d, y = f.y + v.ly * f.h * .3 + v.nx * 3;
    if (f.lit && !f.flat) { g.globalAlpha = .16; g.beginPath(); g.ellipse(x, y, f.w * 1.55, max(tall, 2) * 1.5, 0, 0, 7); g.fill(); g.globalAlpha = 1; }
    g.beginPath(); if (arc) { const h = f.h * .75 * (v.es * 2 - 1); g.moveTo(x - f.w * .95, y + h * .45); g.quadraticCurveTo(x, y - h * 1.35, x + f.w * .95, y + h * .45); line(g, f.w * .5, f.lit || INK); }
    else if (tall < f.h * .14) { g.moveTo(x - f.w * .9, y + 1); g.quadraticCurveTo(x, y + 1 + f.h * .28, x + f.w * .9, y + 1); line(g, f.w * .36, f.lit || INK); }
    else { const c = clamp(v.ea, -1, 1), cut = abs(c) > .06; if (cut) { g.save(); const t = y - tall * (1.02 - abs(c) * .62), b = y + tall * 1.3, e = f.w * 1.4, q = c * tall * .62; g.moveTo(x - s * e, t + (c > 0 ? q : 0)); g.lineTo(x + s * e, t - (c > 0 ? 0 : q) - (c > 0 ? q * .35 : 0)); g.lineTo(x + s * e, b); g.lineTo(x - s * e, b); g.closePath(); g.clip(); g.beginPath(); }
      g.ellipse(x, y, f.w * (1 + (1 - min(open, 1)) * .12), tall, 0, 0, 7); g.fill(); if (!f.lit) { g.fillStyle = '#fff'; g.beginPath(); g.ellipse(x - f.w * .28, y - tall * .36, f.w * .32, f.w * .32 * min(1, open), 0, 0, 7); g.fill(); g.globalAlpha = .7; g.beginPath(); g.arc(x + f.w * .32, y + tall * .42, f.w * .16, 0, 7); g.fill(); g.globalAlpha = 1; g.fillStyle = INK; } if (cut) g.restore(); }
    if (f.brow) { const up = -v.bw * 5 - (v.eo - 1) * 3, q = v.ba * 5; g.beginPath(); g.moveTo(x - s * f.brow[1], y + f.brow[0] + up + q); g.quadraticCurveTo(x, y + f.brow[0] + up - 3.5, x + s * f.brow[1], y + f.brow[0] + up - q * .6 + 1); line(g, f.brow[2] + 1.4, f.brow[4]); g.beginPath(); g.moveTo(x - s * f.brow[1], y + f.brow[0] + up + q); g.quadraticCurveTo(x, y + f.brow[0] + up - 3.5, x + s * f.brow[1], y + f.brow[0] + up - q * .6 + 1); line(g, f.brow[2], f.brow[3]); }
  }
}
function mouth(g, a, x, y, w, c, lit) { const v = a.v, o = clamp(v.mo, 0, 1), s = v.ms; x += v.ny * 5 + v.lx * 1.5; y += v.nx * 3; g.beginPath(); if (o < .09) { g.moveTo(x - w, y - s * w * .3); g.quadraticCurveTo(x, y + s * w * .75, x + w, y - s * w * .3); line(g, lit ? 3.4 : 2.7, c); return; } const h = w * (.35 + o * 1.05), q = -s * w * .28; g.moveTo(x - w, y + q); g.quadraticCurveTo(x, y + q + s * 3, x + w, y + q); g.quadraticCurveTo(x + w * .85, y + h, x, y + h); g.quadraticCurveTo(x - w * .85, y + h, x - w, y + q); g.closePath(); if (lit) { line(g, 3, c); return; } g.fillStyle = '#4a1518'; g.fill(); g.save(); g.clip(); g.fillStyle = '#e0685f'; g.beginPath(); g.ellipse(x, y + h * 1.02, w * .62, h * .42, 0, 0, 7); g.fill(); g.restore(); line2(g, x, y, w, h, q, s, c); }
const line2 = (g, x, y, w, h, q, s, c) => { g.beginPath(); g.moveTo(x - w, y + q); g.quadraticCurveTo(x, y + q + s * 3, x + w, y + q); g.quadraticCurveTo(x + w * .85, y + h, x, y + h); g.quadraticCurveTo(x - w * .85, y + h, x - w, y + q); line(g, 1.6, c); };
// the marks: right, wrong, careful, not sure, found, sound
const MARK = { yes: '#2f9a4c', no: '#d23b2c', stop: '#e2571c', what: '#2f5fae', star: '#d99a1c' };
function mark(g, id, x, y, r, c, a) { const L = p => { g.beginPath(); p.forEach(([i, j], n) => n ? g.lineTo(x + i * r, y + j * r) : g.moveTo(x + i * r, y + j * r)); line(g, r * .34, c || MARK[id] || INK); }; const col = c || MARK[id] || INK;
  if (id === 'yes') L([[-.75, .05], [-.2, .6], [.8, -.6]]); else if (id === 'no') { L([[-.6, -.6], [.6, .6]]); L([[.6, -.6], [-.6, .6]]); } else if (id === 'stop') { L([[0, -.8], [0, .22]]); g.fillStyle = col; g.beginPath(); g.arc(x, y + r * .72, r * .2, 0, 7); g.fill(); }
  else if (id === 'what') { g.beginPath(); g.arc(x, y - r * .34, r * .46, PI * 1.05, PI * 2.45); g.quadraticCurveTo(x, y + r * .1, x, y + r * .3); line(g, r * .32, col); g.fillStyle = col; g.beginPath(); g.arc(x, y + r * .78, r * .2, 0, 7); g.fill(); }
  else if (id === 'star') { star(g, x, y, r, col); } else if (id === 'sound') { for (let i = -2; i <= 2; i++) { const h = r * (.16 + .8 * a.voice * (.55 + .45 * abs(sin(a.t * 7 + i * 1.9)))); g.beginPath(); g.moveTo(x + i * r * .4, y - h); g.lineTo(x + i * r * .4, y + h); line(g, r * .22, col); } } else if (id === 'dots') { for (let i = -1; i <= 1; i++) { g.fillStyle = col; g.beginPath(); g.arc(x + i * r * .6, y - r * .25 * max(0, sin(a.t * 5 - i * .9)), r * .2, 0, 7); g.fill(); } } }
function star(g, x, y, r, c) { g.beginPath(); for (let i = 0; i < 10; i++) { const q = i % 2 ? r * .45 : r, t = -PI / 2 + i * PI / 5; g[i ? 'lineTo' : 'moveTo'](x + cos(t) * q, y + sin(t) * q); } g.closePath(); g.fillStyle = c; g.fill(); }
const BIT = {
  steam(g, f, k) { g.globalAlpha = .82 * (1 - k); g.fillStyle = '#f4f7f8'; g.beginPath(); g.arc(0, 0, 7, 0, 7); g.arc(6, -3, 5, 0, 7); g.arc(-6, -2, 4.500, 0, 7); g.fill(); g.globalAlpha *= .45; g.beginPath(); g.arc(0, 0, 7, .4, 2.6); line(g, 1, '#6d7b86'); },
  smoke(g, f, k) { g.globalAlpha = .62 * (1 - k); g.fillStyle = '#474c55'; g.beginPath(); g.arc(0, 0, 7, 0, 7); g.arc(5, -4, 5, 0, 7); g.arc(-5, -3, 4, 0, 7); g.fill(); },
  dust(g, f, k) { g.globalAlpha = .55 * (1 - k); g.fillStyle = '#d8cfbd'; g.beginPath(); g.ellipse(0, 0, 7, 5, 0, 0, 7); g.fill(); },
  spark(g, f, k) { g.globalAlpha = 1 - k * k; g.fillStyle = f.c || '#ffcf4a'; g.beginPath(); for (let i = 0; i < 8; i++) { const r = i % 2 ? 1.7 : 6, t = i * PI / 4; g[i ? 'lineTo' : 'moveTo'](cos(t) * r, sin(t) * r); } g.closePath(); g.fill(); },
  chip(g, f, k) { g.globalAlpha = 1 - k * k; g.fillStyle = f.c || '#d9ab6e'; g.beginPath(); g.moveTo(-4, -1); g.lineTo(2, -3); g.lineTo(5, 1); g.lineTo(-2, 3); g.closePath(); g.fill(); line(g, .7, '#5b3a1c'); },
  bolt(g, f, k) { g.globalAlpha = 1 - k * k; g.fillStyle = '#c3ccd4'; g.fillRect(-1.6, -2, 3.2, 7); g.fillRect(-3.4, -4, 6.8, 3); g.beginPath(); g.rect(-3.4, -4, 6.8, 3); line(g, .7, '#2b3037'); },
  note(g, f, k) { g.globalAlpha = 1 - k * k; g.fillStyle = f.c || '#22304f'; g.beginPath(); g.ellipse(-3, 6, 3.6, 2.7, -.4, 0, 7); g.fill(); g.beginPath(); g.moveTo(.2, 5.5); g.lineTo(.2, -7); g.quadraticCurveTo(5, -5, 5.500, 0); line(g, 1.7, f.c || '#22304f'); },
  z(g, f, k) { g.globalAlpha = 1 - k * k; g.beginPath(); g.moveTo(-4, -4); g.lineTo(4, -4); g.lineTo(-4, 4); g.lineTo(4, 4); line(g, 4.4, '#ffffff'); g.beginPath(); g.moveTo(-4, -4); g.lineTo(4, -4); g.lineTo(-4, 4); g.lineTo(4, 4); line(g, 2.3, '#33456f'); },
  drop(g, f, k) { g.globalAlpha = 1 - k * k; g.fillStyle = '#6fc3ee'; g.beginPath(); g.moveTo(0, -6); g.quadraticCurveTo(5, 1, 0, 4); g.quadraticCurveTo(-5, 1, 0, -6); g.fill(); line(g, .8, '#2a6f99'); },
  ring(g, f, k) { g.globalAlpha = .8 * (1 - k); g.beginPath(); g.arc(0, 0, 6, -.9, .9); line(g, 2.2, f.c || '#22304f'); },
};
class Painter {
  constructor(canvas) { this.canvas = canvas; this.g = canvas.getContext('2d'); this.pen = new Pen(); }
  begin(w, h) { const c = this.canvas, k = this.k = min(window.devicePixelRatio || 1, 2), W = Math.round(w * k), H = Math.round(h * k); if (c.width !== W || c.height !== H) { c.width = W; c.height = H; c.style.width = w + 'px'; c.style.height = h + 'px'; } else { this.g.setTransform(1, 0, 0, 1, 0, 0); this.g.clearRect(0, 0, W, H); } }
  end() { this.g.setTransform(1, 0, 0, 1, 0, 0); this.g.globalAlpha = 1; }
  // at: top left of his square, which is 1.5 times his height; o.turn: he is being dragged round
  draw(a, height, at, o = {}) {
    const g = this.g, s = height * this.k / 220, sh = sheet(a.kind, s); if (!sh || a.v.sc < .02) return; const v = a.v, keep = [v.ny, v.cy]; if (o.turn) { const q = -sin(o.turn) * 1.5; v.ny = clamp(v.ny + q, -1.6, 1.6); v.cy = clamp(v.cy + q * .8, -1.4, 1.4); }
    const base = [s, 0, 0, s, at[0] * this.k + (height * 1.5 * this.k) / 2 - 120 * s, at[1] * this.k + height * 1.5 * this.k * (1 - FOOT) - GROUND * s], pen = this.pen.set(g, a, s, sh, base), q = a.o, L = Trio.looks[a.kind]; g.imageSmoothingQuality = 'low'; // the picture is already the right size, and better smoothing costs a third more
    const near = clamp(1 - (a.air || 0) * 1.3 - v.y / 130, 0, 1) * clamp(v.sc, 0, 1); if (near > .03) { pen.at([1, 0, 0, 1, v.x, 0]); g.fillStyle = '#0b0d16'; for (const [w, h, al] of [[62, 7.5, .1], [52, 5.8, .13], [40, 4, .16]]) { g.globalAlpha = al * near; g.beginPath(); g.ellipse(120, GROUND, w * (.7 + near * .3), h, 0, 0, 7); g.fill(); } g.globalAlpha = 1; }
    L.back(pen, a, q, v, g); for (const S of ['L', 'R']) { const m = S === 'R' ? '_' : ''; pen.at(q['leg' + S]).put('leg' + (S === 'L' ? '_' : '')); pen.at(q['foot' + S]).put('foot' + m); }
    pen.at(q.body); L.body(pen, a, q, v, g); for (const S of ['L', 'R']) { const m = S === 'L' ? '_' : ''; pen.at(q['arm' + S]).put('arm' + m); if (pen.parts.shoulder) pen.at(q['pad' + S]).put('shoulder' + m); }
    pen.at(q.head); L.head(pen, a, q, v, g); L.over?.(pen, a, q, v, g);
    if (v.pg > .02 && a.held.C) { const T = L.things[a.held.C]; pen.at(mul(q.body, place(T[0], T[1], 120 + v.pgx, 172 + v.pgy, v.pgr, v.pg * (T[2] || 1)))); T[3] ? T[3](pen, a, g, v) : pen.put(a.held.C); }
    for (const S of ['L', 'R']) { const m = S === 'L' ? '_' : '', k = S === 'R' ? 1 : -1, it = a.held[S]; pen.at(q['fore' + S]).put('fore' + m); if (it && v[S + 'I'] > .02) { const T = L.things[it], G = q['grip' + S], z = v[S + 'I'] * (T[2] || 1); pen.at(mul(q.body, place(T[0], T[1], G[0], G[1], k * v[S + 'N'], k < 0 && T[4] ? -z : z, z))); if (T[5]) pen.at(q['hand' + S]).put(a.hand[S] + m).at(mul(q.body, place(T[0], T[1], G[0], G[1], k * v[S + 'N'], z))); T[3] ? T[3](pen, a, g, v) : pen.put(it); if (T[5]) continue; } pen.at(q['hand' + S]).put(a.hand[S] + m); }
    L.front?.(pen, a, q, v, g); for (const f of a.fx) { const k = f.t / f.life; pen.at(about(f.x, f.y, f.r, f.s * min(1, f.t / .08 + .2))); g.translate(f.x, f.y); BIT[f.k](g, f, k); g.globalAlpha = 1; }
    v.ny = keep[0]; v.cy = keep[1];
  }
}
const moods = [['idle', 'Relaxed'], ['wave', 'Hello'], ['listen', 'Listening'], ['read', 'Reading'], ['think', 'Thinking'], ['work', 'Working on it'], ['talk', 'Explaining'], ['point', 'Pointing'], ['found', 'Found it'], ['ask', 'Not sure'], ['warn', 'Careful'], ['done', 'Done'], ['fail', "Didn't work"], ['love', 'Happy'], ['bag', 'Opening his bag'], ['squish', 'Poked'], ['held', 'Carried'], ['walk', 'Moving'], ['sleep', 'Asleep']];
return { Actor, Painter, moods, acts: {}, looks: {}, clamp, mix, ease, SPAN, FOOT, GROUND, RAD, BASE, tool: { mul, go, about, place, eyes, mouth, mark, star, line, INK, MARK, BIT } };
})();
