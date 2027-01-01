/* Kettle's hands. At rest a hand is a plain ball, as it always was. When there is something to do, fingertips come out of the ball, only the ones the work needs, and go back into it.
   They float: no joints and nothing between. Behind them is one skeleton, so they move like real fingers: "curl" says how far a finger is bent (0 straight, 1 folded into the palm).
   He faces you. So you see his hands as you see those of someone across the table: the backs of his fingers, before what he holds, and his thumb behind it. When he types the palms look
   down and the fingertips come towards you, thumbs on the inside; with the palm up the thumb is on the outside.
   Painted live with the same steel, gold and light as his pot (art/parts.html). Units: 1 is 78 of his own. x points away from him, y up, z towards you. */
const HANDS = (() => {
const { sin, cos, abs, min, max, PI, exp, sqrt, hypot, ceil } = Math, clamp = (x, a, b) => min(b, max(a, x)), U = 78, D = PI / 180;
const norm = v => { const l = hypot(...v) || 1; return v.map(x => x / l); }, cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

/* ---------- the designs. The fingers go from the one next to the thumb to the little one; the thumb is on the -x side ---------- */
const STYLE = {
  five: { name: 'Five soft fingers', tell: 'His hand of today, only now every finger bends.', palm: [.148, .142, .112], base: [[-.088, .088], [-.030, .112], [.032, .104], [.088, .072]], fan: [-.30, -.08, .14, .40], len: [.235, .262, .240, .188], r: [.051, .053, .050, .045], tr: .055, tl: .25, k: .035, size: 1.12 },
  mitt: { name: 'Knight\'s mitten', tell: 'Like a real gauntlet: the fingers move together, only the first one can come out.', palm: [.158, .150, .120], base: [[-.080, .092], [-.026, .108], [.030, .104], [.082, .080]], fan: [-.05, -.02, .02, .06], len: [.225, .238, .232, .205], r: [.066, .070, .068, .062], tr: .070, tl: .24, k: .05, size: 1.12, together: 1 },
  four: { name: 'Three and a thumb', tell: 'Fewer and thicker, as short and round as he is.', palm: [.156, .146, .122], base: [[-.082, .090], [.004, .112], [.086, .084]], fan: [-.26, .02, .32], len: [.205, .222, .190], r: [.073, .076, .068], tr: .076, tl: .225, k: .045, size: 1.14 },
  tips: { name: 'Floating fingertips', tell: 'His hands float without arms, so his fingers float too. No joints at all.', palm: [.150, .146, .138], base: [[-.112, .100], [-.038, .130], [.042, .126], [.116, .090]], fan: [-.32, -.09, .15, .42], len: [.220, .245, .228, .188], r: [.050, .053, .050, .045], tr: .056, tl: .27, k: .01, size: 1.14, float: 1 },
  // fewer and rounder, with air between them. use: which of the four bends of a pose each finger takes; air: the least they spread
  tips4: { name: 'Four fingers', tell: 'Three and a thumb.', palm: [.150, .146, .138], base: [[-.120, .100], [.006, .130], [.132, .094]], fan: [-.36, .02, .42], len: [.224, .245, .205], r: [.057, .060, .054], tr: .060, tl: .27, k: .01, size: 1.14, float: 1, use: [0, 1, 3], air: .85 },
  tips3: { name: 'Three fingers', tell: 'Two and a thumb.', palm: [.150, .146, .138], base: [[-.082, .118], [.088, .114]], fan: [-.24, .28], len: [.236, .228], r: [.066, .064], tr: .067, tl: .27, k: .01, size: 1.14, float: 1, use: [0, 2], air: .85 },
};
/* ---------- the poses. c: the bend of the four fingers. th: what the thumb does. f: where the fingers point, n: where the palm looks (for the hand on your right) ---------- */
const POSE = {
  rest: { g: 0, c: [.3, .3, .3, .3], th: 'open', f: [0, -.99, .12], n: [-.8, 0, -.6], s: .6 },
  fist: { g: 0, c: [.8, .8, .8, .8], th: 'side', f: [0, -.99, .12], n: [-.8, 0, -.6], s: .5 },
  // working in the air: the backs of his hands
  guide: { c: [.10, .12, .13, .14], th: 'open', turn: [.20, -.52, -.83], s: 1.05 },
  open: { c: [.0, .0, .0, .04], th: 'open', turn: [0, .05, 1], s: 1.15 }, // surprise and greeting: here the palm does look at you
  lift: { c: [.20, .16, .18, .26], th: 'open', f: [.34, .62, .70], n: [-.30, .72, -.62], s: 1.15 },
  beckon: { c: [.50, .54, .54, .52], th: 'open', f: [.10, .42, .90], n: [-.10, .90, -.42], s: 1.2 },
  point: { g: [1, 1, 0, 0, 0], c: [.0, .8, .9, .9], th: 'tuck', turn: [.15, -.55, -.82], s: .4 },
  thumb: { c: [.56, .56, .56, .56], th: 'up', f: [-.42, .02, .90], n: [-.90, 0, -.42], s: 1.2 },
  // holding: fingers before it, thumb behind it
  reach: { c: [.05, .04, .06, .10], th: 'open', f: [-.10, .97, .22], n: [-.05, .20, -.98], s: .95 },
  pinch: { c: [.13, .10, .12, .18], th: 'behind', f: [-.06, .98, .18], n: [-.05, .16, -.98], s: .55 },
  edge: { c: [.13, .10, .12, .18], th: 'behind', f: [-.97, .10, .20], n: [-.18, .02, -.98], s: .55 },
  // palm down: over keys, round a dial
  type: { c: [.24, .20, .22, .28], th: 'in', f: [-.10, -.42, .90], n: [.0, -.90, -.42], s: 1.25, quick: 1 },
  hook: { c: [.40, .42, .42, .42], th: 'in', f: [-.05, .26, .96], n: [0, -.96, .26], s: .9 },
  cock: { c: [.62, .12, .08, .04], th: 'catch', f: [.86, .42, .28], n: [.34, -.72, -.60], s: 1.0 },
  snap: { c: [.02, .10, .07, .03], th: 'under', f: [.94, .24, .24], n: [.24, -.76, -.60], s: 1.1, fast: 1 },
  // palm up: carrying
  palm: { c: [.26, .22, .22, .26], th: 'open', f: [.12, -.06, .99], n: [-.10, .99, .06], s: 1.25 },
  cup: { c: [.30, .28, .28, .32], th: 'open', f: [-.42, .30, .86], n: [-.62, .56, -.50], s: 1.0 },
};
const BEND = 235 * D, PART = [.22, .60, 1], KF = [330, 270, 215, 175];
const toward = a => [sin(a * D), -cos(a * D), .22]; // 0 down, 90 away from him, 180 up

class Hand {
  constructor(k) { this.k = k; this.c = [.5, .6, .7, .7]; this.vc = [0, 0, 0, 0]; this.f = [0, -1, .3]; this.vf = [0, 0, 0]; this.n = [-.8, 0, .5]; this.vn = [0, 0, 0]; this.th = [-.2, .15, .1]; this.vt = [0, 0, 0]; this.s = .8; this.t = k > 0 ? 0 : 2; this.kind = 'rest'; this.dir = 120; this.style = 'five'; this.swing = 0; this.at = null; this.g = [0, 0, 0, 0, 0]; this.out = 0; this.ax = [0, -1, .1]; this.tap = [0, 0, 0, 0, 0]; }
  set(kind, dir) { this.kind = POSE[kind] ? kind : 'rest'; if (dir != null) this.dir = dir; return this; }
  hit(i, v) { this.tap.fill(0); if (i >= 0) this.tap[i] = v; } // over keys: finger i (0 the thumb) is up (below 0) or down on the key (1)
  // a finger as four points on a soft bow, from its root to its tip
  finger(i, S = STYLE[this.style]) { const c = this.c[i], a = S.fan[i] * this.s * (1 - .55 * clamp(c, 0, 1)), d = [sin(a), cos(a)], L = S.len[i] / 3, z0 = -.012, P = [[S.base[i][0], S.base[i][1], z0]]; let p = P[0]; for (const q of PART) { const w = c * BEND * q; p = [p[0] + d[0] * L * cos(w), p[1] + d[1] * L * cos(w), p[2] + L * sin(w)]; P.push(p); } return P; }
  thumbTo(S) { const T = POSE[this.shown || this.kind].th, wide = S.air && { open: [-.350, .085, .05], in: [-.350, .085, .085], behind: [-.240, .140, .10], under: [-.250, .120, .115] }[T]; if (wide) return wide; const a = this.finger(0, S)[3], b = this.finger(1, S)[3], r = S.tr + S.r[0]; if (T === 'touch') return [mix(a[0], b[0], .35) - .012, mix(a[1], b[1], .35) - .02, max(a[2], b[2]) + r * .92]; if (T === 'catch') return [a[0] + .005, a[1] + .015, a[2] + r * .72]; if (T === 'fold') return [.012, .098, .150 + S.tr * .7]; if (T === 'up') return [-.300, .055, .02]; if (T === 'side') return [-.235, .155, .10]; if (T === 'tuck') return [-.205, .035, .10]; if (T === 'behind') return [-.215, .245, .10]; if (T === 'in') return [-.255, .150, .085]; if (T === 'under') return [-.215, .175, .115]; return [-.275, .130, .05]; }
  step(dt, v = [0, 0]) {
    this.t += dt; const hidden = this.out < .04, G = POSE[this.kind].g ?? 1; if (G !== 0 || hidden) { this.shown = this.kind; this.way = this.dir; } const P = POSE[this.shown]; /* going back into the ball, the fingers stay as they were */ for (let i = 0; i < 5; i++) { const to = G[i] ?? G, late = to && this.kind !== 'type' ? this.g[max(0, i - 1)] > .12 || i < 2 ? 1 : 0 : 1; this.g[i] = to > this.g[i] ? min(to, this.g[i] + dt / .18 * late) : max(to, this.g[i] - dt / .16); } this.out = max(...this.g); const S = STYLE[this.style], m = max(1, ceil(dt / .006)), h = dt / m; let f = P.f, n = P.n; if (P.turn) { f = toward(this.way); n = P.turn; } f = norm(f); if (hidden) { this.f = [...f]; this.n = [...n]; this.vf.fill(0); this.vn.fill(0); this.c = [...P.c]; this.vc.fill(0); this.th = this.thumbTo(S); this.vt.fill(0); } /* nothing to see yet: the fingers come out where they are wanted */ const e = 1 - exp(-dt * 12), up = this.out; this.ax = norm(this.ax.map((v, i) => v + (mix([0, -1, .1][i], f[1] > .2 ? -f[i] : f[i], up * .55) - v) * e)); this.swing += (clamp((v[0] * this.k * n[0] + v[1] * n[1]) * .0010, -.16, .16) - this.swing) * (1 - exp(-dt * 14));
    for (let j = 0; j < m; j++) { const s = P.fast ? 5 : P.quick ? 3 : 1; for (let i = 0; i < 4; i++) { let to = P.c[S.together && !(i === 0 && ['point', 'cock', 'snap'].includes(this.shown)) ? 1 : S.use?.[i] ?? i]; to += this.tap[i + 1] * .13; to += (P.fast || P.quick ? 0 : .022 * sin(this.t * 1.5 - i * .75)) - this.swing * (.7 + .2 * i); const k = (S.together && i ? 260 : KF[i]) * (i === 0 ? s : 1); this.vc[i] += ((to - this.c[i]) * k - this.vc[i] * 2 * .74 * sqrt(k)) * h; this.c[i] += this.vc[i] * h; }
      const T = this.thumbTo(S), kt = P.fast ? 700 : 300; for (let i = 0; i < 3; i++) { this.vt[i] += ((T[i] - this.th[i]) * kt - this.vt[i] * 2 * .82 * sqrt(kt)) * h; this.th[i] += this.vt[i] * h; for (const [a, va, to] of [[this.f, this.vf, f], [this.n, this.vn, n]]) { va[i] += ((to[i] - a[i]) * 190 - va[i] * 2 * .84 * sqrt(190)) * h; a[i] += va[i] * h; } } }
    this.s += (max(S.air || 0, P.s ?? .8) - this.s) * (1 - exp(-dt * 11)); }
  // everything the painter needs, seen from the front
  solve() {
    const S = STYLE[this.style], f = norm(this.f), n = norm(this.n.map((x, i) => x - f[i] * dot(this.n, f))), x = cross(f, n), k = this.k, z = S.size, see = p => [k * z * (x[0] * p[0] + f[0] * p[1] + n[0] * p[2]), z * (x[1] * p[0] + f[1] * p[1] + n[1] * p[2]), z * (x[2] * p[0] + f[2] * p[1] + n[2] * p[2])], out = new Float32Array(80); let o = 0; let grow = 1; const put = (p, r) => { const q = see(p.map(v => v * grow)); out[o++] = q[0]; out[o++] = q[1] + dip; out[o++] = q[2]; out[o++] = max(.004, r * z * min(1, .3 + grow * .7)); }; let dip = 0; const E = i => { const q = this.g[i] - 1; grow = max(.02, 1 + 2.2 * q * q * q + 1.2 * q * q); if (this.g[i] < .02) grow = .02; dip = -.055 * this.tap[i]; };
    const b = [-.098, -.028, .035], T = this.th, d = hypot(T[0] - b[0], T[1] - b[1], T[2] - b[2]), q = min(1, S.tl * 1.32 / d), e = T.map((v, i) => b[i] + (v - b[i]) * q), c = [mix(b[0], e[0], .5) - .055, mix(b[1], e[1], .5) + .0, mix(b[2], e[2], .5) + .022]; E(0); for (const u of [0, .36, .70, 1]) put(b.map((v, i) => (1 - u) ** 2 * v + 2 * u * (1 - u) * c[i] + u * u * e[i]), S.tr); // the thumb, a bow of its own
    const F = S.base.map((_, i) => this.finger(i, S)); F.forEach((P, i) => { E(i + 1); P.forEach(p => put(p, S.r[i])); }); const tip = see(F[0][3]), t2 = see(F[1][3]), th = see(e), all = F.map(P => see(P[3])); this.tips = [th, ...all].map(p => [p[0] * U, p[1] * U, p[2] * U]); this.tip = [tip[0] * U, tip[1] * U]; this.grip = [all.reduce((a, p) => a + p[0], 0) / all.length * U, all.reduce((a, p) => a + p[1], 0) / all.length * U]; // the middle of his fingertips, without the thumb
    return { P: out, n: F.length + 1, R: [k * x[0], x[1], x[2], k * f[0], f[1], f[2], k * n[0], n[1], n[2]], palm: S.palm.map(r => r * z * (S.float ? 1 - .10 * this.out : 1)), k: S.k, ax: this.ax, off: .085 * this.out, float: S.float || 0, r: S.r, k_: this.k }; }
}
const mix = (a, b, t) => a + (b - a) * t;

/* ---------- the painter: all hands of one picture on one sheet ---------- */
const FRAG = `#version 300 es
precision highp float; uniform vec4 uP[20]; uniform int uN; uniform mat3 uR; uniform vec3 uPalm; uniform float uK,uFloat,uOnly,uPx; uniform vec2 uMid; uniform vec4 uAx; out vec4 frag;
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
float cap(vec3 p,vec3 a,vec3 b,float r){vec3 q=p-a,d=b-a;return length(q-d*clamp(dot(q,d)/dot(d,d),0.,1.))-r;}
float ell(vec3 p,vec3 r){float k=length(p/r);return k*(k-1.)/length(p/(r*r));}
float bow(vec3 p,int i){vec4 a=uP[i*4],b=uP[i*4+1],c=uP[i*4+2],d=uP[i*4+3];if(uFloat>.5)return cap(p,mix(c.xyz,d.xyz,.35),d.xyz,d.w);float r=d.w;return smin(smin(cap(p,a.xyz,b.xyz,r*1.02),cap(p,b.xyz,c.xyz,r*1.01),.02),cap(p,c.xyz,d.xyz,r*1.05),.02);}
float map(vec3 p){float d=9.;if(uOnly<.5){vec3 q=p*uR;d=smin(ell(q,uPalm),ell(q+vec3(0,.035,0),uPalm*vec3(.93,.80,.97)),.05);}for(int i=1;i<uN;i++)d=smin(d,bow(p,i),uK);return uOnly>.5?d:smin(d,bow(p,0),uK);}
vec3 nor(vec3 p){vec2 e=vec2(.0016,0);return normalize(vec3(map(p+e.xyy)-map(p-e.xyy),map(p+e.yxy)-map(p-e.yxy),map(p+e.yyx)-map(p-e.yyx)));}
float shadow(vec3 o,vec3 d){float t=.03,s=1.;for(int i=0;i<16;i++){float h=map(o+d*t);s=min(s,8.*h/t+.5);t+=clamp(h,.025,.14);if(s<.02||t>.9)break;}s=clamp(s,0.,1.);return s*s*(3.-2.*s);}
float occ(vec3 p,vec3 n){float o=0.,w=1.;for(int i=1;i<5;i++){float h=.035*float(i);o+=(h-map(p+n*h))*w;w*=.78;}return clamp(1.-2.3*o,0.,1.);}
vec3 room(vec3 d,float r){float w=smoothstep(.62-r,.8+r*.4,dot(d,normalize(vec3(-.6,.72,.55)))),s=smoothstep(.12+r,.0,abs(d.x-.82))*smoothstep(-.5,.2,d.y)*step(-.3,d.z);return mix(vec3(.16,.17,.19),vec3(.62,.66,.7),smoothstep(-.5,.9,d.y))+w*vec3(2.5,2.4,2.2)*(1.-r*.5)+s*vec3(.9,.95,1.)-smoothstep(-.05,-.35,d.y)*.12;}
void main(){vec2 uv=(gl_FragCoord.xy-uMid)*uPx;if(dot(uv,uv)>.36){frag=vec4(0);return;}vec3 o=vec3(uv,.62),d=vec3(0,0,-1);float t=0.,near=9.;bool hit=false;for(int i=0;i<64;i++){float h=map(o+d*t);near=min(near,h);if(h<.0012){hit=true;break;}t+=h*.9;if(t>1.3)break;}
 float al=hit?1.:clamp(1.-near/uPx,0.,1.);if(al<.02){frag=vec4(0);return;}if(!hit){t=0.;float best=9.,bt=0.;for(int i=0;i<40;i++){float h=map(o+d*t);if(h<best){best=h;bt=t;}t+=max(h*.8,.01);if(t>1.3)break;}t=bt;}
 vec3 p=o+d*t,n=nor(p),v=-d,key=normalize(vec3(-.55,.78,.62));bool gold=false;for(int i=0;i<uN;i++){vec4 e=uP[i*4+3];vec3 a=normalize(e.xyz-uP[i*4+2].xyz);if(length(p-e.xyz)<e.w*1.5&&dot(p-e.xyz,a)>-e.w*.30&&bow(p,i)<.010)gold=true;}if(uOnly<.5&&abs(dot(p,uAx.xyz)-uAx.w)<.026&&length(p)<uPalm.x*1.03)gold=true; // golden tips, and the ring round his ball
 float sh=shadow(p+n*.012,key),ao=occ(p,n);vec3 r=reflect(-v,n);float sp=max(dot(n,normalize(key+v)),0.);vec3 base=gold?vec3(1.42,.80,.22):vec3(.74,.78,.82),e=max(room(r,.13),gold?vec3(.42):vec3(.2)),c=base*e*mix(.35,1.,ao)*mix(.62,1.,sh)*.86+base*vec3(2.35,2.25,2.05)*pow(sp,34.)*.35*sh;c=c*(1.+c*.12)/(1.+c*.42);frag=vec4(pow(clamp(c,0.,1.),vec3(1./2.2))*al,al);}`;
const VIEW = 1.16; // the side of one picture
let gl = null, cv = null, pr = null, loc = {}; const tiles = [];
function start() { cv = document.createElement('canvas'); gl = cv.getContext('webgl2', { premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: false }); if (!gl) return false; const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o; }; pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, '#version 300 es\nvoid main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0,1);}')); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FRAG)); gl.linkProgram(pr); if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(pr)); for (const n of ['uP', 'uN', 'uR', 'uPalm', 'uK', 'uFloat', 'uOnly', 'uPx', 'uMid', 'uAx']) loc[n] = gl.getUniformLocation(pr, n); return true; }
// list: [hand, size in dots]. Each gets its picture and one of its four fingers alone, which go before what it holds
function paint(list) {
  if (!gl && !start()) return; const size = ceil(max(24, ...list.map(l => l[1]))), W = size * 2, H = size * list.length; if (cv.width < W || cv.height < H) { cv.width = max(cv.width, W); cv.height = max(cv.height, H); } gl.useProgram(pr); gl.enable(gl.SCISSOR_TEST);
  list.forEach(([h, s], i) => { const bare = !['pinch', 'edge'].includes(h.kind), Q = h.solve(); s = min(size, ceil(s)); gl.uniform4fv(loc.uP, Q.P); gl.uniform1i(loc.uN, Q.n); gl.uniformMatrix3fv(loc.uR, false, Q.R); gl.uniform3fv(loc.uPalm, Q.palm); gl.uniform1f(loc.uK, Q.k); gl.uniform4f(loc.uAx, ...Q.ax, -Q.off); gl.uniform1f(loc.uFloat, Q.float); gl.uniform1f(loc.uPx, VIEW / s); for (const only of bare ? [0] : [0, 1]) { const x = only * size, y = i * size; gl.viewport(x, y, s, s); gl.scissor(x, y, s, s); gl.uniform1f(loc.uOnly, only); gl.uniform2f(loc.uMid, x + s / 2, y + s / 2); gl.drawArrays(gl.TRIANGLES, 0, 3); } h.tile = { y: cv.height - i * size - s, s, step: size, bare }; }); }
// g already stands at the middle of the hand, one unit is one of his
function draw(g, h, fingers = false, big = 1) { const t = h.tile; if (!t || fingers && t.bare) return; const w = VIEW * U * big; g.drawImage(cv, fingers ? t.step : 0, t.y, t.s, t.s, -w / 2, -w / 2, w, w); }

/* ---------- on Kettle himself ---------- */
const his = { R: new Hand(1), L: new Hand(-1) }; let style = null;
const wear = s => { style = STYLE[s] ? s : null; for (const S of ['R', 'L']) if (style) his[S].style = style; };
// after his own step. kind: what the scene asks of a hand; in his other acts today's names are used
function follow(a, dt, dots) { if (!style || !(dt > 0)) return; for (const S of ['R', 'L']) { const h = his[S], m = a.o['hand' + S], q = a.mood === 'light' && a.pose?.[S]; let kind = q ? q[2] || 'rest' : a.mood === 'desk' && a.desk ? a.desk[S]?.[2] || 'rest' : { open: 'open', point: 'point', thumb: 'thumb' }[a.hand?.[S]] || 'rest', dir = q ? q[3] : null; if (dir == null) dir = a.v[S + 'A'] / D || 0; if (a.held[S] && a.v[S + 'I'] > .3) kind = 'fist'; h.set(kind, dir); const v = h.at ? [(m[4] - h.at[0]) / dt, (h.at[1] - m[5]) / dt] : [0, 0]; h.at = [m[4], m[5]]; h.step(dt, v.map(x => clamp(x, -500, 500))); } HANDS.paint([[his.R, dots], [his.L, dots]]); }
const Pen = Trio.three.Pen, before = Pen.prototype.hand; Pen.prototype.hand = function (m, w, k) { if (!style || THREE_ATLAS.kettle !== this.A) return before.call(this, m, w, k); this.at(m); HANDS.draw(this.g, his[k > 0 ? 'R' : 'L']); return this; };
// where a hand of this design holds something, once it is still
const still = {}, settled = (s, kind, k = 1) => still[s + kind + k] || (still[s + kind + k] = (() => { const h = new Hand(k); h.style = s; h.set(kind, 120); for (let i = 0; i < 150; i++) h.step(1 / 60); h.solve(); return { grip: h.grip, tip: h.tip, tips: h.tips }; })());
return { FRAG, plain: before, STYLE, POSE, settled, Hand, his, wear, follow, paint, draw, U, VIEW, get on() { return !!style; }, get style() { return style; }, side: s => STYLE[s || style]?.air ? -3 : 7, // how far the middle of a held card is from his fingertips, away from the thumb: with air between the fingers it lies nearer the thumb, which has to be behind it
  grip: S => { const h = his[S]; return style && h.grip ? h.grip : [0, 14]; }, tip: S => style && his[S].tip || [0, 20] };
})();
