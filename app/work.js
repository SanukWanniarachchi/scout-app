/* What he does while he is busy for you, in the app: his light (light-cards.js, light-scenes.js), the ring of screens (moves-holo.js) and more than one way to be glad, sorry or polite (moves-acts.js).
   work.py says when. An answer never waits for him, and his light is gone while its card still grows. */
const FOLD = .24; // seconds his light takes to go
class WORK {
  constructor(a) {
    this.a = a; this.L = new LIGHT.Light(a); this.holo = new HOLO.Holo(a); this.holo.far = 0; this.names = []; this.page = null; this.bags = {}; this.last = {}; this.as = null; this.late = null; this.way = 1; this.gone = -1; this.hush = this.slow = this.kept = this.turn = 0; const me = this, L = this.L;
    this.E = { early: false, CARD: {}, holo: this.holo, mark() {}, rows: () => me.page, local: () => ({ x: me.way * 92, y: 70, z: 60 }), next: usual => me.names.length ? me.names.shift() : usual || ['text', 'pic', 'table', 'text', 'mail', 'pic'][Math.floor(Math.random() * 6)],
      card(_, c) { L.throw(c, me.way * 330, 190, 0); c.life = .3; } }; // it flies over to his message
  }
  get any() { return !!(this.gone >= 0 || this.L.any || this.holo.any); }
  // on: 'search', 'read' or 'idle', one of the scenes; 'ring' for a long job, 'screens' for something of his own
  begin(what) { if (this.gone >= 0) { this.wipe(); this.gone = -1; } const E = this.E; E.early = false; this.late = null; if (what === 'ring' || what === 'screens') { this.L.clear(); this.L.play = null; this.holo.far = 0; this.holo.open(what === 'ring'); } else { if (this.holo.on) this.holo.close(); this.L.clear(); this.L.play = SCENES[what](this.L, E); } }
  sees(name) { this.names.push(name); if (this.names.length > 9) this.names.shift(); }
  far(q) { this.holo.far = Math.max(this.holo.far, q); }
  reads(rows) { this.page = rows.split(',').map(Number); }
  // the answer is there, or something else comes up: all of it folds back into his pot in a quarter of a second, and he is free at once.
  // It is one ready picture that shrinks, for just then the card with the answer grows and needs the time
  fold() { this.names = []; this.page = null; this.L.play = null; if (this.any) { if (this.gone < 0) { this.gone = 0; this.unseen = 0; } } else this.wipe(); if (['light', 'summon', 'desk', 'dismiss'].includes(this.a.mood)) this.a.feel('idle'); }
  wipe() { this.kept = 0; const L = this.L, H = this.holo; L.cards = []; L.bits = []; L.rings = []; L.links = []; L.dial = L.dialTo = 0; L.castle = null; H.on = false; H.t = H.ring = H.flash = 0; H.swipe = null; for (const s of H.s) s.p = s.v = 0; }
  // the same feeling, never twice in a row in the same way. Outside he is said to be in the mood that was asked for
  feel(mood, seconds, then) {
    this.as = null; const all = seconds > 0 && Trio.WAYS[mood]; if (!all) return this.a.feel(mood, seconds, then); let b = this.bags[mood];
    if (!b || !b.length) { b = all.map((_, i) => i).sort(() => Math.random() - .5); if (b[0] === this.last[mood]) b.push(b.shift()); } if (mood === 'done' && seconds <= 1) { this.as = ['nod', mood]; return this.a.feel('nod', 1, then); } /* something small: a nod is enough */ const i = b.shift(); this.bags[mood] = b; this.last[mood] = i; this.as = [all[i][0], mood]; this.a.feel(all[i][0], i ? all[i][1] : seconds, then);
  }
  mood() { return this.as && this.as[0] === this.a.mood ? this.as[1] : this.a.mood; }
  ease(slow) { this.slow = slow; }
  busy() { return this.L.play || this.holo.on || this.a.mood === 'dismiss' ? 1 : 0; }
  step(dt) { if (this.gone === 0 && (this.unseen += dt) > .1) { this.wipe(); this.gone = -1; } /* nobody draws him now */ if (this.gone > 0 && (this.gone += dt) > FOLD) { this.gone = -1; this.kept = 0; } this.L.step(dt); this.holo.step(dt); }
  along() { this.L.along(); }
  draw(g, tall, him) {
    if (!this.any) { this.a.under = null; return him(); } const u = tall / 220, side = tall * 1.5, at = () => { g.setTransform(u, 0, 0, u, side / 2, side * .87); g.globalAlpha = 1; g.lineCap = 'round'; }, L = this.L, H = this.holo; H.fine = Math.min(1, .3 + u * .5);
    if (this.gone > 0) { const q = this.gone / FOLD, lay = n => put(23, n, 1 - q * q, 1 - .8 * q * q, side / 2, side * .87 - 120 * u); this.a.under = null; at(); lay(0); him(); at(); lay(1); if (this.kept & 4) lay(2); g.lineCap = 'round'; return; }
    // his light takes turns: in one picture the screens beside him are painted anew, in the next all the others, and what isn't is as it was in the picture before. So every
    // picture costs the same, and none comes late. Only his cards, when nothing else moves, are light enough to be painted whole in each. slow: the PC is busy, so more seldom
    const last = this.gone === 0, turns = last || H.any || this.hush || this.slow, every = this.slow ? 4 : 2; this.turn++; if (!turns) this.kept = 0; else if (!H.any) this.kept &= 3;
    const layer = (n, paint) => { at(); if (!turns) return paint(); const due = this.turn % every === (this.slow ? n : n % 2); if ((last || !due) && this.kept & 1 << n) return put(20, n); this.kept |= 1 << n; put(21, n); at(); paint(); put(22, n); };
    layer(0, () => { if (H.any) H.back(g); at(); L.back(g); }); this.a.under = () => { at(); if (H.any) H.under(g); L.under(g); }; g.lineCap = 'round'; him(); layer(1, () => { L.front(g); at(); if (H.any) H.front(g, 1); }); if (H.any) layer(2, () => H.front(g, 2)); g.lineCap = 'round';
    if (last) { const kept = this.kept; this.wipe(); this.kept = kept; this.gone = 1e-6; } // from here on only the sheets are needed
  }
}
