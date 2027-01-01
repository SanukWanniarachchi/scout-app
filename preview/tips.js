/* Kettle's floating fingertips from pictures. Load it after hands.js, which moves them; here they are only drawn: one picture of a fingertip and one of his ball from every side
   (three/tips.webp, made by tools/bake_tips.mjs), each put where a finger is. So every finger still moves by itself, and his window needs no graphics card.
   Between two pictures it turns the nearer ones the last few degrees and lets one fade into the other, so nothing jumps. */
const TIPS = (() => {
const { sin, cos, asin, atan2, abs, min, max, PI, floor, ceil, hypot } = Math, U = 78, clamp = (x, a, b) => min(b, max(a, x));
const MAP = { K: 3.2, N: 24, off: .085, palm: [.1539, .1498, .1416], tip: { r: .0684, long: .85, side: 58, rows: 9 }, ball: { side: 90, rows: 13 } }; // K: dots for one of his units
const W = MAP.N * MAP.ball.side, H = MAP.tip.rows * MAP.tip.side + MAP.ball.rows * MAP.ball.side, SIZES = [1, .5, .25, .125], have = {}; let now = null;
function sheet(need) { // need: dots on the screen for one of his units
  let k = 1; for (const q of SIZES) if (q * MAP.K >= need * .8) k = q;
  if (!have[k]) { have[k] = { at: null }; const im = new Image(); im.src = 'three/tips.webp'; im.decode().then(() => createImageBitmap(im, { resizeWidth: ceil(W * k), resizeHeight: ceil(H * k), resizeQuality: 'high' })).then(b => have[k].at = [k, b]); }
  if (have[k].at) return now = have[k].at; return now;
}
// a picture pointing along d (x right, y up, z towards you), with its middle at x, y (y down). big: how much larger than it was painted
function put(g, sh, M, top, d, x, y, big) {
  const l = hypot(d[0], d[1], d[2]) || 1, a = (atan2(d[1], d[0]) / (2 * PI) * MAP.N + MAP.N) % MAP.N, b = (asin(clamp(d[2] / l, -1, 1)) / PI + .5) * (M.rows - 1), i = floor(a), j = min(M.rows - 2, floor(b)), u = a - i, v = b - j, f = sh[0], w = M.side / MAP.K * big, al = g.globalAlpha; let sum = 0;
  g.translate(x, y); for (const [di, dj, q] of [[0, 0, (1 - u) * (1 - v)], [1, 0, u * (1 - v)], [0, 1, (1 - u) * v], [1, 1, u * v]].sort((p, q) => q[2] - p[2])) { if (q < .03) continue; sum += q; const turn = -(u - di) * 2 * PI / MAP.N; g.globalAlpha = al * q / sum; g.rotate(turn); g.drawImage(sh[1], (i + di) % MAP.N * M.side * f, (top + (j + dj) * M.side) * f, M.side * f, M.side * f, -w / 2, -w / 2, w, w); g.rotate(-turn); }
  g.translate(-x, -y); g.globalAlpha = al;
}
// one hand; g stands at its middle. fingers: only the ones that go before what he holds, so without his thumb. rest(g, big, al): his plain ball, as it is without fingers
function draw(g, h, fingers = false, big = 1, need = 2, rest = null) {
  let sh = sheet(need * big); if (sh && sh[1].ready === false) sh = null; /* the app is still reading it: his plain hands meanwhile */ if (!sh || h.out < .02) { if (!fingers && rest) rest(1, 1); return; } const Q = h.solve(), P = Q.P, l = [], s = Q.palm[0] / MAP.palm[0], al = g.globalAlpha, there = min(1, h.out * 2.5);
  for (let i = fingers ? 1 : 0; i < Q.n; i++) { if (h.g[i] < .02) continue; const o = i * 16, c = [P[o + 8], P[o + 9], P[o + 10]], e = [P[o + 12], P[o + 13], P[o + 14]], m = c.map((v, j) => v * .325 + e[j] * .675); l.push({ d: e.map((v, j) => v - c[j]), x: m[0], y: m[1], z: m[2], r: P[o + 15] / MAP.tip.r }); }
  l.sort((p, q) => p.z - q.z); let ball = fingers; const body = () => { ball = true; if (rest && there < 1) rest(s, 1); g.globalAlpha = al * (rest ? there : 1); put(g, sh, MAP.ball, MAP.tip.rows * MAP.tip.side, [Q.k_ * Q.ax[0], Q.ax[1], Q.ax[2]], 0, 0, s * big); g.globalAlpha = al; };
  for (const t of l) { if (!ball && t.z > 0) body(); put(g, sh, MAP.tip, 0, t.d, t.x * U * big, -t.y * U * big, t.r * big); } if (!ball) body();
}
// Kettle wears them from now on: at rest his plain ball of always, and fingertips when there is something to do
function wear(style = 'tips4') {
  const H = HANDS, Pen = Trio.three.Pen, plain = H.plain, mul = Trio.tool.mul; H.wear(style); H.paint = () => {};
  Pen.prototype.hand = function (m, w, k) { if (!H.on || THREE_ATLAS.kettle !== this.A) return plain.call(this, m, w, k); this.at(m); draw(this.g, H.his[k > 0 ? 'R' : 'L'], false, 1, this.base[0], big => { plain.call(this, mul(m, [big, 0, 0, big, 0, 0]), { g: 0 }, k); this.at(m); }); return this; };
}
return { MAP, draw, sheet, wear };
})();
