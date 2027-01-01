/* What Green, Kettle and Ronin do for each task. An act only says where things should be at this moment; the springs do the moving.
   Hands float beside a round body: resting at 80 out and 163 down, chest 160, over the head 50. */
(() => {
const { sin, cos, abs, min, max, PI, floor, random } = Math, { ease, clamp, mix, RAD } = Trio;
const hand = (p, a, s, out, y, kind = 'fist', dir = 0, item, lean = 0) => { p[s + 'X'] = out; p[s + 'Y'] = y; p[s + 'A'] = dir * RAD; p.k[s] = kind; if (item) { a.want[s] = item; p[s + 'N'] = lean * RAD; } };
const two = (p, a, ...r) => { hand(p, a, 'L', ...r); hand(p, a, 'R', ...r); }, middle = (p, a, what, x = 0, y = 0, turn = 0) => { a.want.C = what; p.pgx = x; p.pgy = y; p.pgr = turn; }, show = (p, a, id) => { a.want.S = id; };
const key = (t, ...k) => { if (t <= k[0]) return k[1]; for (let i = 2; i < k.length; i += 2) if (t < k[i]) return mix(k[i - 1], k[i + 1], ease((t - k[i - 2]) / (k[i] - k[i - 2]))); return k[k.length - 1]; };
const on = (t, a, b, f = .15) => ease((t - a) / f) * (1 - ease((t - b) / f)), hop = (t, hz) => abs(sin(t * PI * hz)), foot = (p, s, x, y, a = 0) => { p[s + 'FX'] = x; p[s + 'FY'] = y; p[s + 'FA'] = a * RAD; }, rnd = (a, b) => a + random() * (b - a), side = a => a.aim[0] < 0 ? ['L', 'R', -1] : ['R', 'L', 1];
const sit = (p, d = 13) => { p.by = d; foot(p, 'L', 9, -1, -8); foot(p, 'R', 9, -1, -8); }, happy = p => { p.es = 1; p.ms = 1; };
const gait = (p, a, lift = 10) => { const w = a.stride, d = Math.sign(a.vx) || 1; p.ny = d * 1.2; p.cy = d; p.lx = d * .6; p.stiff = 2; for (const [s, h, k] of [['R', 0, 1], ['L', PI, -1]]) foot(p, s, k * cos(w + h) * 11, max(0, sin(w + h)) * lift, -k * d * max(0, sin(w + h)) * 18); p.by = -3 * abs(sin(w)); p.br = d * .06 + .05 * sin(w); hand(p, a, 'R', 80, 160 + 9 * cos(w)); hand(p, a, 'L', 80, 160 - 9 * cos(w)); return w; };
const kick = (p, a, t, hz) => { foot(p, 'L', 2 * sin(t * hz), 5 + 6 * sin(t * hz), -22 * sin(t * hz)); foot(p, 'R', -2 * sin(t * hz), 5 - 6 * sin(t * hz), 22 * sin(t * hz)); p.by = -4; p.rot = clamp(a.vx * .09, -.4, .4); p.stiff = 1.6; };
const steam = (a, n = 1, x = 120, y = 66) => { for (let i = 0; i < n; i++) a.puff('steam', x + rnd(-34, 34), y, { vx: rnd(-16, 16), vy: rnd(-46, -30), life: rnd(.8, 1.2), s: rnd(.6, 1), grow: .7 }); };
const base = { // what a round body does the same way for all three
  crouch(p, a) { p.by = 10; p.sq = -.09; two(p, a, 84, 172); p.stiff = 2; }, leap(p, a) { const d = Math.sign(a.vx) || 1; two(p, a, 84, 128); foot(p, 'L', 0, 5, -24); foot(p, 'R', 2, 2, 20); p.rot = d * .16; p.ny = d; p.cy = d * .7; p.sq = .06; p.stiff = 1.8; },
  land(p, a, s) { p.by = 11 * max(0, 1 - s / .45); p.sq = -.13 * max(0, 1 - s / .3); two(p, a, 88, 150 + 13 * min(1, s * 3)); p.stiff = 2.2; }, fall(p, a, s) { two(p, a, 84, 96 + 7 * sin(s * 20), 'open', 160); foot(p, 'L', 3, 5, -14); foot(p, 'R', 3, 1, 14); p.eo = 1.3; p.mo = .6; p.stiff = 1.8; },
  walk(p, a) { gait(p, a); },
};

/* ================= GREEN: curious, quick, says it with his face ================= */
Trio.acts.green = Object.assign({}, base, {
  stand(p, a, t) { p.breath = sin(t * 1.9); two(p, a, 80, 163 + p.breath * 1.6); p.ms = .8; },
  quirks: {
    hat: [2.4, (p, a, s) => { const l = on(s, .45, 1.5, .25); hand(p, a, 'R', mix(58, 66, l), mix(96, 62, l) + 0); p.u = l; p.hr = .07 * l; p.es = l > .5 ? 1 : 0; p.ms = 1; p.nx = .5 * l; }],
    look: [4, (p, a, s) => { const x = key(s, .3, -.9, 1.4, -.9, 1.9, .9, 3.2, .9); p.own = 1; p.lx = x; p.ny = x * 1.2; p.ly = .4; p.nx = .5; hand(p, a, x > 0 ? 'R' : 'L', 46, 168, 'fist', 0, 'glass', x > 0 ? 8 : 8); p.bx = x * 4; p.eo = 1.15; }],
    game: [4.4, (p, a, s) => { if (s < 3.4) show(p, a, 'game'); else { happy(p); p.y = 9 * on(s, 3.5, 3.7, .12); } two(p, a, 68, 158 + 3 * sin(s * 11)); p.hr = .03 * sin(s * 5); }],
  },
  wave(p, a, s) { hand(p, a, 'R', 86 + 9 * sin(s * 11), 82 + 3 * cos(s * 11), 'open', 178 - 22 * sin(s * 11)); happy(p); p.hr = .06 * sin(s * 5.5); p.y = 8 * on(s, .05, .2, .12); p.u = .5 * on(s, .1, .4, .15); },
  listen(p, a, s) { show(p, a, 'sound'); hand(p, a, 'R', 80, 112, 'open', 150); p.hr = .1; p.by = 1.5 * sin(s * 3); },
  talk(p, a, s) { p.mo = a.voice; const b = floor(s * 1.1) % 2; hand(p, a, b ? 'R' : 'L', 82, 134 + 5 * sin(s * 7), 'open', 120); hand(p, a, b ? 'L' : 'R', 80, 162); p.ny = b ? .5 : -.5; p.hr = b ? .05 : -.05; p.ms = .9; p.by = -2 * a.voice; },
  ask(p, a, s) { show(p, a, 'what'); two(p, a, 90, 140 - 6 * on(s, .1, .6), 'open', 130); p.hr = .13 * sin(s * 1.8 + .6); },
  read(p, a, s) { p.own = 1; const q = (s * .55) % 1, r = floor(s * .55) % 4; middle(p, a, 'scroll', -6, 16); hand(p, a, 'R', 8 + q * 34, 162 + r * 6, 'fist', 0, 'glass', 24); hand(p, a, 'L', 52, 186); p.nx = 1; p.ly = .7; p.lx = -.5 + q * 1.1; p.ny = -.2 + q * .5; p.eo = .9; p.ms = .5; },
  think(p, a, s) { p.own = 1; show(p, a, 'dots'); hand(p, a, 'R', 26, 184 + 2 * sin(s * 4)); hand(p, a, 'L', 72, 168); p.hr = -.09 + .03 * sin(s * 1.4); foot(p, 'R', 3, 0, -16 * hop(s, 1.5)); },
  work(p, a, s) { // five sheets into the bag; a row of dots on his face counts them
    p.own = 1; p.w = 1; const d = a.prog * 5, k = a.prog >= 1 ? 1 : min(1, (d - floor(d)) * 1.12), x = mix(-80, 56, k); if (k > .1 && k < .9) a.want.C = 'sheet'; p.pgx = x; p.pgy = -24 - 118 * sin(k * PI) + 26 * k; p.pgr = k * 1.1 - .4; hand(p, a, 'L', 80, 152 - 46 * on(k, .06, .3, .12), k > .1 && k < .5 ? 'open' : 'fist', 160); hand(p, a, 'R', 78, 178 - 8 * on(k, .8, .97, .08)); p.ny = x / 90; p.lx = x / 80; p.ly = .5 - 1.4 * sin(k * PI); p.hr = x * .0006; p.stiff = 1.7; },
  point(p, a, s) { const [S, O, k] = side(a); hand(p, a, S, 96 + 4 * sin(s * 6), 134 - a.aim[1] * 14, 'point', 92 + a.aim[1] * 40); hand(p, a, O, 78, 164); p.ny = k * 1.3; p.cy = k; p.lx = k; p.hr = k * .05; p.bx = k * 4; if (s % 3 > 1.2) show(p, a, 'arrow'); p.ms = 1; },
  bag(p, a, s) { p.own = 1; show(p, a, s < 1 ? 'bag' : null); p.ny = .7; p.cy = .4; p.lx = .7; p.ly = 1; const r = key(s, .6, 0, 1.2, 1); hand(p, a, 'R', mix(50, 92, r), mix(178, 112, r), 'fist', 0, s > .7 ? 'sheet' : null, 8 * sin(s * 3)); hand(p, a, 'L', 34, 184); p.eo = 1.1; p.ms = 1; if (s > 1.4) p.es = 1; },
  found(p, a, s) { p.y = 24 * on(s, .1, .45, .14); show(p, a, s > .2 ? 'star' : null); two(p, a, 88, 78 + 5 * sin(s * 13), 'open', 165); p.u = .8 * on(s, .15, .6, .15); happy(p); if (a.every('s', .35)) a.puff('spark', rnd(20, 220), rnd(-10, 70), { vy: -10, life: .7, s: 1.3 }); },
  done(p, a, s) { show(p, a, 'yes'); two(p, a, 84, 146 - 8 * on(s, .1, .4), 'thumb'); p.y = 9 * hop(s, 1.6) * on(s, 0, 1.4, .1); happy(p); p.hr = .05 * sin(s * 4); },
  fail(p, a, s) { if (s < 1.7) show(p, a, 'no'); sit(p, 12); two(p, a, 78, 190, 'open', 20); p.nx = 1.6; p.eo = .8; p.ea = -.9; p.ms = -1; p.ly = .8; p.hr = .08; p.sq = -.05; if (s > 1.6 && a.every('d', 1.3)) a.puff('drop', 146, 140, { vy: 10, g: 90, life: .8 }); },
  warn(p, a, s) { if (floor(s * 2.4) % 3 < 2) show(p, a, 'stop'); two(p, a, 60, 122, 'open', 178); p.ea = .8; p.ms = -.7; p.bx = 1.6 * sin(s * 36) * on(s, 0, .35); p.stiff = 1.6; },
  love(p, a, s) { const b = sin(s * PI * 2); if (floor(s) % 2) show(p, a, 'heart'); happy(p); p.y = 10 * hop(s, 2); p.hr = .13 * b; p.bx = 7 * b; hand(p, a, 'R', 86, 110 + 34 * b, 'fist'); hand(p, a, 'L', 86, 110 - 34 * b, 'fist'); p.stiff = 1.7; if (a.every('n', .6)) a.puff('note', rnd(20, 220), 50, { vx: rnd(-14, 14), life: 1.2 }); },
  squish(p, a, s) { p.sq = -.24 * on(s, 0, .17, .06); p.eo = 1.3; p.mo = .6; p.u = on(s, .1, .3, .1); two(p, a, 94, 150, 'open', 100); p.stiff = 2; },
  held(p, a, s, t) { kick(p, a, t, 10); two(p, a, 88, 92 + 6 * sin(t * 12), 'open', 165); p.eo = 1.3; p.mo = .7; p.u = .25; },
  sleep(p, a, s) { sit(p, 14); two(p, a, 58, 184); p.eo = 0; p.ms = .3; p.breath = 1.9 * sin(s * 1.2); p.nx = 1.5; p.u = -.32; p.hr = .06; if (a.every('z', 2.1, .8)) a.puff('z', 186, 74, { vx: 12, vy: -20, life: 2, s: .8, grow: .35 }); },
});

/* ================= KETTLE: a knight who is mostly pot. Brass signs, a fire that shows through his holes, and one breath of steam when his lid opens (three.js) ================= */
Trio.acts.kettle = Object.assign({}, base, {
  stand(p, a, t) { p.breath = sin(t * 1.5); two(p, a, 84, 164 + p.breath * 1.3); },
  quirks: {
    vent: [2.8, (p, a, s) => { const l = on(s, .5, 1.7, .22); hand(p, a, 'R', 46, 78 - 30 * l); p.u = l * .95; p.hr = -.04 * l; p.eo = l > .4 ? .12 : 1; }],
    drill: [3, (p, a, s) => { const q = key(s, .3, 0, 1.1, 1, 1.5, 1, 2.3, 2); hand(p, a, 'R', 56, 134 - 30 * sin(min(q, 1) * PI), 'fist', 0, 'sword', 4 + 360 * q); p.ea = .4; p.stiff = 1.5; p.lx = .8; p.ny = .4; }],
    knock: [2.5, (p, a, s) => { const k = max(0, sin((s - .5) * 13)) * on(s, .5, 1.2, .1); hand(p, a, 'R', 74 - 14 * k, 104); p.ly = -.7; p.lx = .7; p.hr = -.05 * k; if (s > .6 && s < 1.5 && a.every('r', .48, .6)) a.puff('ring', 196, 96, { vy: 0, vx: 30, life: .5, s: 1.3 }); if (s > 1.6) { p.ly = .2; p.eo = 1.25; } }],
  },
  wave(p, a, s) { if (s < .75) { hand(p, a, 'R', 22, 168); p.nx = .8; p.hy = 5; p.eo = .3; } else { hand(p, a, 'R', 94 + 8 * sin(s * 10), 84, 'open', 178 - 20 * sin(s * 10)); p.es = 1; p.u = .35 * hop(s, 2.4); } },
  listen(p, a, s) { show(p, a, 'sound'); p.u = .06 + a.voice * .2; p.hr = -.07; hand(p, a, 'L', 86, 112, 'open', 150); p.eo = 1.1; },
  talk(p, a, s) { p.u = a.voice * .55; const b = floor(s * .95) % 2; hand(p, a, b ? 'R' : 'L', 90, 132 + 5 * sin(s * 6), 'open', 115); p.ny = b ? .4 : -.4; p.hr = b ? .03 : -.03; },
  ask(p, a, s) { show(p, a, 'what'); two(p, a, 94, 142 - 7 * on(s, .1, .5), 'open', 112); p.hr = -.1; p.eo = 1.15; p.ly = -.4; p.lx = -.5; },
  read(p, a, s) { p.own = 1; middle(p, a, 'scroll', 0, 20 + sin(s * 1.5)); two(p, a, 46, 190); const q = (s * .5) % 1; p.nx = .9; p.lx = -.8 + q * 1.6; p.ly = .5; p.eo = .85; if (s % 4 > 3.3) { p.u = .25; p.eo = 1.2; } },
  think(p, a, s) { p.own = 1; show(p, a, 'dots'); hand(p, a, 'R', 24, 184 + 2 * sin(s * 4)); hand(p, a, 'L', 78, 168); p.lx = .8 * sin(s * 1.2); p.ly = -.7; p.hr = .06; p.u = .06 * hop(s, 3); },
  work(p, a, s) { // comes to the boil: the more he shakes and the more holes are lit, the further he is
    p.own = 1; const h = a.prog; sit(p, 5); two(p, a, mix(84, 74, h), 178); p.ea = .3 + .5 * h; p.eo = 1; p.bx = h * 2.2 * sin(s * 41); p.u = h * h * (.16 + .16 * abs(sin(s * 19))) + (h > .97 ? .5 : 0); p.hr = h * .025 * sin(s * 33); p.sq = .03 * h; p.stiff = 2.4; },
  point(p, a, s) { const [S, O, k] = side(a); hand(p, a, S, 47, 178 - a.aim[1] * 10, 'fist', 0, 'sword', 78 - a.aim[1] * 40); hand(p, a, O, 76, 164); p.ny = k * 1.2; p.cy = k; p.lx = k; p.ea = .3; p.bx = -k * 3; },
  bag(p, a, s) { // keeps his files where the tea should be
    p.own = 1; const l = on(s, .25, 9, .3); hand(p, a, 'L', 54, 78 - 34 * l); p.u = l * 1.25; hand(p, a, 'R', key(s, .5, 84, .9, 24), key(s, .5, 150, .9, 66, 1.3, 86, 1.8, 30), 'fist', 0, s > 1.25 ? 'sheet' : null, 10 + 5 * sin(s * 3)); p.ly = -1; p.lx = .3; p.eo = 1.15; },
  found(p, a, s) { p.y = 20 * on(s, .1, .4, .14); hand(p, a, 'R', 90, 104, 'fist', 0, 'sword', 8 + 6 * sin(s * 9)); hand(p, a, 'L', 90, 112 + 4 * sin(s * 9)); p.u = key(s, .15, 0, .35, 1, 1, .1); p.es = 1; if (s > .2) show(p, a, 'star'); if (a.every('g', .7, .4)) a.puff('spark', 218, 8, { vy: 0, life: .7, s: 1.7 }); },
  done(p, a, s) { show(p, a, s > .5 ? 'yes' : null); p.u = 1.1 * on(s, .08, .3, .1); hand(p, a, 'R', 86, 146, 'thumb'); hand(p, a, 'L', 80, 166); if (s > .4) p.es = 1; p.y = 7 * on(s, .1, .25, .1); },
  fail(p, a, s) { show(p, a, 'no'); sit(p, 9); p.u = -.12; p.hr = .09; p.nx = 1; p.eo = .7; p.ea = -.9; p.ly = .8; two(p, a, 80, 192); p.sq = -.05; p.ny = .2 * sin(s * 2.2); },
  warn(p, a, s) { show(p, a, 'stop'); hand(p, a, 'L', 72, 124, 'open', 178); hand(p, a, 'R', 70, 158, 'fist', 0, 'sword', -38); p.ea = .9; p.by = 5; foot(p, 'L', 6, 0); foot(p, 'R', 6, 0); p.bx = 1.4 * sin(s * 38) * on(s, 0, .4); p.stiff = 1.6; },
  love(p, a, s) { const b = sin(s * PI * 2.2); p.es = 1; p.hr = .1 * b; p.bx = 6 * b; p.by = -6 * hop(s, 2.2); p.u = .45 * hop(s, 4.4); hand(p, a, 'R', 90, 118 + 22 * b, 'fist', 0, 'sword', 26 * b); hand(p, a, 'L', 90, 118 - 22 * b, 'open', 150); p.stiff = 1.7; if (a.every('n', .55)) a.puff('note', rnd(30, 210), 46, { vx: rnd(-14, 14), life: 1.2 }); },
  squish(p, a, s) { p.sq = -.16 * on(s, 0, .16, .06); p.u = on(s, .08, .26, .08); p.eo = 1.3; two(p, a, 98, 152, 'open', 100); p.bx = 2.4 * sin(s * 52) * (1 - s / .75); p.stiff = 2; if (a.every('r', .2, .1)) { a.puff('ring', 214, 120, { vy: 0, vx: 30, life: .45, s: 1.5 }); a.puff('ring', 26, 120, { vy: 0, vx: -30, life: .45, s: 1.5, r: PI }); } },
  held(p, a, s, t) { kick(p, a, t, 12); hand(p, a, 'R', 94, 118 + 9 * sin(t * 13), 'fist', 0, 'sword', 30 * sin(t * 13)); hand(p, a, 'L', 92, 110 - 6 * sin(t * 13)); p.ea = .8; p.u = .3 + .15 * sin(t * 15); },
  walk(p, a) { const w = gait(p, a, 8); p.u = .1 * hop(w / PI, 1); hand(p, a, 'R', 86, 150 + 4 * cos(w), 'fist', 0, 'sword', 14 + 4 * sin(w)); },
  sleep(p, a, s) { const n = sin(s * 1.25); sit(p, 9); two(p, a, 74, 192); p.eo = 0; p.breath = 1.4 * n; p.u = .02 + .16 * max(0, n); p.nx = .8; if (a.every('z', 2.5, 1)) a.puff('z', 196, 60, { vx: 12, vy: -20, life: 2, s: .8, grow: .35 }); },
});

/* ================= RONIN: calm, tidy, and answers with a flick of his fan ================= */
const fan = (p, a, s, id, x = 84, y = 128, lean = 0) => { show(p, a, id); hand(p, a, 'L', x, y, 'fist', 0, 'fan', lean); };
Trio.acts.ronin = Object.assign({}, base, {
  stand(p, a, t) { p.breath = sin(t * 1.35); two(p, a, 82, 166 + p.breath * 1.2); p.ms = .4; },
  quirks: {
    cool: [3.6, (p, a, s) => { hand(p, a, 'L', 78, 140, 'fist', 0, 'fan', 16 + 20 * sin(s * 9)); p.eo = .12; p.ms = .9; p.hr = .03 * sin(s * 2); p.nx = -.4; }],
    glint: [3.4, (p, a, s) => { hand(p, a, 'R', 86, key(s, 0, 160, .5, 140), 'fist', 0, 'katana', key(s, .5, 16, 1.2, -14, 2.6, -14, 3, 12)); p.lx = .9; p.ly = -.3; p.ny = .8; p.eo = .8; if (a.every('g', 9, 1.4)) a.puff('spark', 188, 44, { vy: 0, life: .6, s: 1.6 }); }],
    fly: [3.6, (p, a, s) => { const x = sin(s * 3.1), y = cos(s * 4.3); p.own = 1; p.lx = x; p.ly = y * .7 - .3; p.ny = x * .9; if (s > 2.1) { hand(p, a, 'R', 74, 104, s > 2.35 ? 'fist' : 'open', 150); p.lx = .9; p.ly = -.2; p.ny = .8; p.ea = .3; } if (s > 2.7) { p.es = 1; p.ms = 1; } }],
  },
  wave(p, a, s) { const b = on(s, .1, .85, .25); p.nx = 2 * b; p.hy = 9 * b; p.by = 4 * b; two(p, a, mix(82, 22, b), mix(166, 176, b)); p.eo = 1 - .9 * b; p.ms = .7; if (s > 1.05) { hand(p, a, 'R', 90 + 7 * sin(s * 8), 88, 'open', 178 - 16 * sin(s * 8)); happy(p); } },
  listen(p, a, s) { fan(p, a, s, 'sound', 88, 134, -6); hand(p, a, 'R', 84, 116, 'open', 150); p.hr = .08; p.hy = 2 * a.voice; p.eo = 1.08; },
  talk(p, a, s) { p.mo = .1 + a.voice * .8; const b = floor(s * .85) % 2; hand(p, a, b ? 'R' : 'L', 88, 136 + 4 * sin(s * 6), 'open', 115); p.ny = b ? .4 : -.4; p.hr = b ? .04 : -.04; p.hy = 2 * sin(s * 5); },
  ask(p, a, s) { fan(p, a, s, 'what', 92, 132, -8); hand(p, a, 'R', 94, 142, 'open', 125); p.hr = .11; p.eo = 1.12; p.ms = -.3; p.ly = -.3; },
  read(p, a, s) { p.own = 1; middle(p, a, 'scroll', 0, 20 + sin(s * 1.4)); two(p, a, 48, 192); const q = (s * .5) % 1; p.nx = .8; p.lx = -.7 + q * 1.4; p.ly = .6; p.eo = .8; if (s % 5 > 4.2) { p.hy = 5; p.ms = 1; } },
  think(p, a, s) { p.own = 1; sit(p, 11); fan(p, a, s, 'dots', 88, 134, -6); hand(p, a, 'R', 24, 190); p.eo = .12; p.ms = .1; p.hr = -.05 + .02 * sin(s * 1.3); },
  work(p, a, s) { // cleans the rust off his sword: clean steel is how far he is
    p.own = 1; sit(p, 11); middle(p, a, 'blade', -52, 24, 1.48); hand(p, a, 'L', 64, 197); const x = -44 + a.prog * 100 + 7 * sin(s * 14); hand(p, a, 'R', 0, 0); p.RX = x; p.RY = 186 - (x + 44) * .1; p.nx = 1; p.ny = clamp(x / 90, -1, 1); p.lx = clamp(x / 60, -1, 1); p.ly = 1; p.eo = .85; p.ea = .2; p.ms = .2; if (a.every('shine', .5)) a.puff('spark', 120 + x, 182, { vy: -26, vx: rnd(-20, 20), life: .5, s: .9, c: '#fff3c4' }); },
  point(p, a, s) { const [S, O, k] = side(a); hand(p, a, S, 41, 180 - a.aim[1] * 10, 'fist', 0, 'katana', 78 - a.aim[1] * 40); hand(p, a, O, 78, 166); p.ny = k * 1.2; p.cy = k; p.lx = k; p.ea = .35; p.ms = .2; foot(p, S, 8, 0); },
  bag(p, a, s) { sit(p, 9); middle(p, a, 'bundle', 0, 12 - 7 * on(s, .2, 9, .4) + sin(s * 2)); two(p, a, 40, 194); p.nx = .7; p.ly = .7; p.ms = 1; if (s > .8) p.es = 1; },
  found(p, a, s) { p.y = 26 * on(s, .15, .5, .15); hand(p, a, 'R', 88, 100, 'fist', 0, 'katana', 8 + 5 * sin(s * 8)); hand(p, a, 'L', 86, 128); happy(p); p.mo = .5; if (a.every('g', .7, .45)) a.puff('spark', 214, -4, { vy: 0, life: .7, s: 1.8 }); },
  done(p, a, s) { // one clean cut, sword away, then the fan
    if (s < .95) { const q = key(s, .24, 0, .4, 1, .75, 1); p.RX = mix(-10, 42, q); p.RY = mix(150, 172, q); a.want.R = 'katana'; p.RN = mix(-100, 80, q) * RAD; hand(p, a, 'L', 78, 170); p.ea = .7; p.ms = 0; p.ny = mix(-1, 1, q); p.cy = p.ny * .7; p.stiff = 2.2; }
    else { fan(p, a, s, 'yes', 86, 118 - 6 * on(s, 1.2, 1.4), -4 + 8 * on(s, 1.1, 1.3, .1)); hand(p, a, 'R', 84, 148, 'thumb'); happy(p); p.nx = 1.2 * on(s, 1.7, 2, .2); } },
  fail(p, a, s) { sit(p, 13); fan(p, a, s, 'no', 88, 146, -14); hand(p, a, 'R', 78, 194, 'open', 15); p.nx = 2; p.hy = 5; p.hr = .06; p.eo = .7; p.ea = -.9; p.ms = -1; p.ly = .7; if (a.every('d', 1.4, .8)) a.puff('drop', 148, 138, { vy: 10, g: 90, life: .8 }); },
  warn(p, a, s) { fan(p, a, s, 'stop', 86, 122); hand(p, a, 'R', 76, 154, 'fist', 0, 'katana', -40); p.by = 5; foot(p, 'L', 7, 0); foot(p, 'R', 7, 0); p.ea = .85; p.ms = -.6; p.bx = 1.4 * sin(s * 36) * on(s, 0, .35); p.stiff = 1.6; },
  love(p, a, s) { const b = sin(s * PI * 1.8); happy(p); p.mo = .4 + .3 * abs(b); p.hr = .09 * b; p.bx = 6 * b; p.by = -5 * hop(s, 1.8); hand(p, a, 'L', 88, 118 - 16 * b, 'fist', 0, 'fan', 28 * b); hand(p, a, 'R', 88, 118 + 26 * b, 'open', 150); if (a.every('n', .65)) a.puff('note', rnd(30, 210), 46, { vx: rnd(-14, 14), life: 1.2 }); },
  squish(p, a, s) { p.sq = -.2 * on(s, 0, .16, .06); p.u = .9 * on(s, .08, .28, .1); p.eo = 1.3; p.mo = .4; p.ms = 0; two(p, a, 94, 152, 'open', 100); p.stiff = 2; },
  held(p, a, s, t) { kick(p, a, t, 13); two(p, a, 90, 126 + 8 * sin(t * 13)); p.ea = .9; p.ms = -.8; p.mo = .25; p.u = .2; },
  walk(p, a) { gait(p, a, 11); p.ea = .15; },
  sleep(p, a, s) { sit(p, 13); const n = (s % 6.5) / 6.5, nod = n < .82 ? ease(n / .82) : 0; two(p, a, 42, 192); p.eo = n > .84 && n < .93 ? .9 : 0; p.nx = 2 * nod; p.hy = 7 * nod; p.hr = .09 * nod; p.u = -.25 * nod; p.ms = .1; p.breath = 1.5 * sin(s * 1.3); if (nod > .3 && a.every('z', 1.9)) a.puff('z', 192, 62, { vx: 12, vy: -20, life: 2, s: .8, grow: .35 }); },
});
})();
