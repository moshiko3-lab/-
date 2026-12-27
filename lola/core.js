// Lola Burger: the rules of money, kitchen and register. No DOM here, so node can test it.
// Money is whole cents everywhere. Menu prices are before ITBMS.
(function (root) {
  const sum = (a, f) => a.reduce((n, x) => n + f(x), 0);
  const unit = (l) => l.price + sum(l.mods, (m) => m.price);
  const live = (o) => o.lines.filter((l) => !l.void);
  const lineTotal = (l) => unit(l) * l.qty;

  // ITBMS is worked out per rate on the whole order, so the lines never add up to a stray cent.
  function totals(o, cfg) {
    const gross = sum(live(o), lineTotal), pct = o.disc ? o.disc.pct : 0, by = {};
    for (const l of live(o)) by[l.tax] = (by[l.tax] || 0) + lineTotal(l);
    const discount = Math.round(gross * pct / 100);
    // the last rate takes what rounding left, so the parts always equal the discount shown
    const rates = Object.keys(by); let left = discount;
    rates.forEach((r, i) => {
      const d = i === rates.length - 1 ? left : Math.min(left, Math.round(by[r] * pct / 100));
      left -= d; by[r] -= d;
    });
    const fee = o.type === 'delivery' ? o.fee || 0 : 0;
    if (fee) by[cfg.feeTax] = (by[cfg.feeTax] || 0) + fee;
    const taxes = Object.entries(by).filter(([r, n]) => +r && n).map(([r, n]) => ({ rate: +r, tax: Math.round(n * r / 100) }));
    const net = gross - discount + fee, tax = sum(taxes, (t) => t.tax), total = net + tax;
    const paid = sum(o.pays, (p) => p.amount);
    return { gross, discount, fee, net, taxes, tax, total, paid, due: total - paid, tips: sum(o.pays, (p) => p.tip) };
  }

  // n equal parts that add up exactly; the first ones carry the odd cents
  const parts = (total, n) => Array.from({ length: n }, (_, i) => Math.floor(total / n) + (i < total % n ? 1 : 0));

  // What the kitchen has not seen yet: new items, and sent ones that were cancelled
  const pending = (o) => ({
    add: o.lines.filter((l) => !l.sent && !l.void),
    cancel: o.lines.filter((l) => l.sent && l.void && !l.voidSent),
  });
  function markSent(o, at) {
    const p = pending(o);
    p.add.forEach((l) => { l.sent = at; });
    p.cancel.forEach((l) => { l.voidSent = at; });
    return p;
  }

  // Cash that should be in the drawer. Tips paid in cash are in it until somebody takes them out as a cash move.
  function shiftSum(s, orders) {
    const list = orders.filter((o) => o.status !== 'void'), by = {}, tips = {};
    for (const o of list) for (const p of o.pays) if (p.shift === s.id) {
      by[p.method] = (by[p.method] || 0) + p.amount; tips[p.method] = (tips[p.method] || 0) + p.tip;
    }
    const moves = sum(s.moves, (m) => m.amount);
    return { by, tips, moves, expected: s.open + (by.cash || 0) + (tips.cash || 0) + moves, taken: sum(Object.values(by), (n) => n) };
  }

  function report(orders, cfg) {
    const r = { n: 0, gross: 0, discount: 0, net: 0, tax: 0, total: 0, tips: 0, type: {}, method: {}, item: {}, hour: {} };
    for (const o of orders) {
      if (o.status !== 'paid') continue;
      const t = totals(o, cfg);
      r.n++; r.gross += t.gross; r.discount += t.discount; r.net += t.net; r.tax += t.tax; r.total += t.total; r.tips += t.tips;
      r.type[o.type] = (r.type[o.type] || 0) + t.total;
      const h = new Date(o.paidAt).getHours(); r.hour[h] = (r.hour[h] || 0) + t.total;
      for (const p of o.pays) r.method[p.method] = (r.method[p.method] || 0) + p.amount;
      for (const l of live(o)) { const i = r.item[l.pid] || (r.item[l.pid] = { es: l.es, en: l.en, qty: 0, total: 0 }); i.qty += l.qty; i.total += lineTotal(l); }
    }
    r.avg = r.n ? Math.round(r.total / r.n) : 0;
    return r;
  }

  // What people usually order with this: read from the paid bills, never from a category already on the order.
  function suggest(orders, o, menu, n = 2) {
    const has = new Set(live(o).map((l) => l.pid)), cat = Object.fromEntries(menu.map((p) => [p.id, p.cat])), cats = new Set([...has].map((p) => cat[p])), hits = {};
    for (const x of orders) if (x.status === 'paid') {
      const ids = new Set(live(x).map((l) => l.pid));
      if ([...ids].some((p) => has.has(p))) for (const p of ids) if (!has.has(p) && !cats.has(cat[p])) hits[p] = (hits[p] || 0) + 1;
    }
    return menu.filter((p) => p.on && hits[p.id] > 1).sort((a, b) => hits[b.id] - hits[a.id]).slice(0, n);
  }
  // The notes a customer is likely to hand over: the exact sum, then the next round ones.
  const bills = (n) => [...new Set([n, ...[500, 1000, 2000, 5000, 10000].map((b) => Math.ceil(n / b) * b)])].sort((a, b) => a - b).slice(0, 4);

  // "6.5", "6,50" and "$6.50" are all 650. Anything else is null, never a guess.
  function cents(v) {
    const s = String(v).trim().replace(/^(\$|B\/\.)\s*/, '').replace(',', '.');
    return /^\d{1,6}(\.\d{1,2})?$/.test(s) ? Math.round(parseFloat(s) * 100) : null;
  }
  const money = (n) => (n < 0 ? '-' : '') + '$' + (Math.abs(n) / 100).toFixed(2);

  const api = { sum, unit, live, lineTotal, totals, parts, pending, markSent, shiftSum, report, suggest, bills, cents, money };
  if (typeof module === 'object' && module.exports) module.exports = api; else root.Core = api;
})(typeof self === 'undefined' ? this : self);
