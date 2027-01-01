/* His portal, second version: a pool of water that opens under his feet. He hops, drops through it, and comes up out of another one.
   What makes it look right: the pool lies flat, he is always inside its rim, the water closes round his body where he goes through it, and he moves as if he had weight.
   Only plain shapes and gradients: the real app runs this same file (app/stage.js writes the drawing down, kettle.py paints it). Units: pixels; h is his height. */
const POOL = (() => {
const { sin, cos, min, max, PI, exp, sqrt, random } = Math, { clamp, mix, ease, RAD } = Trio, K = Trio.acts.kettle, FLAT = .175; // how flat it lies
/* ---------- when things happen, in seconds ---------- */
const G = 25, UP = 2.5, DEEP = 1.42, HIGH = .2, HOP = .12; // his heights: gravity, first hop, how deep he goes, how high he comes out
const IN = (UP + sqrt(UP * UP + 2 * G * DEEP)) / G, TOUCH = HOP + 2 * UP / G, GONE = HOP + IN, RISE = sqrt(2 * G * (DEEP + HIGH)), FROM = GONE + .05, OUT = FROM + (RISE - sqrt(2 * G * HIGH)) / G, LAND = FROM + RISE / G + sqrt(2 * HIGH / G), END = LAND + .3;
const TIME = { TOUCH, GONE, FROM, OUT, LAND, END, openA: [0, .26], shutA: [GONE - .03, GONE + .23], openB: [FROM - .27, FROM + .02], shutB: [OUT + .03, LAND + .02] };
// how far under the water his feet are at t (in his heights; below 0 is in the air)
const depth = (t, first) => first ? t < HOP ? 0 : -UP * (t - HOP) + G * (t - HOP) ** 2 / 2 : t > LAND ? 0 : DEEP - RISE * (t - FROM) + G * (t - FROM) ** 2 / 2;
const wide = (t, open, shut) => { const o0 = open[0], o1 = open[1], s0 = shut[0], s1 = shut[1]; if (t <= o0 || t >= s1) return 0; const q = clamp((t - o0) / (o1 - o0), 0, 1), s = clamp((t - s0) / (s1 - s0), 0, 1); return (1 - (1 - q) ** 3 * cos(q * 3.6)) * (1 - s * s); };

/* ---------- one pool ---------- */
class Pool {
  constructor(h) { this.h = h; this.R = .88 * h; this.rings = []; this.open = 0; this.warm = 0; this.t = random() * 9; this.glint = 0; }
  ring(power = 1) { this.rings.push({ t: 0, power }); }
  step(dt, open, warm) { if (this.open > .05 && open <= 0) this.glint = 1; this.t += dt; this.open = open; this.warm += (warm - this.warm) * (1 - exp(-dt * 12)); this.glint = max(0, this.glint - dt / .2); for (const r of this.rings) r.t += dt; this.rings = this.rings.filter(r => r.t < .9); }
  line(g, k, dx, dy, up) { const w = max(.1, this.w * k - dx), h = max(.1, this.hh * k - dy); g.beginPath(); for (let i = 0; i <= 56; i++) { const a = i / 56 * PI * 2, r = 1 + .016 * sin(a * 3 + this.t * 2.3) + .010 * sin(a * 5 - this.t * 3.4), x = cos(a) * w * r, y = sin(a) * h * r - up; i ? g.lineTo(x, y) : g.moveTo(x, y); } g.closePath(); }
  draw(g, room) { // its middle is where g is now. room: how far it may reach sideways
    const s = this.h / 60, o = max(0, this.open);
    if (this.glint > 0) { const q = this.glint, r = 7 * s * q; g.globalAlpha = q; g.fillStyle = '#ffe9b0'; g.beginPath(); for (let i = 0; i < 8; i++) { const a = i * PI / 4, l = i % 2 ? r * .16 : i % 4 ? r * .45 : r; g.lineTo(cos(a) * l, sin(a) * l); } g.fill(); g.globalAlpha = 1; }
    if (o < .02) return; this.w = min(this.R, room) * o; this.hh = this.R * FLAT * o ** 1.35;
    g.fillStyle = 'rgba(8,14,20,.20)'; this.line(g, 1.05, 0, 0, -1.6 * s); g.fill(); // it lies on something
    const w = this.w, b = g.createLinearGradient(-w, 0, w, 0), m = clamp(.36 + .2 * sin(this.t * 1.3), .12, .8); b.addColorStop(0, '#7a5520'); b.addColorStop(m - .1, '#c8923c'); b.addColorStop(m, '#ffeab4'); b.addColorStop(m + .1, '#c8923c'); b.addColorStop(1, '#6b4a1b'); g.fillStyle = b; this.line(g, 1, 0, 0, 0); g.fill();
    const tx = min(2.4 * s, w * .3), ty = min(1.65 * s, this.hh * .42), up = min(.55 * s, this.hh * .14), inside = () => this.line(g, 1, tx, ty, up); // the rim is thinner on the far side
    g.save(); inside(); g.clip(); const d = g.createLinearGradient(0, -this.hh, 0, this.hh); d.addColorStop(0, '#0a2a33'); d.addColorStop(.55, '#0f4450'); d.addColorStop(1, '#1b6672'); g.fillStyle = d; g.fillRect(-w - 2, -this.hh - 2, w * 2 + 4, this.hh * 2 + 4);
    g.save(); g.scale(1, FLAT); const f = g.createRadialGradient(0, 0, 0, 0, 0, w * .8); f.addColorStop(0, `rgba(255,196,104,${(.92 * this.warm).toFixed(2)})`); f.addColorStop(.4, `rgba(244,142,52,${(.55 * this.warm).toFixed(2)})`); f.addColorStop(1, 'rgba(220,110,30,0)'); g.fillStyle = f; g.beginPath(); g.arc(0, 0, w, 0, 7); g.fill(); g.restore(); // the fire of his home, far below
    for (const r of this.rings) for (const late of [0, .13]) { const t = r.t - late; if (t <= 0) continue; const q = t / .77, l = (.3 + 1.05 * (1 - (1 - q) ** 2)) * this.R; if (q >= 1) continue; g.globalAlpha = .8 * r.power * (1 - q) ** 1.4 * (late ? .6 : 1); g.lineWidth = (1.7 - q) * s; g.strokeStyle = '#c9eef0'; g.beginPath(); g.ellipse(0, 0, l, l * FLAT, 0, 0, 7); g.stroke(); }
    g.globalAlpha = .5; g.lineWidth = 1.1 * s; g.strokeStyle = '#d8f3f4'; g.beginPath(); g.ellipse(0, .4 * s, max(.1, w * .8), max(.1, this.hh * .62), 0, PI * 1.1, PI * 1.42); g.stroke(); g.restore(); g.globalAlpha = 1;
  }
}

/* ---------- drops of water, thrown up where he goes through ---------- */
const splash = (l, h, power, from = .3) => { for (let i = 0; i < 9; i++) { const s = i % 2 ? 1 : -1, w = .35 + .65 * random(); l.push({ x: s * from * h * (.75 + .4 * random()), y: 0, vx: s * w * 1.1 * h * power, vy: -(1.7 + 1.7 * random()) * h * power, r: (.017 + .017 * random()) * h, t: 0 }); } };
const fall = (l, h, dt) => { for (const d of l) { d.t += dt; d.vy += 13 * h * dt; d.x += d.vx * dt; d.y += d.vy * dt; } return l.filter(d => d.y < .02 * h || d.vy < 0); };
const drops = (g, l) => { for (const d of l) { const v = Math.hypot(d.vx, d.vy), a = Math.atan2(d.vy, d.vx), k = clamp(v / 140, 0, 1); g.save(); g.translate(d.x, d.y); g.rotate(a); g.fillStyle = '#2c7f8b'; g.beginPath(); g.ellipse(0, 0, d.r * (1 + .8 * k), d.r, 0, 0, 7); g.fill(); g.fillStyle = '#e6fbfb'; g.beginPath(); g.arc(d.r * .2, -d.r * .25, d.r * .42, 0, 7); g.fill(); g.restore(); } };
// what may be seen of him: everything above the water, which curves round the front of his body
const above = (g, x, y, h) => { g.beginPath(); g.rect(x - 3 * h, y - 5 * h, 6 * h, 5 * h); g.ellipse(x, y, .37 * h, .37 * h * FLAT, 0, 0, PI); g.clip(); };
const skin = (g, x, y, h, al) => { if (al < .02) return; g.globalAlpha = al; g.lineCap = 'round'; for (const [w, c, k] of [[3.4, 'rgba(12,52,62,.55)', 1.02], [1.3, '#e3fafa', 1]]) { g.lineWidth = w * h / 60; g.strokeStyle = c; g.beginPath(); g.ellipse(x, y, .37 * h * k, .37 * h * FLAT * k, 0, .12, PI - .12); g.stroke(); } g.globalAlpha = 1; };

/* ---------- how he holds himself ---------- */
const hand = (p, s, out, y, kind = 'fist', dir = 0) => { p[s + 'X'] = out; p[s + 'Y'] = y; p[s + 'A'] = dir * RAD; p.k[s] = kind; }, foot = (p, s, x, y, a = 0) => { p[s + 'FX'] = x; p[s + 'FY'] = y; p[s + 'FA'] = a * RAD; };
K.dive = (p, a, s) => { p.own = 1; const d = a.aim[0] < 0 ? -1 : 1, q = ease((s - HOP) / .14), f = ease((s - TOUCH) / .1); a.to.fast = 20; a.to.up = f; p.by = mix(11, 0, q); p.sq = mix(-.09, .07, q); p.lx = d * (1 - f); p.ly = mix(-.1, .8, q) - f; p.ny = d * .6 * (1 - f); p.eo = mix(1, 1.25, q); for (const k of ['L', 'R']) { hand(p, k, mix(84, mix(80, 58, f), q), mix(176, mix(140, 74, f), q), 'fist'); foot(p, k, -4 * q, 5 * q, 16 * q); } p.stiff = 2.4; }; // looks where he is going, hops, then drops with his arms up
K.surge = (p, a, s) => { p.own = 1; const d = a.aim[0] < 0 ? -1 : 1, q = ease((s - (OUT - FROM) + .06) / .16); a.to.fast = 16; a.to.flop = 1 - q; p.sq = mix(.09, .03, q); for (const k of ['L', 'R']) { hand(p, k, mix(56, 92, q), mix(196, 128, q), 'fist'); foot(p, k, -4, 3 * q, mix(22, -10, q)); } p.ly = mix(-.8, .3, q); p.lx = d * .5 * q; p.eo = 1.15; p.es = 0; p.stiff = 2.2; };
/* ---------- the whole journey: go = he leaves from somewhere, come = he turns up somewhere. deep says how far his feet are under the water of pool 0 or 1 ---------- */
class Trip {
  constructor(h, go, come) { this.h = h; this.go = go; this.come = come; this.t = go ? 0 : TIME.openB[0] - .02; this.pools = [go ? new Pool(h) : null, come ? new Pool(h) : null]; this.at = go ? 0 : 1; this.on = !!go; this.deep = go ? 0 : DEEP; this.seen = !!go; this.pose = go ? 'dive' : 'surge'; this.drops = []; this.fresh = this.over = false; }
  hit(x) { return this.was < x && this.t >= x; }
  step(dt) {
    this.was = this.t; const t = this.t += dt, T = TIME, h = this.h, a = this.pools[0], b = this.pools[1]; this.fresh = false;
    if (a) { if (this.hit(T.TOUCH)) { a.ring(1); splash(this.drops, h, .8); } if (this.hit(T.GONE - .06)) { a.ring(.9); splash(this.drops, h, .55, .16); } a.step(dt, wide(t, T.openA, T.shutA), t < T.TOUCH ? .35 : t < T.GONE ? .95 : .2); if (t < T.GONE) this.deep = depth(t, true); }
    if (b) { if (this.hit(T.FROM - .1)) b.ring(.5); const out = t >= T.FROM; if (out && (!this.on || !this.at)) { this.fresh = this.on = true; this.at = 1; this.drops = []; } if (this.hit(T.FROM + (T.OUT - T.FROM) * .22)) { b.ring(1); splash(this.drops, h, .9, .2); } if (this.hit(T.OUT)) { b.ring(.8); splash(this.drops, h, .5); } b.step(dt, wide(t, T.openB, T.shutB), t < T.OUT ? clamp((t - T.openB[0]) / .2, 0, 1) : .3); if (out) { this.pose = t < T.LAND ? 'surge' : 'land'; this.deep = depth(t, false); } }
    this.seen = this.deep < 1.05 && (this.at ? t >= T.FROM : t < T.GONE); this.drops = fall(this.drops, h, dt); this.over = t > (b ? T.END : T.shutA[1] + .25);
  }
  way() { return ease((this.t - TIME.TOUCH) / (TIME.OUT - TIME.TOUCH)); } // from the first place to the second, for what goes along
  warm() { const p = this.pools[this.at]; return p.warm * clamp(p.open, 0, 1); }
  water(g) { if (this.seen && this.deep > .02) skin(g, 0, 0, this.h, clamp(this.deep * 9, 0, 1) * clamp((1 - this.deep) * 6, 0, 1)); drops(g, this.drops); } // over him, from the middle of the pool he is in
}
return { Pool, Trip, TIME, above, FLAT };
})();
