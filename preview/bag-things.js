/* What can be in his bag, and how each kind of thing looks: small sheets drawn with plain shapes, so the real app can paint the same ones.
   Also the poses he needs for the bag that he did not have yet. */
const BAG = (() => {
const { sin, floor, min, max } = Math, { ease, mix, RAD } = Trio, K = Trio.acts.kettle;
const COL = { doc: '#3a6fb5', pdf: '#cf4a38', sheet: '#3c8a57', slides: '#d9792b', csv: '#3c8a57', zip: '#8a7a55', code: '#6b5aa8', film: '#a34a78', sound: '#2f8a8a', other: '#5f6771' };
const WORD = { doc: 'DOC', pdf: 'PDF', sheet: 'XLS', slides: 'PPT', csv: 'CSV', zip: 'ZIP', code: 'SQL' };
const kindOf = name => { const e = (name.split('.').pop() || '').toLowerCase(); return { doc: 'doc', docx: 'doc', txt: 'doc', md: 'doc', pdf: 'pdf', xls: 'sheet', xlsx: 'sheet', ppt: 'slides', pptx: 'slides', csv: 'csv', zip: 'zip', rar: 'zip', '7z': 'zip', sql: 'code', py: 'code', js: 'code', png: 'img', jpg: 'img', jpeg: 'img', webp: 'img', gif: 'img' }[e] || 'doc'; };
// one sheet, 44 by 54
function paint(q, kind, word) {
  const r = (x, y, w, h, c, k = 1.5) => { q.fillStyle = c; q.beginPath(); q.roundRect(x, y, w, h, k); q.fill(); }, page = (fill = '#ffffff') => { q.beginPath(); q.moveTo(3, 1); q.lineTo(30, 1); q.lineTo(41, 12); q.lineTo(41, 53); q.lineTo(3, 53); q.closePath(); q.fillStyle = fill; q.fill(); q.lineWidth = 1; q.strokeStyle = '#a7a398'; q.stroke(); q.beginPath(); q.moveTo(30, 1); q.lineTo(30, 12); q.lineTo(41, 12); q.closePath(); q.fillStyle = '#dedad0'; q.fill(); q.stroke(); };
  if (kind === 'img') { r(1, 7, 42, 40, '#ffffff', 3); q.strokeStyle = '#a7a398'; q.lineWidth = 1; q.stroke(); r(4, 10, 36, 34, '#a9cbd6', 1); r(4, 30, 36, 14, '#7c9b6d', 1); q.fillStyle = '#3f7045'; for (const [x, y, s] of [[13, 25, 8], [30, 23, 9]]) { q.beginPath(); q.arc(x, y, s, 0, 7); q.fill(); } r(12, 31, 2, 7, '#5b4630'); r(29, 30, 2, 8, '#5b4630'); return; }
  if (kind === 'link') { r(1, 9, 42, 36, '#ffffff', 5); q.strokeStyle = '#a7a398'; q.lineWidth = 1; q.stroke(); q.strokeStyle = '#1f62a8'; q.lineWidth = 2.4; for (const x of [17, 27]) { q.beginPath(); q.ellipse(x, 27, 8, 5.500, 0, 0, 7); q.stroke(); } return; }
  if (kind === 'folder') { r(2, 9, 18, 10, '#c99a3a', 3); r(2, 13, 40, 32, '#c99a3a', 3); r(2, 18, 40, 27, '#e6b95a', 3); return; }
  if (kind === 'text') { page('#fbf0cf'); q.fillStyle = '#b98a38'; q.font = '700 26px Georgia, serif'; q.fillText('\u201C', 7, 29); [28, 24, 29, 17].forEach((w, i) => r(8, 26 + i * 6, w, 2.6, '#a99a6b')); return; }
  page(); const c = COL[kind] || COL.doc;
  if (kind === 'sheet' || kind === 'csv') { for (let j = 0; j < 4; j++) for (let i = 0; i < 3; i++) r(8 + i * 10, 16 + j * 5.500, 8.500, 4, j ? '#d9e6dc' : '#9cc4a9', .6); }
  else if (kind === 'slides') { r(8, 16, 28, 19, '#f6dcc6', 1); r(11, 19, 13, 3, c); r(11, 25, 20, 2, '#c9a68b'); r(11, 29, 16, 2, '#c9a68b'); }
  else if (kind === 'zip') { for (let i = 0; i < 6; i++) r(i % 2 ? 21 : 24, 4 + i * 5, 3.500, 3.500, '#8a7a55', .5); }
  else { r(8, 9, 16, 3.500, '#5b5e64'); [27, 24, 28, 20].forEach((w, i) => r(8, 17 + i * 5, w, 2.4, '#cbc8bf')); }
  r(3, 39, 27, 10, c, 1); q.fillStyle = '#fff'; q.font = '700 7.500px "Segoe UI", sans-serif'; q.fillText(word || WORD[kind] || 'DOC', 8, 47);
}
const kept = {}; function sheet(kind) { if (!kept[kind]) { const c = kept[kind] = document.createElement('canvas'); c.width = 176; c.height = 216; const q = c.getContext('2d'); q.scale(4, 4); paint(q, kind); } return kept[kind]; }
function sheetEl(kind) { const c = document.createElement('canvas'); c.width = 132; c.height = 162; const q = c.getContext('2d'); q.imageSmoothingQuality = 'high'; q.drawImage(sheet(kind), 0, 0, 132, 162); return c; }

const FILES = [['Report.docx', 'changed 12 minutes ago'], ['Slides.pptx', 'changed yesterday'], ['Results.csv', 'changed on Monday'], ['Database.sql', 'changed on Monday'], ['Brief.pdf', 'from 2 December'], ['Budget.xlsx', 'changed last week']];
const EXTRA = ['Lecture 01.pdf', 'Lecture 02.pdf', 'Lecture 03.pdf', 'Interview notes.docx', 'Survey answers.xlsx', 'Poster draft.png', 'Logo.png', 'Old version.zip', 'Reading list.docx', 'Timetable.pdf', 'Lab 4.docx', 'Lab 5.docx', 'Marks.xlsx', 'Diagram.png', 'Group plan.docx', 'References.docx', 'Test data.csv', 'Backup.zip', 'Feedback.pdf', 'Talk outline.pptx'];

/* ---------- poses ---------- */
const hand = (p, s, out, y, kind = 'fist', dir = 0) => { p[s + 'X'] = out; p[s + 'Y'] = y; p[s + 'A'] = dir * RAD; p.k[s] = kind; };
// the bag is open: his lid is held off to one side (a.side) while the rail stands in his pot, and he looks at his things
K.rack = (p, a, s) => { p.own = 1; const d = a.side || 1, S = d > 0 ? 'L' : 'R', O = d > 0 ? 'R' : 'L'; a.to.fast = 12; a.to.lidX = -d * 66; a.to.lidY = -2; a.to.spin = -d * .5; hand(p, S, 88, 92 + 1.500 * sin(s * 1.7)); hand(p, O, 84, 162); p.lx = a.gaze ? a.gaze[0] : d * .5; p.ly = a.gaze ? a.gaze[1] : -.8; p.ny = p.lx * .7; p.nx = p.ly * .3; p.breath = sin(s * 1.6); p.eo = 1.08; };
// something is coming: lid off, mouth of the pot open towards it
const gape = K.gape; K.gape = (p, a, s) => { gape(p, a, s); if (a.gaze) { p.lx = a.gaze[0]; p.ly = a.gaze[1]; p.ny = a.gaze[0] * .6; } };
return { FILES, EXTRA, kindOf, paint, sheet, sheetEl, WORD };
})();
