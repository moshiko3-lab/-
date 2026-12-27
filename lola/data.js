// Sample menu and a sample evening. Everything here is made up for the demo.
{
const P = (id, cat, es, en, price, tax, stack, des, den) => ({ id, cat, es, en, price, tax, stack, des, den, on: true });
self.Demo = {
  cats: [['burger', 'Burgers', 'Burgers'], ['side', 'Acompañantes', 'Sides'], ['drink', 'Bebidas', 'Drinks'], ['beer', 'Cervezas', 'Beer'], ['sweet', 'Postres', 'Desserts']],
  menu: () => [
    // Smash and Francesa are the real names. The other three, and every recipe and price, are placeholders.
    P('smash', 'burger', 'Smash Burger', 'Smash Burger', 850, 7, ['pickle', 'onion', 'cheese', 'patty', 'cheese', 'patty'], 'Doble carne smash, queso, cebolla, pepinillos', 'Two smashed patties, cheese, onion, pickles'),
    P('francesa', 'burger', 'Francesa', 'French burger', 1150, 7, ['lettuce', 'onion', 'cheese', 'patty', 'sauce'], 'Carne, queso brie, cebolla, lechuga, salsa', 'Beef, brie, onion, lettuce, sauce'),
    P('bacon', 'burger', 'BBQ bacon', 'BBQ bacon', 1125, 7, ['onion', 'bacon', 'cheese', 'patty', 'sauce'], 'Carne, tocino, queso, cebolla, BBQ', 'Beef, bacon, cheese, onion, BBQ'),
    P('pollo', 'burger', 'Pollo crispy', 'Crispy chicken', 950, 7, ['lettuce', 'pickle', 'sauce', 'chicken'], 'Pollo frito, lechuga, pepinillos, mayo', 'Fried chicken, lettuce, pickles, mayo'),
    P('veggie', 'burger', 'Veggie', 'Veggie', 925, 7, ['lettuce', 'tomato', 'onion', 'veggie'], 'Torta de frijoles, lechuga, tomate, cebolla', 'Bean patty, lettuce, tomato, onion'),
    P('papas', 'side', 'Papas fritas', 'Fries', 350, 7), P('papasq', 'side', 'Papas con queso', 'Cheese fries', 525, 7),
    P('aros', 'side', 'Aros de cebolla', 'Onion rings', 450, 7), P('nuggets', 'side', 'Nuggets (8)', 'Nuggets (8)', 575, 7),
    P('soda', 'drink', 'Soda', 'Soda', 200, 7), P('limonada', 'drink', 'Limonada', 'Lemonade', 325, 7), P('agua', 'drink', 'Agua', 'Water', 150, 7), P('batido', 'drink', 'Batido', 'Milkshake', 550, 7),
    P('cerveza', 'beer', 'Cerveza nacional', 'Local beer', 300, 10), P('artesanal', 'beer', 'Cerveza artesanal', 'Craft beer', 600, 10),
    P('brownie', 'sweet', 'Brownie con helado', 'Brownie and ice cream', 600, 7), P('helado', 'sweet', 'Helado', 'Ice cream', 300, 7),
  ],
  extras: () => [['patty', 'Carne extra', 'Extra patty', 300], ['cheese', 'Queso extra', 'Extra cheese', 100], ['bacon', 'Tocino', 'Bacon', 175], ['egg', 'Huevo', 'Egg', 125], ['pickle', 'Pepinillos', 'Pickles', 50]]
    .map(([id, es, en, price]) => ({ id, es, en, price })),
  parts: { lettuce: ['lechuga', 'lettuce'], tomato: ['tomate', 'tomato'], onion: ['cebolla', 'onion'], cheese: ['queso', 'cheese'], pickle: ['pepinillos', 'pickles'], bacon: ['tocino', 'bacon'], sauce: ['salsa', 'sauce'], egg: ['huevo', 'egg'] },
  fresh() {
    return { v: 1, lang: 'es', no: 1, id: 1, cur: null, menu: this.menu(), extras: this.extras(), orders: [], shift: null, shifts: [], logo: '',
      cfg: { name: 'Lola Burgers', tables: 12, feeTax: 7, fee: 250, tip: 10, kitchen: 'es' } };
  },
  seed(now) {
    const s = this.fresh(), M = 60000, by = Object.fromEntries(s.menu.map((p) => [p.id, p])), ex = Object.fromEntries(s.extras.map((e) => [e.id, e]));
    const line = (at, pid, qty = 1, add = [], out = [], note = '') => { const p = by[pid];
      return { id: s.id++, pid, es: p.es, en: p.en, price: p.price, tax: p.tax, qty, note, sent: at,
        mods: [...out.map((k) => ({ out: 1, k, es: this.parts[k][0], en: this.parts[k][1], price: 0 })), ...add.map((k) => ({ ...ex[k] }))] }; };
    const order = (ago, type, x, lines) => { const at = now - ago * M;
      const o = { id: s.id++, no: s.no++, type, table: null, name: '', phone: '', addr: '', driver: '', fee: type === 'delivery' ? 250 : 0, disc: null, pays: [], status: 'open', stage: 'kitchen', at, ...x, lines: lines.map((l) => line(at + M, ...l)) };
      s.orders.push(o); return o; };
    s.shift = { id: s.id++, at: now - 315 * M, open: 10000, moves: [{ at: now - 150 * M, amount: -1850, why: 'Hielo' }] };
    const sets = [[['smash'], ['papas'], ['soda']], [['francesa', 2], ['papasq'], ['cerveza', 2]], [['bacon', 1, ['egg']], ['aros'], ['limonada']], [['pollo', 2], ['papas', 2], ['soda', 2]],
      [['smash', 2], ['nuggets'], ['papas', 2], ['batido']], [['veggie'], ['limonada']], [['francesa'], ['artesanal']]];
    const how = ['card', 'cash', 'yappy', 'card', 'cash', 'card', 'yappy'], who = ['dine', 'take', 'dine', 'delivery', 'dine', 'take'];
    for (let i = 0; i < 26; i++) {
      const o = order(300 - i * 9.5, who[i % 6], { table: who[i % 6] === 'dine' ? i % 12 + 1 : null, name: who[i % 6] === 'dine' ? '' : ['Ana', 'Luis', 'Carla', 'Diego'][i % 4], stage: 'done', status: 'paid' }, sets[(i * 3 + (i >> 2)) % 7]);
      const amount = Core.totals(o, s.cfg).total; o.paidAt = o.at + 25 * M;
      o.pays.push({ method: how[i % 7], amount, tip: i % 3 ? 0 : Math.round(amount * .1), at: o.paidAt, shift: s.shift.id });
    }
    order(38, 'dine', { table: 2 }, [['smash', 1, [], ['onion']], ['francesa', 1, ['bacon']], ['papas', 2], ['cerveza', 2]]);
    order(21, 'dine', { table: 5 }, [['nuggets', 2], ['bacon'], ['pollo'], ['limonada', 4]]);
    order(9, 'dine', { table: 9 }, [['artesanal', 3], ['aros']]);
    order(17, 'take', { name: 'Marcos', stage: 'ready' }, [['francesa', 2], ['papasq']]);
    order(6, 'take', { name: 'Sofía' }, [['veggie'], ['agua']]);
    order(33, 'delivery', { name: 'Valeria', phone: '555-0142', addr: 'Casa azul, frente a la cancha', driver: 'Beto', stage: 'route' }, [['smash', 3], ['papas', 2]]);
    order(12, 'delivery', { name: 'Tomás', phone: '555-0177', addr: 'Hostal, cabaña 4' }, [['bacon', 1, ['cheese']], ['soda']]);
    const cur = order(2, 'dine', { table: 7 }, [['smash', 1, ['egg'], ['onion']], ['papas'], ['cerveza', 2]]);
    cur.lines.forEach((l) => { l.sent = 0; }); s.cur = cur.id;
    return s;
  },
};
}
