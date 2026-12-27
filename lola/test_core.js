// node lola/test_core.js
const a = require('assert'), C = require('./core.js');
const L = (price, tax, qty = 1, mods = []) => ({ pid: 'p' + price, es: 'x', en: 'x', price, tax, qty, mods });
const O = (lines, x = {}) => ({ type: 'dine', lines, pays: [], status: 'open', ...x }), cfg = { feeTax: 7 };
let t = C.totals(O([L(650, 7, 2, [{ price: 100 }]), L(300, 10)]), cfg);
a.deepEqual([t.gross, t.tax, t.total], [1800, 105 + 30, 1935]);
// a discount is split between the rates without losing a cent
for (let g = 1; g < 400; g++) for (const pct of [3, 10, 33, 100]) {
  const o = O([L(g, 7), L(g * 2 + 1, 10), L(77, 0)], { disc: { pct } }); t = C.totals(o, cfg);
  a.equal(t.net, t.gross - t.discount); a(t.tax >= 0 && t.total >= 0); if (pct === 100) a.equal(t.total, 0);
}
// delivery fee only counts on a delivery
a.equal(C.totals(O([L(1000, 7)], { fee: 200 }), cfg).total, 1070);
a.equal(C.totals(O([L(1000, 7)], { fee: 200, type: 'delivery' }), cfg).total, 1284);
// split
a.deepEqual(C.parts(1000, 3), [334, 333, 333]);
for (let n = 1; n < 9; n++) a.equal(C.sum(C.parts(1937, n), (x) => x), 1937);
// kitchen: each item goes once, a cancelled one goes once more
const o = O([L(100, 7), L(200, 7)]); a.equal(C.markSent(o, 1).add.length, 2); a.equal(C.pending(o).add.length, 0);
o.lines.push(L(300, 7)); a.equal(C.pending(o).add.length, 1); o.lines[0].void = 'x';
a.equal(C.markSent(o, 2).cancel.length, 1); a.equal(C.pending(o).cancel.length, 0); a.equal(C.totals(o, cfg).gross, 500);
const never = O([{ ...L(100, 7), void: 'x' }]); a.equal(C.pending(never).cancel.length, 0);
// register
const pay = (method, amount, tip = 0, shift = 1) => ({ method, amount, tip, shift });
const s = { id: 1, open: 5000, moves: [{ amount: -700 }, { amount: 200 }] };
const sh = C.shiftSum(s, [O([], { status: 'paid', pays: [pay('cash', 1000, 100), pay('card', 500, 50)] }), O([], { status: 'void', pays: [pay('cash', 9999)] }), O([], { pays: [pay('cash', 300, 0, 2)] })]);
a.equal(sh.expected, 5600); a.equal(sh.taken, 1500);
const r = C.report([O([L(1000, 7)], { status: 'paid', paidAt: Date.now(), pays: [pay('cash', 1070)] }), O([L(5, 7)])], cfg);
a.deepEqual([r.n, r.total, r.avg, r.method.cash], [1, 1070, 1070, 1070]);
for (const [x, y] of [['6.5', 650], ['6,50', 650], ['$8.95', 895], ['0', 0], ['', null], ['-5', null], ['1.234', null], ['abc', null], ['19.99', 1999]]) a.equal(C.cents(x), y, x);
a.deepEqual(C.bills(1253), [1253, 1500, 2000, 5000]); a.deepEqual(C.bills(2000), [2000, 5000, 10000]);
const mn = [['p1', 'b'], ['p2', 'b'], ['p3', 's'], ['p4', 'd']].map(([id, cat]) => ({ id, cat, on: true })), sale = (...n) => O(n.map((k) => L(k, 7)), { status: 'paid' });
const past = [sale(1, 3), sale(1, 3, 4), sale(1, 2, 3), sale(1, 4), sale(2, 4), sale(1, 2)];
a.deepEqual(C.suggest(past, O([L(1, 7)]), mn).map((p) => p.id), ['p3', 'p4']); a.deepEqual(C.suggest(past, O([]), mn), []);
console.log('core: all passed');
