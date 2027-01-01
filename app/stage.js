/* Lets the preview's own files run without a browser. Everything they would draw on a page is written down as numbers, and kettle.py paints it.
   So the preview and the desktop can never drift apart. */
var window = { devicePixelRatio: 1 }, location = { protocol: 'file:' }, setTimeout = () => {};
var OUT = new Float32Array(262144), used = 0, colours = [], pictures = [], colourAt = {};
var colour = c => { const m = /^rgba?\(([^)]+)\)$/.exec(c); if (!m) return c; const v = m[1].split(',').map(Number); return '#' + [Math.round((v[3] === undefined ? 1 : v[3]) * 255), v[0], v[1], v[2]].map(n => (n + 256).toString(16).slice(1)).join(''); }; // the way Qt writes it
var texts = [], textAt = {};
var asked = 0, tint = c => { let i = colourAt[c]; if (i !== undefined) return i; const q = colour(c); i = colourAt[q]; if (i === undefined) { i = colourAt[q] = colours.length; colours.push(q); } if (asked < 4000) { asked++; colourAt[c] = i; } return i; }; // light that fades asks for a new colour in every picture; as Qt writes it there are only 256 of each
var put = function () { for (let i = 0; i < arguments.length; i++) OUT[used++] = arguments[i]; };
class Path2D { constructor() { this.l = []; } moveTo(x, y) { this.l.push([11, x, y]); } ellipse(x, y, w, h, r, a, b) { this.l.push([14, x, y, w, h, r, a, b]); } }
class Shade { constructor(kind, a, b, c, d) { this.at = [kind, a, b, c, d]; this.stops = []; } addColorStop(at, c) { this.stops.push(at, tint(c)); } }
class Sheet { constructor() { this.canvas = { style: {} }; this.m = [1, 0, 0, 1, 0, 0]; this.kept = []; this.globalAlpha = 1; this.fillStyle = this.strokeStyle = '#000'; this.lineWidth = 1; this.lineCap = 'round'; this.mix_ = 'source-over'; }
  get globalCompositeOperation() { return this.mix_; } set globalCompositeOperation(v) { if (v !== this.mix_) { this.mix_ = v; put(18, v === 'screen' ? 1 : 0); } }
  transform(a, b, c, d, e, f) { const m = this.m; this.setTransform(m[0] * a + m[2] * b, m[1] * a + m[3] * b, m[0] * c + m[2] * d, m[1] * c + m[3] * d, m[0] * e + m[2] * f + m[4], m[1] * e + m[3] * f + m[5]); }
  setTransform(a, b, c, d, e, f) { this.m = [a, b, c, d, e, f]; put(1, a, b, c, d, e, f); }
  translate(x, y) { const m = this.m; this.setTransform(m[0], m[1], m[2], m[3], m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]); }
  scale(x, y) { const m = this.m; this.setTransform(m[0] * x, m[1] * x, m[2] * y, m[3] * y, m[4], m[5]); }
  rotate(r) { const m = this.m, c = Math.cos(r), s = Math.sin(r); this.setTransform(m[0] * c + m[2] * s, m[1] * c + m[3] * s, m[2] * c - m[0] * s, m[3] * c - m[1] * s, m[4], m[5]); }
  createLinearGradient(x0, y0, x1, y1) { return new Shade(0, x0, y0, x1, y1); } createRadialGradient(a, b, c, x, y, r) { return new Shade(1, x, y, r, 0); }
  drawImage(im, a, b, c, d, x, y, w, h) { if (this.globalAlpha > .004) put(2, this.globalAlpha, im.id, a, b, c, d, x, y, w, h); }
  beginPath() { put(10); } moveTo(x, y) { put(11, x, y); } lineTo(x, y) { put(12, x, y); } quadraticCurveTo(a, b, x, y) { put(13, a, b, x, y); } bezierCurveTo(a, b, c, d, x, y) { put(19, a, b, c, d, x, y); }
  ellipse(x, y, w, h, r, a, b) { put(14, x, y, w, h, r, a, b); } arc(x, y, r, a, b) { put(14, x, y, r, r, 0, a, b); } rect(x, y, w, h) { put(15, x, y, w, h); } roundRect(x, y, w, h, r) { put(17, x, y, w, h, r); } closePath() { put(16); }
  fill(p) { if (p) { put(10); for (const q of p.l) put.apply(null, q); } const s = this.fillStyle; if (s instanceof Shade) { put(8, this.globalAlpha); put.apply(null, s.at); put(s.stops.length); return put.apply(null, s.stops); } put(3, this.globalAlpha, tint(this.fillStyle)); } stroke() { put(4, this.globalAlpha, tint(this.strokeStyle), this.lineWidth, this.lineCap === 'butt' ? 1 : 0); } strokeRect(x, y, w, h) { put(10); put(15, x, y, w, h); this.stroke(); }
  fillRect(x, y, w, h) { put(10); put(15, x, y, w, h); this.fill(); } clip() { put(5); } clearRect() {}
  fillText(t, x, y) { if (!(t in textAt)) { textAt[t] = texts.length; texts.push(t); } put(9, this.globalAlpha, tint(this.fillStyle), parseFloat(this.font.slice(4)), this.font.includes('Georgia') ? 1 : 0, x, y, textAt[t]); }
  save() { this.kept.push([this.m, this.globalAlpha, this.fillStyle, this.strokeStyle, this.lineWidth, this.lineCap, this.mix_]); put(6); } restore() { const k = this.kept.pop(); [this.m, this.globalAlpha, this.fillStyle, this.strokeStyle, this.lineWidth, this.lineCap, this.mix_] = k; put(7); }
}
class Image { decode() { return { then: f => { const b = f(); return { then: g => g(b) }; } }; } } // his pictures are read by kettle.py the first time one is drawn
var createImageBitmap = (im, o) => { const p = { id: pictures.length, src: im.src, w: o.resizeWidth, h: o.resizeHeight }; pictures.push(p); return p; };
