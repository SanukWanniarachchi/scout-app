/* Kettle's light: small cards, about as big as his hand, that come out of his pot and travel round him.
   They have a real place in space (x right, y up, z towards you; 0, 0, 0 is the ground between his feet; he is 220 high). Their path is a tilted ring: behind him it runs
   high over his lid, in front it runs low across his belly. So they pass behind him and before him, and never over his face. Only the big ring (moves-holo.js) may do that.
   Every scene is a generator ("yield" = next picture). It says where things should be; springs take them there, so one scene can break into another at any moment. */
const LIGHT = (() => {
const { sin, cos, abs, min, max, PI, exp, sqrt, floor, hypot, random, sign } = Math, { ease, clamp, mix, RAD } = Trio, K = Trio.acts.kettle, { see, TINT } = HOLO, TAU = PI * 2;
const REST = { R: [80, 58], L: [80, 58] }, rnd = (a, b) => a + random() * (b - a), near = (v, to, r, dt) => v + (to - v) * (1 - exp(-dt * r));

const hands = typeof HANDS === 'undefined' ? null : HANDS, OLD = { guide: 'open', beckon: 'open', lift: 'open', reach: 'open', palm: 'open', cup: 'open', cock: 'open', snap: 'open' }; // the hands with fingers (hands.js), and the nearest of today's hands without them

/* one act for all of it: the scene says where his hands are (how far out, how high), what he looks at and how he feels */
K.light = (p, a, s, t) => {
  const q = a.pose || REST; p.own = 1; p.stiff = q.stiff || 1.7; p.breath = sin(t * 1.7);
  for (const S of ['R', 'L']) { const h = q[S] || REST[S]; p[S + 'X'] = h[0]; p[S + 'Y'] = 222 - h[1] - 1.4 * sin(t * 1.9 + (S === 'R' ? 0 : 1.3)); p[S + 'A'] = (h[3] || 0) * RAD; p.k[S] = OLD[h[2]] || h[2] || 'fist'; if (h[4]) { a.want[S] = h[4]; p[S + 'N'] = (h[5] || 0) * RAD; } }
  if (q.eye) { const e = q.eye, x = clamp(e.x / 92, -1, 1), y = clamp((e.y - 102) / 88, -1, 1); p.lx = x; p.ly = -y; p.ny = x * .8; p.nx = -y * .5; p.cy = x * .35; p.hr = x * .035; } else { p.lx = q.lx || 0; p.ly = q.ly || 0; p.ny = (q.lx || 0) * .7; p.nx = q.nx || 0; }
  p.by = q.by || 0; p.sq = q.sq || 0; p.y = q.y || 0; p.u = q.u || 0; p.eo = q.eo ?? 1; p.es = q.es || 0; p.ea = q.ea || 0; if (q.hr) p.hr = q.hr; if (q.sign) a.want.S = q.sign;
};

/* ---------- what is on a card. w, h are its size; the middle is 0, 0 and y goes down here ---------- */
const bar = (g, x, y, w, h = 2.6) => { g.beginPath(); g.roundRect(x, y, max(.1, w), h, h / 2); g.fill(); };
const ART = {
  text(g, w, h) { [.9, .7, .85, .5].forEach((l, i) => bar(g, -w * .34, -h * .26 + i * h * .16, w * .68 * l)); },
  pic(g, w, h) { g.beginPath(); g.moveTo(-w * .36, h * .27); g.lineTo(-w * .12, -h * .06); g.lineTo(w * .04, h * .12); g.lineTo(w * .16, -h * .01); g.lineTo(w * .36, h * .27); g.closePath(); g.fill(); g.beginPath(); g.arc(w * .15, -h * .23, w * .09, 0, 7); g.fill(); },
  table(g, w, h) { for (let r = 0; r < 4; r++) for (let c = 0; c < 3; c++) { g.globalAlpha *= r && c ? .6 : 1; g.fillRect(-w * .34 + c * w * .24, -h * .28 + r * h * .15, w * .19, h * .1); g.globalAlpha /= r && c ? .6 : 1; } },
  film(g, w, h) { g.beginPath(); g.moveTo(-w * .16, -h * .2); g.lineTo(w * .24, 0); g.lineTo(-w * .16, h * .2); g.closePath(); g.fill(); },
  mail(g, w, h) { g.lineWidth = 2.2; g.strokeStyle = g.fillStyle; g.lineJoin = 'round'; g.strokeRect(-w * .34, -h * .18, w * .68, h * .36); g.beginPath(); g.moveTo(-w * .34, -h * .18); g.lineTo(0, h * .05); g.lineTo(w * .34, -h * .18); g.stroke(); },
  paper(g, w, h) { bar(g, -w * .34, -h * .32, w * .4, 3.4); [.95, .8, .9].forEach((l, i) => bar(g, -w * .34, -h * .14 + i * h * .13, w * .68 * l)); g.lineWidth = 2; g.strokeStyle = g.fillStyle; g.lineCap = 'round'; g.beginPath(); g.moveTo(-w * .06, h * .36); g.bezierCurveTo(w * .02, h * .2, w * .1, h * .44, w * .18, h * .3); g.lineTo(w * .34, h * .34); g.stroke(); }, // signed below
  page(g, w, h, c, k) { const keep = g.globalAlpha; for (let i = 0; i < 7; i++) { const y = -h * .38 + i * h * .115, hit = k.keys?.includes(i) && (k.scan || 0) > (i + .6) / 7; g.fillStyle = hit ? c.hot : c.lit; g.globalAlpha = keep * (hit ? 1 : .55); bar(g, -w * .38, y, w * .76 * (k.rows || [.96, .8, .92, .6, .9, .84, .5])[i], hit ? 3.4 : 2.4); } g.globalAlpha = keep; if (k.scan > 0 && k.scan < 1) { const y = -h * .42 + k.scan * h * .84, f = g.createLinearGradient(0, y - 11, 0, y); f.addColorStop(0, `rgba(${c.rgb},0)`); f.addColorStop(1, `rgba(${c.rgb},.6)`); g.fillStyle = f; g.fillRect(-w / 2, y - 11, w, 11); g.fillStyle = c.hot; g.fillRect(-w / 2, y - .8, w, 1.8); } },
  strip(g, w, h) { bar(g, -w * .4, -1.5, w * .8, 3); },
  folder(g, w, h, c, k) { g.beginPath(); g.moveTo(-w * .36, h * .24); g.lineTo(-w * .36, -h * .22); g.lineTo(-w * .08, -h * .22); g.lineTo(0, -h * .13); g.lineTo(w * .36, -h * .13); g.lineTo(w * .36, h * .24); g.closePath(); g.globalAlpha *= .45 + .55 * (k.hot || 0); g.fill(); g.globalAlpha /= .45 + .55 * (k.hot || 0); g.lineWidth = 2; g.lineJoin = 'round'; g.strokeStyle = g.fillStyle; g.stroke(); },
  price(g, w, h, c, k) { bar(g, -w * .34, -h * .33, w * .44, 3.6); for (let i = 0; i < 3; i++) { const on = floor((k.t || 0) * 3.2) % 4 === i; g.fillStyle = on ? c.hot : c.lit; bar(g, -w * .34, -h * .12 + i * h * .15, w * .26); bar(g, w * .34 - w * k.vals[i], -h * .12 + i * h * .15, w * k.vals[i], 3.2); } },
  plan(g, w, h, c) { for (let i = 0; i < 3; i++) { g.fillRect(-w * .34, -h * .28 + i * h * .2, w * .16, h * .12); g.fillRect(w * .12, -h * .28 + i * h * .2, w * .22, h * .12); bar(g, -w * .12, -h * .24 + i * h * .2, w * .18, 1.8); } },
  seal(g, w, h, c) { g.fillStyle = c.hot; g.beginPath(); for (let i = 0; i <= 24; i++) { const r = w * (.36 + .035 * cos(i * PI / 24 * 16)); g.lineTo(cos(i * TAU / 24) * r, sin(i * TAU / 24) * r); } g.fill(); g.strokeStyle = `rgb(${c.glass})`; g.lineWidth = 3.4; g.lineCap = g.lineJoin = 'round'; g.beginPath(); g.moveTo(-w * .15, 0); g.lineTo(-w * .03, w * .13); g.lineTo(w * .18, -w * .13); g.stroke(); },
  star() {},
};
const SIZE = { page: [40, 52], strip: [36, 11], star: [9, 9] };

class Light {
  constructor(a) { Object.assign(this, { a, tint: 'ice', cards: [], bits: [], rings: [], links: [], phase: 0, spin: 0, spinTo: 0, dial: 0, dialTo: 0, castle: null, t: 0, play: null }); }
  get c() { return TINT[this.tint]; }
  get any() { return this.cards.length || this.bits.length || this.rings.length || this.dial > .01 || this.castle; }
  hand(S) { const m = this.a.o?.['hand' + S]; return m ? [m[4] - 120, 222 - m[5]] : [S === 'R' ? 80 : -80, 58]; }
  pose(p) { this.a.pose = Object.assign({}, REST, p); if (this.a.mood !== 'light') this.a.feel('light'); }
  add(kind, o = {}) { const [w, h] = SIZE[kind] || [30, 38], c = Object.assign({ kind, w, h, x: 0, y: 150, z: -34, vx: rnd(-40, 40), vy: 230, vz: -60, s: .2, vs: 0, yaw: 0, vyaw: 0, roll: 0, vroll: 0, al: 0, hot: 0, hotTo: 0, wide: 1, age: 0, t: rnd(0, 9), trail: [], mode: 'to', to: { x: 0, y: 190, z: -40, s: 1, yaw: 0, roll: 0, al: 1 }, k: 62, z_: .86 }, o); this.cards.push(c); return c; }
  go(c, to, k = 62) { c.mode = 'to'; c.to = Object.assign({ yaw: 0, roll: 0, al: 1, s: 1 }, to); c.k = k; return c; }
  // onto the ring: a is its place there. A new card starts behind him and slides along the ring to its place
  orbit(c, a, o = {}) { c.mode = 'ring'; c.a = c.a0 = o.from ?? PI - this.phase; while (c.a - a > PI) c.a -= TAU; while (a - c.a > PI) c.a += TAU; c.aTo = a; c.va = 0; c.size = o.s ?? 1; c.lift = o.lift || 0; c.wideRing = o.r || 1; c.k = o.k || 70; return c; }
  hold(c, S, o = {}) { c.mode = 'hold'; c.S = S; c.off = o.off || [0, 6]; c.size = o.s ?? 1.35; c.k = o.k || 210; return c; }
  home(c, late = 0) { if (c.mode !== 'home') { c.mode = 'home'; c.late = late; c.gone = 0; } return c; }
  throw(c, vx, vy, spin = 8) { c.mode = 'free'; c.vx = vx; c.vy = vy; c.vz = 40; c.vroll = spin; c.life = .5; }
  clear(but) { this.cards.forEach((c, i) => c !== but && c.mode !== 'free' && this.home(c, i * .02)); this.spinTo = 0; this.dialTo = 0; this.links = []; if (this.castle) this.castle.end = true; }
  spark(x, y, z, n = 8, v = 90) { for (let i = 0; i < n; i++) { const q = random() * TAU, r = v * rnd(.35, 1); this.bits.push({ x, y, z, vx: cos(q) * r, vy: sin(q) * r + 25, vz: rnd(-.5, .5) * v, life: rnd(.35, .75), t: 0, r: rnd(1.1, 2.4) }); } }
  ring(x, y, z, flat = .28) { this.rings.push({ x, y, z, flat, t: 0 }); }

  step(dt) {
    this.t += dt; this.spin = near(this.spin, this.spinTo, 3.2, dt); this.phase += this.spin * dt; this.dial = near(this.dial, this.dialTo, 7, dt); if (this.play && this.play.next(dt).done) this.play = null;
    const n = max(1, Math.ceil(dt / .009)), h = dt / n;
    for (const c of this.cards) { c.age += dt; c.t += dt; c.hot = near(c.hot, c.hotTo, 9, dt); const T = this.route(c, this.aim(c, dt)); if (T) for (let i = 0; i < n; i++) {
        const w = c.k, d = 2 * c.z_ * sqrt(w); for (const [p, v] of [['x', 'vx'], ['y', 'vy'], ['z', 'vz'], ['s', 'vs'], ['yaw', 'vyaw'], ['roll', 'vroll']]) { c[v] += ((T[p] - c[p]) * w - (c[v] - (T.with?.[v] || 0)) * d) * h; }
        c.x += c.vx * h; c.y += c.vy * h; c.z += c.vz * h; c.s += c.vs * h; c.yaw += c.vyaw * h; c.roll += c.vroll * h; }
      c.al = near(c.al, T ? T.al : 0, T && T.al < c.al ? 11 : 9, dt); const P = see(c.x, c.y, c.z); c.trail.unshift([P[0], P[1], this.t]); if (c.trail.length > 15) c.trail.pop(); }
    this.cards = this.cards.filter(c => !(c.mode === 'home' && c.gone > .75) && !(c.mode === 'free' && c.life <= 0) && !c.dead);
    for (const b of this.bits) { b.t += dt; b.vx *= exp(-dt * 2.4); b.vy = b.vy * exp(-dt * 2.4) - 60 * dt; b.x += b.vx * dt; b.y += b.vy * dt; b.z += b.vz * dt; } this.bits = this.bits.filter(b => b.t < b.life); for (const r of this.rings) r.t += dt; this.rings = this.rings.filter(r => r.t < .6);
    if (this.castle) this.build(dt);
  }
  // the way there. He is solid and his face is his own: from before him to behind him a card goes round his side, and from side to side low across his belly
  route(c, T) {
    if (!T || c.mode === 'hold' || c.y > 180 || c.y < -20) return T; const by = abs(c.x) < 90 + c.w * c.s * .3, before = c.z > 0, d = abs(c.x) > 4 ? sign(c.x) : sign(T.x) || 1;
    if (!before && T.z > 0) { const to = abs(T.x) > 4 ? sign(T.x) : d; if (by || c.x * to < 0) { T.x = to * 135; T.z = min(c.z, -25); } } // from behind him he is passed behind his back, to the side it has to come out on
    else if (before !== T.z > 0) { if (by) { T.x = d * 135; T.z = before ? max(c.z, 25) : min(c.z, -25); if (before) T.y = c.y > 82 ? c.y : min(T.y, 48); } }
    else if (before) { const over = c.y > 74; if (over && (T.x * d < 0 || abs(T.x) < 60)) { T.x = T.y > 74 || by ? d * 112 : T.x; T.y = min(T.y, 48); } else if (!over && T.y > 74 && (by || T.x * d < 0)) { T.y = 48; } }
    return T;
  }
  // where a card wants to be now
  aim(c, dt) {
    if (c.mode === 'ring') { c.va += ((c.aTo - c.a) * 34 - c.va * 10) * dt; c.a += c.va * dt; const q = this.phase + c.a, C = cos(q), S = sin(q); c.th = q; return { x: 126 * c.wideRing * S, y: 106 - 53 * C + (c.lift || 0) + 3 * sin(c.t * 1.7), z: 92 * c.wideRing * C, s: c.size * (.91 + .16 * C), yaw: .8 * S, roll: .05 * sin(c.t * 1.3) - .10 * clamp(this.spin, -3, 3) * .3, al: c.age < .05 ? .2 : 1 }; }
    if (c.mode === 'hold') { const [x, y] = this.hand(c.S), k = c.S === 'R' ? 1 : -1; if (hands?.on) { c.k = min(900, c.k + dt * 3200); /* once he has it, it no longer lags behind */ const G = hands.grip(c.S), palm = hands.his[c.S].kind === 'palm'; const X = x + (palm ? k * 3 : G[0] - k * hands.side()), Y = palm ? y + 22 + c.h * c.size * .54 + 2 * sin(c.t * 2.2) : y + G[1] - 9 + c.h * c.size * .54, was = c.age - (c.heldAt || -9) < .1 && c.was, go = clamp((c.k - 300) / 500, 0, 1); c.heldAt = c.age; c.was = [X, Y]; c.from = [x, y]; c.firm = go; return { with: was ? { vx: go * clamp((X - was[0]) / dt, -1200, 1200), vy: go * clamp((Y - was[1]) / dt, -1200, 1200) } : null, x: X, y: Y, z: 8, s: c.size * 1.08, yaw: k * .16, roll: k * .05 + clamp(c.vx * .0006, -.3, .3), al: 1 }; } return { x: x + c.off[0] * k, y: y + c.off[1], z: 52, s: c.size, yaw: k * .3, roll: k * .06 + c.vx * .0006, al: 1 }; }
    if (c.mode === 'home') { if ((c.late -= dt) > 0) return { x: c.x, y: c.y, z: c.z, s: c.s, yaw: c.yaw, roll: c.roll, al: c.al }; c.gone += dt * (c.z > 0 ? .55 : 1); c.k = 120; const low = c.gone > .3 && c.z < 0; return { x: 0, y: low ? 138 : 196, z: -46, s: low ? .1 : .55, yaw: 0, roll: 0, al: c.gone > .42 ? 0 : c.z > 0 ? .7 : .9 }; }
    if (c.mode === 'free') { c.life -= dt; c.vy -= 260 * dt; c.vx *= exp(-dt * 1.2); c.x += c.vx * dt; c.y += c.vy * dt; c.z += c.vz * dt; c.roll += c.vroll * dt; if (random() < dt * 26) this.bits.push({ x: c.x, y: c.y, z: c.z, vx: c.vx * .2, vy: c.vy * .2, vz: 0, life: .5, t: 0, r: 1.6 }); return null; }
    if (c.mode === 'path') { c.q += dt * c.speed; if (c.q >= 1 && c.end) { c.end(c); c.end = null; } return c.path(clamp(c.q, 0, 1), c); }
    const T = c.to; return Object.assign({}, T, { y: T.y + 2.2 * sin(c.t * 1.8), roll: T.roll + .025 * sin(c.t * 1.4) });
  }

  /* ---------- drawing. g stands at his feet, and one unit is one unit ---------- */
  back(g) { for (const c of this.cards) if (c.al > .1 && c.y < 135) { const P = see(c.x, 0, c.z), r = 30 * c.s * P[2], q = c.al * .30 * (1 - c.y / 135); g.save(); g.translate(P[0], P[1]); g.scale(1, .26); const f = g.createRadialGradient(0, 0, 1, 0, 0, r); f.addColorStop(0, `rgba(${this.c.rgb},${q * 1.6})`); f.addColorStop(1, `rgba(${this.c.rgb},0)`); g.fillStyle = f; g.fillRect(-r, -r, 2 * r, 2 * r); g.restore(); } // the light below each of them
    this.dialDraw(g, false); this.linkDraw(g, false); this.order(c => c.z < 0).forEach(c => this.card(g, c)); this.dust(g, false); }
  under(g) { // before his body, behind his hands: the light the cards throw on him, and what he holds
    g.globalCompositeOperation = 'screen'; for (const c of this.cards) if (c.z > 0 && c.al > .1 && abs(c.x) < 125) { const r = 46 * c.s, x = clamp(c.x, -46, 46), y = -clamp(c.y, 20, 128), f = g.createRadialGradient(x, y, 2, x, y, r); f.addColorStop(0, `rgba(${this.c.rgb},${.30 * c.al * max(0, 1 - (abs(c.x) - 40) / 90)})`); f.addColorStop(1, `rgba(${this.c.rgb},0)`); g.fillStyle = f; g.save(); g.beginPath(); g.roundRect(-59, -132, 118, 124, 24); g.clip(); g.fillRect(x - r, y - r, 2 * r, 2 * r); g.restore(); } g.globalCompositeOperation = 'source-over';
    this.order(c => c.z >= 0 && !hands?.on && c.mode === 'hold' && !c.over).forEach(c => this.card(g, c)); }
  front(g) { this.linkDraw(g, true); this.order(c => c.z >= 0 && (hands?.on || c.mode !== 'hold' || c.over)).forEach(c => { this.card(g, c); if (hands?.on && (c.mode === 'hold' || c.both)) this.fingers(g, c); }); if (this.castle) this.castleDraw(g); this.dialDraw(g, true); this.dust(g, true); }
  // he faces you: his thumb is behind what he holds, and his fingers are before it
  fingers(g, c) { const m = this.shape(c), w = c.w / 2 + 2, h = c.h / 2 + 2; for (const S of c.both ? ['R', 'L'] : [c.S]) { const H = hands.his[S], q = this.a.o['hand' + S]; if (!q || !['pinch', 'edge'].includes(H.kind)) continue; g.save(); g.beginPath(); for (const [x, y] of [[-w, -h], [w, -h], [w, h], [-w, h]]) g.lineTo(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]); g.clip(); g.translate(-120, -222); g.transform(...q); g.globalAlpha = min(1, c.al * 1.3); hands.draw(g, H, true); g.restore(); } }
  // his hand has moved since the card was told where to go: what he holds goes along in the same picture
  along() { for (const c of this.cards) { if (hands?.on && c.mode === 'hold' && c.from) { const [x, y] = this.hand(c.S); c.dx = (x - c.from[0]) * c.firm; c.dy = (y - c.from[1]) * c.firm; } else c.dx = c.dy = 0; } }
  order(f) { return this.cards.filter(f).sort((a, b) => a.z - b.z); }
  shape(c) { const X = c.x + (c.dx || 0), Y = c.y + (c.dy || 0), M = see(X, Y, c.z), cy = cos(c.yaw), sy = sin(c.yaw), W = c.w / 2, H = c.h / 2, R = see(X + cy * W, Y, c.z - sy * W), U = see(X, Y + H, c.z), r = c.roll, k = max(.01, c.s), a = [(R[0] - M[0]) / W, (R[1] - M[1]) / W], b = [(M[0] - U[0]) / H, (M[1] - U[1]) / H]; return [(a[0] * cos(r) + b[0] * sin(r)) * k * c.wide, (a[1] * cos(r) + b[1] * sin(r)) * k * c.wide, (b[0] * cos(r) - a[0] * sin(r)) * k, (b[1] * cos(r) - a[1] * sin(r)) * k, M[0], M[1], M[2]]; }
  card(g, c) {
    if (c.al < .02) return; const C = this.c, m = this.shape(c), far = clamp((c.z + 95) / 190, 0, 1), al = c.al * mix(.62, 1, far), w = c.w, h = c.h;
    // the streak it leaves when it is fast
    const T = c.trail; for (let i = 1; i < T.length; i++) { const d = hypot(T[i][0] - T[i - 1][0], T[i][1] - T[i - 1][1]), dt = max(.004, T[i - 1][2] - T[i][2]), q = clamp((d / dt - 130) / 420, 0, 1) * (1 - i / T.length); if (q < .02) continue; g.globalAlpha = q * .5 * al; g.strokeStyle = C.lit; g.lineCap = 'round'; g.lineWidth = max(1, w * .34 * c.s * (1 - i / T.length)); g.beginPath(); g.moveTo(T[i - 1][0], T[i - 1][1]); g.lineTo(T[i][0], T[i][1]); g.stroke(); }
    const r = max(w, h) * 1.05 * c.s, f = g.createRadialGradient(m[4], m[5], r * .2, m[4], m[5], r); f.addColorStop(0, `rgba(${C.rgb},${.34 + .4 * c.hot})`); f.addColorStop(1, `rgba(${C.rgb},0)`); g.globalAlpha = al; g.fillStyle = f; g.fillRect(m[4] - r, m[5] - r, 2 * r, 2 * r);
    if (c.kind === 'star') { g.fillStyle = c.hot > .3 ? C.hot : C.lit; g.beginPath(); g.arc(m[4], m[5], (2.6 + 2.4 * c.hot) * m[6] * c.s, 0, 7); g.fill(); g.globalAlpha = 1; return; }
    if (c.cut != null && c.cut < .5) { const q = c.cut / .5, W = w * c.s * 1.5, H = h * c.s * 1.25, at = z => [m[4] + W * (1 - 2 * z), m[5] - H * (1 - 2 * z)], A = at(max(0, q * 1.6 - .6)), B = at(min(1, q * 2.6)); c.slash = [A, B, 1 - q]; } else c.slash = null;
    for (const half of c.cut != null ? [-1, 1] : [0]) { g.save(); g.transform(m[0], m[1], m[2], m[3], m[4], m[5]); if (half) { const q = c.cut; g.translate(half * q * 13, half * q * 5 + q * q * 34); g.rotate(half * q * .5); g.beginPath(); g.moveTo(w, -h * .8); g.lineTo(-w, h * .8); g.lineTo(half * w * 2, half * h * 2); g.closePath(); g.clip(); }
      g.globalAlpha = al; g.beginPath(); g.roundRect(-w / 2, -h / 2, w, h, min(4.5, h * .4)); g.fillStyle = `rgba(${C.glass},${c.both || c.mode === 'hold' ? .62 : .80})`; g.fill(); const q = g.createLinearGradient(0, -h / 2, 0, h / 2); q.addColorStop(0, `rgba(${C.rgb},${.42 + .3 * c.hot})`); q.addColorStop(1, `rgba(${C.rgb},.14)`); g.fillStyle = q; g.fill(); g.strokeStyle = `rgba(${C.rgb},.32)`; g.lineWidth = 5; g.stroke(); g.strokeStyle = c.hot > .5 ? C.hot : C.lit; g.lineWidth = 1.7; g.stroke();
      g.fillStyle = c.hot > .5 ? C.hot : C.lit; g.save(); g.clip(); if (c.wide > 1.6) g.globalAlpha *= clamp(2.2 - c.wide, 0, 1); ART[c.kind](g, w, h, C, c); g.restore(); if (c.stamp > .01) { g.globalAlpha = al * min(1, c.stamp * 2); const z = mix(2.2, 1, ease(c.stamp)); g.scale(z, z); ART.seal(g, w, h, C); } g.restore(); }
    if (c.slash) { const [A, B, q] = c.slash; g.lineCap = 'round'; for (const [W, col, o] of [[11, C.lit, .4], [4, C.hot, 1]]) { g.globalAlpha = o * q; g.strokeStyle = col; g.lineWidth = W * q + .5; g.beginPath(); g.moveTo(A[0], A[1]); g.lineTo(B[0], B[1]); g.stroke(); } } // the stroke of his sword
    g.globalAlpha = 1;
  }
  linkDraw(g, front) { const C = this.c; for (const l of this.links) { const [a, b] = l; if (a.al < .05 || b.al < .05 || (a.z > 0 && b.z > 0 && a.y < 80 && b.y < 80) !== front) continue; const A = see(a.x, a.y, a.z), B = see(b.x, b.y, b.z); g.globalAlpha = min(a.al, b.al) * (.3 + .6 * min(a.hot, b.hot)); g.strokeStyle = C.lit; g.lineWidth = 1.3; g.beginPath(); g.moveTo(A[0], A[1]); g.lineTo(B[0], B[1]); g.stroke(); } g.globalAlpha = 1; }
  dust(g, front) { const C = this.c; for (const b of this.bits) { if (b.z >= 0 !== front) continue; const q = b.t / b.life, P = see(b.x, b.y, b.z); g.globalAlpha = (1 - q) ** 1.4; g.fillStyle = q < .3 ? C.hot : C.lit; g.beginPath(); g.arc(P[0], P[1], b.r * P[2] * (1 - q * .5), 0, 7); g.fill(); } if (front) for (const r of this.rings) { const q = r.t / .6, P = see(r.x, r.y, r.z), R = 8 + 52 * ease(q); g.globalAlpha = (1 - q); g.strokeStyle = C.hot; g.lineWidth = 3.4 * (1 - q) + .6; g.beginPath(); g.ellipse(P[0], P[1], R, R * r.flat, 0, 0, 7); g.stroke(); } g.globalAlpha = 1; }
  // a dial lying along the ring, with a mark for every little step back
  dialDraw(g, front) { const e = this.dial; if (e < .02) return; const C = this.c, o = .62 + .38 * e, at = (q, r) => see(126 * r * o * sin(q), 106 - 53 * cos(q), 92 * r * o * cos(q)); g.lineCap = 'round'; g.strokeStyle = C.lit; for (const r of [.86, 1.16]) { g.beginPath(); for (let i = 0; i <= 40; i++) { const q = (front ? -PI / 2 : PI / 2) + i / 40 * PI, p = at(q, r); g[i ? 'lineTo' : 'moveTo'](p[0], p[1]); } g.globalAlpha = e * (front ? .8 : .45); g.lineWidth = 1.6; g.stroke(); } for (let i = 0; i < 60; i++) { const q = this.phase + i / 60 * TAU, z = cos(q); if (z > 0 !== front) continue; const a = at(q, 1.16), b = at(q, i % 5 ? 1.10 : 1.03); g.globalAlpha = e * (.3 + .5 * max(0, z)); g.lineWidth = i % 5 ? 1.2 : 2.2; g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); } g.globalAlpha = 1; }

  /* ---------- a castle of light on his palm ---------- */
  build(dt) { const c = this.castle, [x, y] = this.hand('R'); c.x = near(c.x, x + 6, 14, dt); c.y = near(c.y, y + (hands?.on ? 27 : 17), 14, dt); c.z = 50; c.turn += dt * c.speed; c.speed = near(c.speed, .55, 1.4, dt); c.t += dt; c.parts.forEach((p, i) => { const want = !c.end && c.t > i * c.gap; p.p = want ? min(1, p.p + dt / .42) : c.end ? max(0, p.p - dt / .22) : p.p; }); if (c.end && c.parts.every(p => p.p <= 0)) this.castle = null; }
  castleDraw(g) {
    const c = this.castle, C = this.c, k = c.size, q = c.turn, faces = [], put = (x, y, z) => { const X = x * cos(q) + z * sin(q), Z = z * cos(q) - x * sin(q); return see(c.x + X * k, c.y + y * k, c.z + Z * k); }, deep = (x, z) => z * cos(q) - x * sin(q);
    const l = g.createRadialGradient(...see(c.x, c.y + 10, c.z).slice(0, 2), 2, ...see(c.x, c.y + 10, c.z).slice(0, 2), 44); l.addColorStop(0, `rgba(${C.rgb},.42)`); l.addColorStop(1, `rgba(${C.rgb},0)`); g.fillStyle = l; g.globalAlpha = min(1, c.parts[0].p); const M = see(c.x, c.y + 10, c.z); g.fillRect(M[0] - 44, M[1] - 44, 88, 88);
    for (const p of c.parts) { if (p.p < .01) continue; const e = ease(p.p), up = (1 - e) * 1.1, [x, y, z, w, h, d, roof] = p.b, X = [x - w / 2, x + w / 2], Z = [z - d / 2, z + d / 2], y0 = y + up, y1 = y0 + h * mix(.2, 1, e); if (roof) { const t = [x, y1, z]; [[0, 0, 1, 0], [1, 0, 1, 1], [1, 1, 0, 1], [0, 1, 0, 0]].forEach(([a, b, m, n]) => faces.push({ e, z: deep((X[a] + X[m]) / 2, (Z[b] + Z[n]) / 2), P: [[X[a], y0, Z[b]], [X[m], y0, Z[n]], t], roof })); continue; }
      [[0, 0, 1, 0], [1, 0, 1, 1], [1, 1, 0, 1], [0, 1, 0, 0]].forEach(([a, b, m, n]) => faces.push({ e, z: deep((X[a] + X[m]) / 2, (Z[b] + Z[n]) / 2), P: [[X[a], y0, Z[b]], [X[m], y0, Z[n]], [X[m], y1, Z[n]], [X[a], y1, Z[b]]] })); faces.push({ e, z: deep(x, z) + .02, P: [[X[0], y1, Z[0]], [X[1], y1, Z[0]], [X[1], y1, Z[1]], [X[0], y1, Z[1]]] }); }
    faces.sort((a, b) => a.z - b.z); g.lineJoin = 'round'; for (const f of faces) { g.beginPath(); f.P.forEach((p, i) => { const s = put(...p); g[i ? 'lineTo' : 'moveTo'](s[0], s[1]); }); g.closePath(); g.globalAlpha = f.e; g.fillStyle = `rgba(${C.glass},.52)`; g.fill(); g.fillStyle = `rgba(${C.rgb},${f.roof ? .5 : .2})`; g.fill(); g.strokeStyle = C.lit; g.lineWidth = 1.1; g.stroke(); }
    const f = c.parts[c.parts.length - 1].p; if (f > .5) { const a = put(0, 1.42, 0), b = put(0, 1.86, 0), w = 9 * ease((f - .5) * 2), v = 2 * sin(this.t * 5); g.globalAlpha = 1; g.strokeStyle = C.hot; g.lineWidth = 1.3; g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); g.fillStyle = '#ef5a41'; g.beginPath(); g.moveTo(b[0], b[1]); g.quadraticCurveTo(b[0] + w * .5, b[1] + 1 + v, b[0] + w, b[1] + 3); g.quadraticCurveTo(b[0] + w * .5, b[1] + 5 + v, b[0], b[1] + 6); g.fill(); } g.globalAlpha = 1; }
  raise() { const T = [], tower = (x, z) => { T.push({ b: [x, 0, z, .34, .8, .34], p: 0 }, { b: [x, .8, z, .44, .42, .44, 1], p: 0 }); }; T.push({ b: [0, -.08, 0, 1.7, .08, 1.7], p: 0 }); for (const [x, z] of [[-.6, -.6], [.6, -.6], [.6, .6], [-.6, .6]]) tower(x, z); T.push({ b: [0, 0, -.6, .9, .45, .14], p: 0 }, { b: [.6, 0, 0, .14, .45, .9], p: 0 }, { b: [0, 0, .6, .9, .45, .14], p: 0 }, { b: [-.6, 0, 0, .14, .45, .9], p: 0 }, { b: [0, 0, 0, .5, 1.05, .5], p: 0 }, { b: [0, 1.05, 0, .62, .42, .62, 1], p: 0 }); const [x, y] = this.hand('R'); this.castle = { x: x + 6, y: y + (hands?.on ? 27 : 17), z: 50, turn: .5, speed: .55, t: 0, gap: .2, size: 27, parts: T }; return this.castle; }
}
return { Light, see, ART };
})();
