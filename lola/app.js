{
const { totals, live, lineTotal, pending, markSent, shiftSum, report, suggest, bills, cents, money, parts, sum } = Core;
const KEY = ('photos' in document.documentElement.dataset ? 'lola-fotos-1' : 'lola-demo-4'), $ = (q, r = document) => r.querySelector(q), dlg = $('#dlg');
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const load = () => { try { const s = JSON.parse(localStorage.getItem(KEY)); if (s?.v === 1) return s; } catch { /* no storage here: the demo still runs */ } return Demo.seed(Date.now()); };
let S = load(), show = false, cat = '', q = '', range = 'shift', find = '', timer;
const VIEWS = ['sell', 'tables', 'orders', 'reports', 'more', 'register', 'menu', 'setup'], HASH = { sell: 'vender', tables: 'mesas', orders: 'pedidos', register: 'caja', reports: 'reportes', more: 'mas', menu: 'carta', setup: 'ajustes' };
const viewNow = () => VIEWS.find((v) => '#' + HASH[v] === location.hash) || 'sell';
let view = viewNow();
const li = () => (S.lang === 'es' ? 0 : 1), t = (k) => (T[k] ? T[k][li()] : k), nm = (x) => esc(x[S.lang] || x.es);
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch { /* storage full or off */ } };
const clock = (at) => new Date(at).toLocaleTimeString(S.lang === 'es' ? 'es-PA' : 'en-US', { hour: 'numeric', minute: '2-digit' });
const day = (at) => new Date(at).toLocaleDateString(S.lang === 'es' ? 'es-PA' : 'en-US', { day: 'numeric', month: 'short' });
const mins = (at) => Math.max(0, Math.round((Date.now() - at) / 60000));
const by = (id) => S.orders.find((o) => o.id === +id), cur = () => S.orders.find((o) => o.id === S.cur && o.status === 'open');
const at = (n) => S.orders.find((o) => o.status === 'open' && o.type === 'dine' && o.table === n && o.lines.length), sumOf = (o) => totals(o, S.cfg);
const where = (o) => (o.type === 'dine' ? (o.table ? `${t('dine')} ${o.table}` : t('dine')) : `${t(o.type)}${o.name ? ' · ' + esc(o.name) : ''}`);
const btn = (act, label, c = '', x = '') => `<button type="button" class="btn ${c}" data-a="${act}" ${x}>${label}</button>`;
const make = (type, table = null) => { const o = { id: S.id++, no: S.no++, type, table, name: '', phone: '', addr: '', driver: '', fee: type === 'delivery' ? S.cfg.fee : 0, disc: null, pays: [], lines: [], status: 'open', stage: 'new', at: Date.now() }; S.orders.push(o); S.cur = o.id; return o; };
const tidy = () => { S.orders = S.orders.filter((o) => o.status !== 'open' || o.lines.length || o.id === S.cur); };
const logo = () => `<img src="${esc(S.logo || 'logo.png')}" alt="">`;

function toast(msg, undo, label = t('undo')) {
  const e = $('#toast'); e.textContent = msg; e.className = 'on'; clearTimeout(timer);
  if (undo) { const b = document.createElement('button'); b.textContent = label; b.onclick = () => { e.className = ''; undo(); }; e.append(b); }
  timer = setTimeout(() => { e.className = ''; }, undo ? 6000 : 2600);
}
const modText = (l, lang) => l.mods.map((m) => (m.out ? `${T.without[lang === 'es' ? 0 : 1]} ${esc(m[lang])}` : `+ ${esc(m[lang])}`));

// ---------- screens ----------
const sums = (o, x) => `<dl><div><dt>${t('subtotal')}</dt><dd>${money(x.gross)}</dd></div>
  ${x.discount ? `<div><dt>${t('discount')} ${o.disc.pct}%</dt><dd>-${money(x.discount)}</dd></div>` : ''}${x.fee ? `<div><dt>${t('fee')}</dt><dd>${money(x.fee)}</dd></div>` : ''}
  ${x.taxes.map((r) => `<div><dt>ITBMS ${r.rate}%</dt><dd>${money(r.tax)}</dd></div>`).join('')}<div class="big"><dt>${t('total')}</dt><dd>${money(x.total)}</dd></div>
  ${x.paid ? `<div><dt>${t('paid')}</dt><dd>${money(x.paid)}</dd></div><div><dt><b>${t('due')}</b></dt><dd><b>${money(x.due)}</b></dd></div>` : ''}</dl>`;

const LATE = 30, late = (o) => mins(o.at) >= LATE;
const ICON = { sell: 'M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2zM9 8h6M9 12h6', tables: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z', orders: 'M12 7v5l3 2M12 3a9 9 0 1 0 .01 0', reports: 'M5 20v-7M12 20V5M19 20v-10', more: 'M5 12h.01M12 12h.01M19 12h.01', search: 'M11 4a7 7 0 1 0 .01 0M16 16l4 4', go: 'M9 5l7 7-7 7', x: 'M6 6l12 12M18 6L6 18' };
const icon = (k) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[k]}"/></svg>`;
const seg = (act, list, on) => `<div class="seg" role="group">${list.map(([k, l]) => `<button type="button" data-a="${act}" data-v="${k}" aria-pressed="${on === k}">${l}</button>`).join('')}</div>`;
const lineRow = (l, off) => `<button class="ln ${l.void ? 'gone' : ''}" data-a="line" data-v="${l.id}" ${l.void || off ? 'disabled' : ''}><span class="n">${l.qty}</span><span><b>${nm(l)}</b>${modText(l, S.lang).map((m) => `<small>${m}</small>`).join('')}${l.note ? `<small>${esc(l.note)}</small>` : ''}</span><span class="m">${money(l.void ? 0 : lineTotal(l))}</span></button>`;

function slip() {
  const o = cur(), head = seg('type', ['dine', 'take', 'delivery'].map((k) => [k, t(k)]), o?.type);
  const back = `<button class="ib only-s" data-a="hide" aria-label="${t('back')}">${icon('x')}</button>`;
  if (!o) return `<div class="top"><h2>${t('newo')}</h2>${back}</div>${head}<div class="lines none"><p>${t('empty')}</p></div>`;
  const x = sumOf(o), p = pending(o), n = p.add.length + p.cancel.length, off = x.paid > 0, sent = o.lines.filter((l) => l.sent || l.void), tips = off ? [] : suggest(S.orders, o, S.menu);
  const who = o.type === 'dine' ? (o.table ? '' : `<button class="who" data-a="pick">${t('pick')}${icon('go')}</button>`) : `<button class="who" data-a="cust">${esc([o.name, o.phone, o.addr].filter(Boolean).join(' · ')) || t('customer')}${icon('go')}</button>`;
  const pay = (c) => btn('pay', `<span>${t('pay')}</span><span>${money(x.due)}</span>`, `big ${c}`, live(o).length ? '' : 'disabled');
  return `<div class="top"><div><h2>${o.type === 'dine' ? (o.table ? `${t('dine')} ${o.table}` : t('newo')) : t(o.type)}</h2><small>#${o.no} · ${mins(o.at)} ${t('min')}</small></div><button class="ib" data-a="options" aria-label="${t('options')}">${icon('more')}</button>${back}</div>${head}${who}
    <div class="lines ${o.lines.length ? '' : 'none'}">${p.add.length ? `<h4>${t('toSend')}</h4>${p.add.map((l) => lineRow(l, off)).join('')}` : ''}${sent.length ? `<h4>${t('incocina')}</h4>${sent.map((l) => lineRow(l, off)).join('')}` : ''}${o.lines.length ? '' : `<p>${t('empty')}</p>`}</div>
    ${tips.length ? `<div class="hint"><small>${t('usually')}</small>${tips.map((m) => `<button data-a="item" data-v="${esc(m.id)}">+ ${nm(m)} <span>${money(m.price)}</span></button>`).join('')}</div>` : ''}
    <div class="foot">${sums(o, x)}${n ? `${btn('send', `<span>${t('send')}</span><span>${n}</span>`, 'big go')}${pay('')}` : pay('go')}</div>`;
}
const BIG = matchMedia('(min-width:700px)'); BIG.addEventListener('change', () => render());
const findBox = () => `<label class="find">${icon('search')}<span class="sr">${t('findItem')}</span><input id="q" type="search" placeholder="${t('findItem')}" value="${esc(q)}" autocomplete="off"></label>`;
// fotos.html is the same demo with a picture on every sample product
const PICS = 'photos' in document.documentElement.dataset ? new Set(Demo.menu().map((p) => p.id)) : new Set();
const pic = (p) => (PICS.has(p.id) ? `<img src="img/${p.id}.jpg" alt="" width="640" height="640">` : '');
const tiles = () => { const o = cur(), n = {}, s = q.trim().toLowerCase(); if (o) live(o).forEach((l) => { n[l.pid] = (n[l.pid] || 0) + l.qty; });
  return Demo.cats.map(([k, es, en]) => { const a = S.menu.filter((p) => p.cat === k && (s ? `${p.es} ${p.en}`.toLowerCase().includes(s) : !cat || cat === k));
    return a.length ? `<section class="c-${k}"><h3>${li() ? en : es}</h3><div class="tiles">${a.map((p) => `<button class="tile" data-a="item" data-v="${esc(p.id)}" ${p.on ? '' : 'disabled'}>${pic(p)}<b>${nm(p)}</b>${p.des ? `<small>${esc(li() ? p.den : p.des)}</small>` : ''}<i>${p.on ? money(p.price) : t('out')}</i>${n[p.id] ? `<em>${n[p.id]}</em>` : ''}</button>`).join('')}</div></section>` : ''; }).join('') || `<p class="muted">${t('nothing')}</p>`; };
const SCREEN = {
  sell() {
    const o = cur(), n = o ? sum(live(o), (l) => l.qty) : 0;
    return `<div class="goods"><div class="tools">${BIG.matches ? '' : findBox()}<div class="chips">${[['', T.everything[0], T.everything[1]], ...Demo.cats].map(([k, es, en]) => `<button class="chip c-${k}" data-a="cat" data-v="${k}" aria-pressed="${cat === k}">${li() ? en : es}</button>`).join('')}</div></div><div id="tiles">${tiles()}</div></div>
      <aside aria-label="${t('order')}">${slip()}</aside><div class="bar">${n ? btn('show', `<span>${t('view')} · ${n}</span><span>${money(sumOf(o).due)}</span>`, 'go big') : btn('show', `<span>${o?.table ? `${t('dine')} ${o.table}` : t('newo')}</span>${icon('go')}`, 'big')}</div>`;
  },
  tables() {
    const ns = Array.from({ length: S.cfg.tables }, (_, i) => i + 1), on = ns.filter(at).length;
    return `<div class="head"><h2>${t('tables')}</h2><p>${on} / ${ns.length} ${t('busy')}</p></div><div class="floor">${ns.map((n) => { const o = at(n);
      return `<button class="tbl ${o ? 'on' : ''} ${o && late(o) ? 'late' : ''}" data-a="table" data-v="${n}"><strong>${n}</strong>${o ? `<span><b>${money(sumOf(o).due)}</b><small>${mins(o.at)} ${t('min')}</small></span>` : `<small>${t('free')}</small>`}</button>`; }).join('')}</div>`;
  },
  orders() {
    const list = S.orders.filter((o) => o.type !== 'dine' && o.lines.length && o.status !== 'void' && o.stage !== 'done').sort((a, b) => a.at - b.at);
    const next = (o) => (o.stage === 'kitchen' ? 'ready' : o.stage === 'ready' && o.type === 'delivery' ? 'route' : 'done');
    const card = (o) => { const x = sumOf(o), k = next(o); return `<article class="card ${late(o) ? 'late' : ''}"><button class="body" data-a="${o.status === 'open' ? 'open' : 'receipt'}" data-v="${o.id}"><span class="p"><b>${esc(o.name) || t(o.type)}</b><small class="time">${mins(o.at)} ${t('min')}</small></span><small>${t(o.type)} · #${o.no}${o.driver ? ` · ${esc(o.driver)}` : ''}</small><span>${live(o).map((l) => `${l.qty} ${nm(l)}`).join(', ')}</span>${o.addr ? `<small>${esc(o.addr)} · ${esc(o.phone)}</small>` : ''}</button>
      <div class="p"><span class="${x.due ? 'owe' : 'muted'}">${x.due ? `${t('unpaid')} ${money(x.due)}` : t('paid')}</span>${o.stage === 'new' ? '' : btn('stage', t({ ready: 'toReady', route: 'toRoute', done: 'toDone' }[k]), 'sm', `data-v="${o.id}" data-k="${k}"`)}</div></article>`; };
    const cols = [['kitchen', (o) => /new|kitchen/.test(o.stage)], ['ready', (o) => o.stage === 'ready'], ['route', (o) => o.stage === 'route']];
    return `<div class="head"><h2>${t('orders')}</h2></div><div class="board">${cols.map(([k, f]) => { const a = list.filter(f); return `<section><h3>${t(k)} <span>${a.length}</span></h3>${a.map(card).join('') || `<p class="muted">${t('nothing')}</p>`}</section>`; }).join('')}</div>
      <div class="head"><h2>${t('history')}</h2><label class="find">${icon('search')}<span class="sr">${t('search')}</span><input id="find" type="search" placeholder="${t('search')}" value="${esc(find)}"></label></div><div class="list" id="hist">${hist()}</div>`;
  },
  reports() {
    const r = report(ranged(), S.cfg), H = (h) => new Date(2020, 0, 1, h).toLocaleTimeString(li() ? 'en-US' : 'es-PA', { hour: 'numeric' }), hrs = Object.keys(r.hour).map(Number).sort((a, b) => a - b), max = Math.max(1, ...Object.values(r.hour)), peak = hrs.find((h) => r.hour[h] === max);
    const items = Object.values(r.item).sort((a, b) => b.total - a.total).slice(0, 6), g = (l, v) => `<div><span>${l}</span><b>${v}</b></div>`, pairs = (o) => Object.entries(o).map(([k, v]) => [t(k), v]).sort((a, b) => b[1] - a[1]);
    return `<div class="head"><h2>${t('reports')}</h2>${seg('range', [['shift', t('shiftR')], ['today', t('today')], ['all', t('all')]], range)}</div>
      ${r.n ? `<div class="kpi">${g(t('sales'), money(r.total))}${g(t('tickets'), r.n)}${g(t('avg'), money(r.avg))}${g(t('peak'), H(peak))}</div>
      <section class="panel"><h3>${t('byHour')}</h3><div class="hours">${hrs.map((h) => `<div class="${h === peak ? 'pk' : ''}"><small>${'$' + Math.round(r.hour[h] / 100)}</small><i style="height:${Math.max(2, r.hour[h] / max * 130)}px"></i><span>${H(h)}</span></div>`).join('')}</div></section>
      <div class="cols"><section class="panel"><h3>${t('top')}</h3>${bars(items.map((i) => [`${nm(i)} <small>× ${i.qty}</small>`, i.total]))}</section><section class="panel"><h3>${t('method')}</h3>${bars(pairs(r.method))}<h3 style="margin-top:14px">${t('byType')}</h3>${bars(pairs(r.type))}</section></div>
      <section class="panel p"><span>${t('net')} <b>${money(r.net)}</b> · ITBMS <b>${money(r.tax)}</b> · ${t('discount')} <b>${money(r.discount)}</b> · ${t('tip')} <b>${money(r.tips)}</b></span>${btn('copy', t('copy'), 'sm')}</section>` : `<p class="muted">${t('nothing')}</p>`}`;
  },
  more() {
    const it = (act, v, a, b, c = '') => `<button class="it" data-a="${act}" data-v="${v}"><span>${a}<small>${b}</small></span>${c}${icon('go')}</button>`;
    return `<div class="head"><h2>${t('more')}</h2></div><div class="list slim">${it('go', 'register', t('register'), S.shift ? `${t('regOpen')} · ${clock(S.shift.at)}` : t('regClosed'))}${it('go', 'menu', t('menu'), t('menuNote'))}${it('go', 'setup', t('setup'), t('setNote'))}${it('reset', '', t('reset'), t('resetNote'))}</div>`;
  },
  register() {
    const s = S.shift, past = S.shifts.length ? `<section style="margin-top:34px"><h2>${t('past')}</h2><div class="list">${S.shifts.slice().reverse().map((c) => `<div class="it"><span>${day(c.end)}, ${clock(c.end)}<small>${t('expected')} ${money(c.expected)} · ${t('counted')} ${money(c.counted)}</small></span><b>${t('diff')} ${money(c.counted - c.expected)}</b></div>`).join('')}</div></section>` : '';
    if (!s) return `<h2>${t('closed')}</h2><div style="margin:18px 0">${btn('openReg', t('openReg'), 'go big')}</div>${past}`;
    const x = shiftSum(s, S.orders), top = Math.max(1, ...Object.values(x.by));
    return `<div class="head"><h2>${t('register')}</h2><p>${t('since')} ${clock(s.at)}</p></div><div class="kpi"><div><span>${t('taken')}</span><b>${money(x.taken)}</b></div></div>
      <div class="cols"><section class="panel"><h3>${t('method')}</h3>${bars(Object.entries(x.by).map(([k, v]) => [t(k), v]), top)}<dl>${`<div><dt>${t('tip')}</dt><dd>${money(sum(Object.values(x.tips), (n) => n))}</dd></div>`}</dl></section>
      <section class="panel"><h3>${t('moves')}</h3><div class="list"><div class="it"><span>${t('float')}</span><b>${money(s.open)}</b></div>${s.moves.map((m) => `<div class="it"><span>${esc(m.why)}<small>${clock(m.at)}</small></span><b>${money(m.amount)}</b></div>`).join('')}</div>
      <div class="two">${btn('move', t('cashIn'), '', 'data-v="1"')}${btn('move', t('cashOut'), '', 'data-v="-1"')}</div></section></div><div style="margin-top:28px">${btn('closeReg', t('closeReg'), 'big')}</div>${past}`;
  },
  menu() {
    return `<div class="head"><h2>${t('menu')}</h2>${btn('editItem', t('newItem'), 'go', 'data-v=""')}</div><div class="cols">${Demo.cats.map(([k, es, en]) => `<section><h3>${li() ? en : es}</h3><div class="list">${S.menu.filter((p) => p.cat === k).map((p) => `<button class="it" data-a="editItem" data-v="${esc(p.id)}">${pic(p)}<span>${nm(p)}<small>ITBMS ${p.tax}%${p.on ? '' : ` · ${t('out')}`}</small></span><b>${money(p.price)}</b></button>`).join('')}</div></section>`).join('')}
      <section><h3>${t('extraList')}</h3><div class="list">${S.extras.map((p) => `<button class="it" data-a="editExtra" data-v="${esc(p.id)}"><span>${nm(p)}</span><b>${money(p.price)}</b></button>`).join('')}</div></section></div>`;
  },
  setup() {
    const c = S.cfg, f = (k, l, v, x = '') => `<label>${t(l)}<input id="st-${k}" name="${k}" value="${esc(v)}" ${x}></label>`;
    return `<div class="head"><h2>${t('setup')}</h2></div><div class="cols"><form id="setF" class="list" style="gap:15px" novalidate>${f('name', 'biz', c.name, 'maxlength="40"')}${f('tables', 'nTables', c.tables, 'inputmode="numeric"')}${f('fee', 'feeDef', (c.fee / 100).toFixed(2), 'inputmode="decimal"')}${f('tip', 'tipSug', c.tip, 'inputmode="numeric"')}
      <label>${t('kitLang')}<select id="st-kitchen" name="kitchen"><option value="es" ${c.kitchen === 'es' ? 'selected' : ''}>Español</option><option value="en" ${c.kitchen === 'en' ? 'selected' : ''}>English</option></select></label><p class="err"></p><button class="btn go">${t('save')}</button></form>
      <section><h3>${t('logo')}</h3>${`<img src="${esc(S.logo || 'logo.png')}" alt="" style="max-width:220px;max-height:160px;object-fit:contain">`}<label>${t('logoPick')}<input id="logoF" type="file" accept="image/*" style="padding:9px"></label>${S.logo ? btn('logoDel', t('logoDel'), 'thin') : ''}</section></div>`;
  },
};
const bars = (a, top = Math.max(1, ...a.map((x) => x[1]))) => a.map(([l, v]) => `<div class="hb"><span>${l}</span><i style="width:${v / top * 100}%"></i><span>${money(v)}</span></div>`).join('') || `<p class="muted">${t('nothing')}</p>`;
const ranged = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return S.orders.filter((o) => o.status === 'paid' && (range === 'all' || (range === 'today' ? o.paidAt >= +d : S.shift && o.pays.some((p) => p.shift === S.shift.id)))); };
const hist = () => { const q = find.trim().toLowerCase(); return S.orders.filter((o) => o.status !== 'open' && (!q || `#${o.no} ${o.name} ${where(o)}`.toLowerCase().includes(q))).sort((a, b) => (b.paidAt || b.at) - (a.paidAt || a.at)).slice(0, 40)
  .map((o) => `<button class="it" data-a="receipt" data-v="${o.id}"><span>#${o.no} ${where(o)}<small>${clock(o.paidAt || o.at)} · ${o.status === 'void' ? `${t('voided')}: ${esc(o.why)}` : [...new Set(o.pays.map((p) => t(p.method)))].join(', ')}</small></span><b>${money(sumOf(o).total)}</b></button>`).join('') || `<p class="muted">${t('nothing')}</p>`; };

const TABS = ['sell', 'tables', 'orders', 'reports', 'more'];
function render() {
  save(); document.documentElement.lang = S.lang;
  const wait = S.orders.filter((o) => o.type !== 'dine' && o.lines.length && o.status !== 'void' && o.stage !== 'done').length, ls = $('.lines')?.scrollTop || 0, gs = $('.goods')?.scrollTop || 0, cs = $('.chips')?.scrollLeft || 0, tab = TABS.includes(view) ? view : 'more';
  $('#app').innerHTML = `<nav aria-label="${esc(S.cfg.name)}">${TABS.map((v) => `<button data-a="go" data-v="${v}" ${tab === v ? 'aria-current="page"' : ''}>${icon(v)}<span>${t(v)}</span>${v === 'orders' && wait ? `<b>${wait}</b>` : ''}</button>`).join('')}</nav>
    <header>${logo()}<h1 class="sr">${esc(S.cfg.name)}</h1>${view === 'sell' && BIG.matches ? findBox() : ''}<button class="state ${S.shift ? 'ok' : ''}" data-a="go" data-v="register">${S.shift ? t('regOpen') : t('regClosed')}</button><button class="demo" data-a="about">${t('demoTag')}</button>${seg('lang', [['es', 'ES'], ['en', 'EN']], S.lang)}</header>
    <main class="${view} ${show ? 'show' : ''}">${SCREEN[view]()}</main>`;
  if ($('.lines')) $('.lines').scrollTop = ls; if ($('.goods')) { $('.goods').scrollTop = gs; $('.chips').scrollLeft = cs; }
}
const go = (v) => { view = v; show = false; tidy(); history.replaceState(null, '', '#' + HASH[v]); render(); scrollTo(0, 0); };

// ---------- dialogs ----------
const open = (html) => { dlg.innerHTML = html; if (!dlg.open) dlg.showModal(); dlg.scrollTop = 0; };
const shut = () => dlg.close();
// fn returns an error text, or nothing when it is done
function form(title, body, ok, fn, red) {
  open(`<form novalidate><h2>${title}</h2>${body}<p class="err" role="alert"></p><div class="acts">${btn('shut', t('cancel'), 'thin')}<button class="btn ${red ? 'red' : 'go'}">${ok}</button></div></form>`);
  $('form', dlg).onsubmit = (e) => { e.preventDefault(); const bad = fn(Object.fromEntries(new FormData(e.target))); if (bad) $('.err', dlg).textContent = bad; };
}
const inp = (id, label, v = '', x = '') => `<label>${label}<input id="d-${id}" name="${id}" value="${esc(v)}" autocomplete="off" ${x}></label>`;
const canPrint = () => self === top;
const paperDlg = (title, paper, note = '') => open(`<div class="dl"><h2 class="np">${title}</h2><div class="paper">${paper}</div>${note ? `<p class="muted np">${note}</p>` : ''}<div class="acts np">${canPrint() ? btn('print', t('print')) : ''}${btn('shut', t('close'), 'go')}</div></div>`);

const kitchenPaper = (o, add, cancel, when) => { const L = S.cfg.kitchen, i = L === 'es' ? 0 : 1;
  const items = (a) => a.map((l) => `<p class="l">${l.qty} x ${esc(l[L])}</p>${modText(l, L).map((m) => `<p class="m">${m.toUpperCase()}</p>`).join('')}${l.note ? `<p class="m">** ${esc(l.note)}</p>` : ''}`).join('');
  return `<h4>${T[o.type][i].toUpperCase()}${o.type === 'dine' ? ' ' + o.table : ''}</h4><p class="p"><span>#${o.no} ${esc(o.name)}</span><span>${clock(when)}</span></p><hr>${items(add)}${cancel.length ? `${add.length ? '<hr>' : ''}<p><b>*** ${T.void[i]} ***</b></p>${items(cancel)}` : ''}`; };
const billPaper = (o) => { const x = sumOf(o), p = (a, b) => `<p class="p"><span>${a}</span><span>${b}</span></p>`;
  return `<div class="c">${logo()}<h4>${esc(S.cfg.name)}</h4><p>${where(o)} · #${o.no}</p><p>${day(o.paidAt || Date.now())}, ${clock(o.paidAt || Date.now())}</p></div><hr>${live(o).map((l) => p(`${l.qty} x ${nm(l)}`, money(lineTotal(l))) + l.mods.filter((m) => m.price).map((m) => `<p class="m">+ ${nm(m)}</p>`).join('')).join('')}<hr>
    ${p(t('subtotal'), money(x.gross))}${x.discount ? p(`${t('discount')} ${o.disc.pct}%`, '-' + money(x.discount)) : ''}${x.fee ? p(t('fee'), money(x.fee)) : ''}${x.taxes.map((r) => p(`ITBMS ${r.rate}%`, money(r.tax))).join('')}<p class="p l"><span>${t('total').toUpperCase()}</span><span>${money(x.total)}</span></p>
    ${o.pays.length ? `<hr>${o.pays.map((y) => p(t(y.method), money(y.amount)) + (y.change ? p(t('change'), money(y.change)) : '')).join('')}${x.tips ? p(t('tip'), money(x.tips)) : ''}` : ''}<hr><p class="c">${t('notFiscal')}</p>`; };

function ready(o) {
  if (o.type === 'dine' && !o.table) { pick(); return t('needTable'); }
  if (o.type === 'delivery' && !(o.phone && o.addr)) { cust(o); return t('needAddr'); }
}
function send(o) {
  const now = Date.now(), p = markSent(o, now); if (o.stage === 'new' || (p.add.length && o.stage === 'ready')) o.stage = 'kitchen';
  return p.add.length + p.cancel.length ? kitchenPaper(o, p.add, p.cancel, now) : '';
}
function pick(first) {
  open(`<div class="dl"><h2>${t('pick')}</h2><div class="floor" style="grid-template-columns:repeat(4,minmax(0,1fr));margin:0;gap:10px">${Array.from({ length: S.cfg.tables }, (_, i) => i + 1).map((n) => { const o = at(n); return `<button class="tbl ${o ? 'on' : ''}" style="min-height:72px;padding:4px" data-a="seat" data-v="${n}" data-k="${first ? 1 : ''}" ${o && !first ? 'disabled' : ''}><strong style="font-size:26px">${n}</strong></button>`; }).join('')}</div><p class="err" role="alert"></p>${btn('shut', t('cancel'), 'thin')}</div>`);
}
function cust(o) {
  form(t('customer'), inp('name', t('name'), o.name, 'maxlength="60"') + inp('phone', t('phone'), o.phone, 'type="tel" maxlength="30"') + (o.type === 'delivery' ? inp('addr', t('addr'), o.addr, 'maxlength="160"') + `<div class="two">${inp('driver', t('driver'), o.driver, 'maxlength="40"')}${o.pays.length ? '' : inp('fee', t('fee'), (o.fee / 100).toFixed(2), 'inputmode="decimal"')}</div>` : ''), t('save'), (d) => {
    if (o.type === 'delivery') { if (!d.phone.trim() || !d.addr.trim()) return t('needAddr'); if ('fee' in d) { const f = cents(d.fee); if (f == null) return t('needNum'); o.fee = f; } o.addr = d.addr.trim(); o.driver = d.driver.trim(); }
    o.name = d.name.trim(); o.phone = d.phone.trim(); shut(); render();
  });
}
function item(p, l) {
  const outs = new Set(l ? l.mods.filter((m) => m.out).map((m) => m.k) : []), ins = new Set(l ? l.mods.filter((m) => !m.out).map((m) => m.id) : []); let n = l.qty;
  const base = [...new Set((p.stack || []).filter((k) => Demo.parts[k]))], ex = p.cat === 'burger' ? S.extras : [];
  const each = () => p.price + sum(ex.filter((e) => ins.has(e.id)), (e) => e.price);
  const draw = () => { $('#d-n', dlg).textContent = n; $('#d-ok', dlg).textContent = `${t('save')} · ${money(each() * n)}`; dlg.querySelectorAll('[data-m]').forEach((b) => b.setAttribute('aria-pressed', (b.dataset.o ? outs : ins).has(b.dataset.m))); };
  open(`<form novalidate><div class="p"><h2>${nm(p)}</h2><div class="q" aria-label="${t('qty')}"><button type="button" data-q="-1" aria-label="-1">−</button><b id="d-n"></b><button type="button" data-q="1" aria-label="+1">+</button></div></div>
    ${base.length ? `<div><h3>${t('remove')}</h3><div class="opt">${base.map((k) => `<button type="button" class="chip off" data-m="${k}" data-o="1">${Demo.parts[k][li()]}</button>`).join('')}</div></div>` : ''}
    ${ex.length ? `<div><h3>${t('extras')}</h3><div class="ext">${ex.map((e) => `<button type="button" data-m="${esc(e.id)}"><span>${nm(e)}</span><small>+${money(e.price)}</small></button>`).join('')}</div></div>` : ''}
    ${inp('note', t('note'), l.note, 'maxlength="80"')}<div class="acts">${btn('drop', t('removeLine'), '', `data-v="${l.id}"`)}<button class="btn go" id="d-ok" style="flex:2"></button></div></form>`);
  const f = $('form', dlg);
  f.onclick = (e) => { const b = e.target.closest('button'); if (b?.dataset.m) { const s = b.dataset.o ? outs : ins; s.has(b.dataset.m) ? s.delete(b.dataset.m) : s.add(b.dataset.m); draw(); } if (b?.dataset.q) { n = Math.min(99, Math.max(1, n + +b.dataset.q)); draw(); } };
  f.onsubmit = (e) => { e.preventDefault(); l.mods = [...[...outs].map((k) => ({ out: 1, k, es: Demo.parts[k][0], en: Demo.parts[k][1], price: 0 })), ...ex.filter((x) => ins.has(x.id)).map((x) => ({ ...x }))]; l.note = f.note.value.trim(); l.qty = n; shut(); render(); };
  draw();
}
const editLine = (l) => item({ ...(S.menu.find((x) => x.id === l.pid) || { cat: '' }), es: l.es, en: l.en, price: l.price }, l);
function put(p, qty = 1, mods = [], note = '') {
  let o = cur() || make('take'); if (o.pays.length) { toast(t('partial')); return null; }
  const same = o.lines.find((l) => !l.sent && !l.void && l.pid === p.id && l.price === p.price && l.note === note && JSON.stringify(l.mods) === JSON.stringify(mods));
  if (same) { same.qty = Math.min(99, same.qty + qty); return same; }
  const l = {  id: S.id++, pid: p.id, es: p.es, en: p.en, price: p.price, tax: p.tax, qty, mods, note, sent: 0 }; o.lines.push(l); return l;
}
function payDlg(o) {
  if (!S.shift) { go('register'); toast(t('needShift')); return; }
  const bad = ready(o); if (bad) { const e = $('.err', dlg); if (e) e.textContent = bad; return; }
  const due = sumOf(o).due; if (!due) return finish(o, '');
  let method = 'card', tip = 0, share = o.pays.length ? 0 : 1;
  form(`${t('pay')} ${money(due)}`, `<div class="ways" role="group">${['card', 'cash', 'yappy', 'ach'].map((m) => `<button type="button" data-pm="${m}">${t(m)}</button>`).join('')}</div>
    <div id="d-gotw"><div class="opt" id="d-bills"></div>${inp('got', t('got'), '', 'inputmode="decimal"')}</div>
    <div><h3>${t('tipNote')}</h3><div class="opt">${[0, ...new Set([S.cfg.tip, 15].filter(Boolean))].map((n) => `<button type="button" class="chip" data-pt="${n}">${n ? n + '%' : t('none')}</button>`).join('')}</div></div>
    <details><summary>${t('split')}</summary><div class="opt">${[1, 2, 3, 4, 5, 6].map((n) => `<button type="button" class="chip" data-ps="${n}">${n === 1 ? t('whole') : `1/${n}`}</button>`).join('')}</div>${inp('amount', t('amount'), (due / 100).toFixed(2), 'inputmode="decimal"')}</details><dl id="d-sum"></dl>`, t('charge'), (d) => {
    const a = cents(d.amount); if (!a) return t('needNum'); if (a > due) return t('tooMuch');
    const tp = Math.round(a * tip / 100), got = method === 'cash' && d.got.trim() ? cents(d.got) : null; if (method === 'cash' && d.got.trim() && got == null) return t('needNum'); if (got != null && got < a + tp) return t('short');
    const paper = send(o); o.pays.push({ method, amount: a, tip: tp, change: got == null ? 0 : got - a - tp, at: Date.now(), shift: S.shift.id });
    if (a === due) finish(o, paper); else { render(); payDlg(o); toast(t('partial')); }
  });
  const f = $('form', dlg), draw = () => {
    dlg.querySelectorAll('[data-pm]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.pm === method)); dlg.querySelectorAll('[data-pt]').forEach((b) => b.setAttribute('aria-pressed', +b.dataset.pt === tip)); dlg.querySelectorAll('[data-ps]').forEach((b) => b.setAttribute('aria-pressed', +b.dataset.ps === share));
    $('#d-gotw', dlg).hidden = method !== 'cash'; const a = cents(f.amount.value) || 0, tp = Math.round(a * tip / 100), got = cents(f.got.value);
    $('#d-bills', dlg).innerHTML = a ? bills(a + tp).map((n, i) => `<button type="button" class="chip" data-pb="${n}" aria-pressed="${got === n}">${i ? money(n) : t('exact')}</button>`).join('') : '';
    $('#d-sum', dlg).innerHTML = `${tp ? `<div><dt>${t('tip')}</dt><dd>${money(tp)}</dd></div>` : ''}<div class="big"><dt>${t('charge')}</dt><dd>${money(a + tp)}</dd></div>${method === 'cash' && got != null && got >= a + tp ? `<div><dt>${t('change')}</dt><dd><b>${money(got - a - tp)}</b></dd></div>` : ''}`; };
  f.addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; const d = b.dataset; if (d.pm) method = d.pm; else if (d.pb) f.got.value = (d.pb / 100).toFixed(2); else if (d.pt) tip = +d.pt; else if (d.ps) { share = +d.ps; f.amount.value = (parts(due, share)[0] / 100).toFixed(2); } else return; draw(); });
  f.addEventListener('input', (e) => { if (e.target.name === 'amount') share = 0; draw(); }); draw();
}
function finish(o, paper) {
  const now = Date.now(); paper ||= send(o);
  o.status = 'paid'; o.paidAt = now; if (o.type === 'dine') o.stage = 'done'; if (S.cur === o.id) S.cur = null; show = false; render(); toast(t('done'));
  paperDlg(t('receipt'), billPaper(o));
}

// ---------- what each button does ----------
const DO = {
  go: (v) => go(v), lang: (v) => { S.lang = v; render(); }, cat: (v) => { cat = v; render(); }, show: () => { show = true; render(); scrollTo(0, 0); }, hide: () => { show = false; render(); }, shut, print: () => print(), range: (v) => { range = v; render(); },
  reset: () => form(t('reset'), `<p>${t('resetQ')}</p>`, t('reset'), () => { const lang = S.lang, lg = S.logo; S = Demo.seed(Date.now()); S.lang = lang; S.logo = lg; shut(); go('sell'); }, true),
  item: (v) => { const p = S.menu.find((x) => x.id === v), l = put(p); render(); if (l && p.cat === 'burger') toast(`${p[S.lang]} ${t('added')}`, () => { if (cur()?.lines.includes(l) && !l.sent) editLine(l); }, t('custom')); },
  drop: (v) => { const o = cur(), i = o.lines.findIndex((l) => l.id === +v), [l] = o.lines.splice(i, 1); shut(); render(); toast(t('removed'), () => { if (o.status === 'open') { o.lines.splice(i, 0, l); render(); } }); },
  about: () => open(`<div class="dl"><h2>${t('demoTag')}</h2><p>${t('demo')}${PICS.size ? ` ${t('photoNote')}` : ''}</p><div class="acts">${btn('reset', t('reset'))}${btn('shut', t('close'), 'go')}</div></div>`),
  options: () => { const o = cur(), off = o.pays.length > 0, any = live(o).length > 0, b = (act, l, dis) => `<button class="it" data-a="${act}" ${dis ? 'disabled' : ''}><span>${l}</span>${icon('go')}</button>`;
    open(`<div class="dl"><div class="p"><h2>${t('options')}</h2><button class="ib" data-a="shut" aria-label="${t('close')}">${icon('x')}</button></div><div class="list">${o.type === 'dine' ? b('pick', t(o.table ? 'move' : 'pick')) : b('cust', t('customer'))}${b('disc', t('discount'), off || !any)}${b('bill', t('bill'), !any)}${b('newo', t('newo'))}${b('voidOrder', t('voidOrder'), off)}</div></div>`); },
  line: (v) => { const o = cur(), l = o.lines.find((x) => x.id === +v);
    if (!l.sent) return editLine(l);
    form(`${t('voidItem')}: ${nm(l)}`, `<p>${t('voidNote')}</p>${inp('why', t('reason'), '', 'maxlength="80"')}`, t('voidItem'), (d) => { if (!d.why.trim()) return t('needWhy'); l.void = d.why.trim(); const paper = kitchenPaper(o, [], [l], Date.now()); l.voidSent = Date.now(); render(); paperDlg(t('ticket'), paper, t('ticketNote')); }, true); },
  type: (v) => { const o = cur(); if (v === 'dine' && !o?.table) return pick(!o); const x = o || make(v); if (x.pays.length) return; x.type = v; if (v !== 'dine') x.table = null; if (v === 'delivery') x.fee = x.fee || S.cfg.fee; render(); if (v === 'delivery' && !x.addr) cust(x); },
  pick: () => pick(), seat: (v, k) => { const n = +v; if (k) { const o = at(n); if (o) S.cur = o.id; else make('dine', n); } else { const o = cur(); o.type = 'dine'; o.table = n; } shut(); render(); },
  table: (v) => { const o = at(+v); if (o) S.cur = o.id; else make('dine', +v); go('sell'); show = !!o; render(); },
  open: (v) => { S.cur = +v; go('sell'); show = true; render(); }, newo: () => { shut(); S.cur = null; show = false; tidy(); render(); }, cust: () => cust(cur()),
  send: () => { const o = cur(), bad = ready(o); if (bad) { $('.err', dlg).textContent = bad; return; } const paper = send(o); render(); toast(t('sentOk')); paperDlg(t('ticket'), paper, t('ticketNote')); },
  pay: () => payDlg(cur()), bill: () => paperDlg(t('bill'), billPaper(cur())),
  disc: () => { const o = cur(); form(t('discount'), inp('pct', `${t('pct')} (0–100)`, o.disc?.pct ?? '', 'inputmode="numeric"') + inp('why', t('reason'), o.disc?.why, 'maxlength="80"'), t('save'), (d) => { if (!/^\d{1,3}$/.test(d.pct.trim()) || +d.pct > 100) return `${t('pct')}: 0–100`; if (+d.pct && !d.why.trim()) return t('needWhy'); o.disc = +d.pct ? { pct: +d.pct, why: d.why.trim() } : null; shut(); render(); }); },
  voidOrder: () => { const o = cur(), sent = o.lines.filter((l) => l.sent && !l.void); if (!sent.length) { S.orders = S.orders.filter((x) => x !== o); S.cur = null; show = false; shut(); return render(); }
    form(t('voidOrder'), `<p>${t('voidNote')}</p>${inp('why', t('reason'), '', 'maxlength="80"')}`, t('voidOrder'), (d) => { if (!d.why.trim()) return t('needWhy'); const paper = kitchenPaper(o, [], sent, Date.now()); o.status = 'void'; o.why = d.why.trim(); S.cur = null; show = false; render(); paperDlg(t('ticket'), paper, t('ticketNote')); }, true); },
  stage: (v, k) => { const o = by(v); if (k === 'done' && o.status === 'open') { S.cur = o.id; toast(t('payFirst')); return payDlg(o); } o.stage = k; render(); },
  receipt: (v) => { const o = by(v), can = o.status === 'paid' && S.shift && o.pays.length && o.pays.every((p) => p.shift === S.shift.id); paperDlg(t('receipt'), billPaper(o)); if (can) $('.acts', dlg).insertAdjacentHTML('afterbegin', btn('voidPaid', t('voidPaid'), 'thin', `data-v="${o.id}"`)); },
  voidPaid: (v) => { const o = by(v); form(`${t('voidPaid')} #${o.no}`, inp('why', t('reason'), '', 'maxlength="80"'), t('voidPaid'), (d) => { if (!d.why.trim()) return t('needWhy'); o.status = 'void'; o.why = d.why.trim(); shut(); render(); toast(t('voided')); }, true); },
  openReg: () => form(t('openReg'), inp('v', t('float'), '100.00', 'inputmode="decimal"'), t('openReg'), (d) => { const n = cents(d.v); if (n == null) return t('needNum'); S.shift = { id: S.id++, at: Date.now(), open: n, moves: [] }; shut(); render(); }),
  move: (v) => form(t(+v > 0 ? 'cashIn' : 'cashOut'), inp('v', '$', '', 'inputmode="decimal"') + inp('why', t('reason'), '', 'maxlength="80"'), t('save'), (d) => { const n = cents(d.v); if (!n) return t('needNum'); if (!d.why.trim()) return t('needWhy'); S.shift.moves.push({ at: Date.now(), amount: n * +v, why: d.why.trim() }); shut(); render(); }),
  closeReg: () => { const left = S.orders.filter((o) => o.status === 'open' && live(o).length).length; form(t('closeReg'), `${left ? `<p>${left} ${t('openLeft')}</p>` : ''}${inp('v', t('count'), '', 'inputmode="decimal"')}<p class="muted">${t('blind')}</p>`, t('closeReg'), (d) => { const n = cents(d.v); if (n == null) return t('needNum');
    const x = shiftSum(S.shift, S.orders), c = { ...S.shift, end: Date.now(), counted: n, expected: x.expected, taken: x.taken }; S.shifts.push(c); S.shift = null; render();
    open(`<div class="dl"><h2>${t('closeReg')}</h2><dl><div><dt>${t('sales')}</dt><dd>${money(c.taken)}</dd></div><div><dt>${t('expected')}</dt><dd>${money(c.expected)}</dd></div><div><dt>${t('counted')}</dt><dd>${money(n)}</dd></div><div class="big"><dt>${t('diff')}</dt><dd>${money(n - c.expected)}</dd></div></dl>${btn('shut', t('close'), 'go')}</div>`); }, true); },
  editItem: (v) => { const p = S.menu.find((x) => x.id === v), q = p || { cat: 'burger', es: '', en: '', price: 0, tax: 7, on: true }; form(p ? nm(p) : t('newItem'), inp('es', t('nameEs'), q.es, 'maxlength="50"') + inp('en', t('nameEn'), q.en, 'maxlength="50"') + `<div class="two">${inp('price', t('price'), p ? (q.price / 100).toFixed(2) : '', 'inputmode="decimal"')}<label>ITBMS<select id="d-tax" name="tax">${[0, 7, 10].map((n) => `<option value="${n}" ${n === q.tax ? 'selected' : ''}>${n}%</option>`).join('')}</select></label></div><label>${t('cat')}<select id="d-cat" name="cat">${Demo.cats.map(([k, es, en]) => `<option value="${k}" ${k === q.cat ? 'selected' : ''}>${li() ? en : es}</option>`).join('')}</select></label><label class="ck"><input type="checkbox" id="d-on" name="on" ${q.on ? 'checked' : ''}>${t('avail')}</label>`, t('save'), (d) => {
    const n = cents(d.price); if (!d.es.trim()) return t('needName'); if (!n) return t('needNum'); const x = { es: d.es.trim(), en: d.en.trim() || d.es.trim(), price: n, tax: +d.tax, cat: d.cat, on: !!d.on }; if (p) Object.assign(p, x); else S.menu.push({ id: 'n' + S.id++, ...x }); shut(); render(); toast(t('saved')); }); },
  editExtra: (v) => { const p = S.extras.find((x) => x.id === v); form(nm(p), inp('price', t('price'), (p.price / 100).toFixed(2), 'inputmode="decimal"'), t('save'), (d) => { const n = cents(d.price); if (n == null) return t('needNum'); p.price = n; shut(); render(); }); },
  copy: () => { const q = (x) => { const s = String(x); return /^[=+\-@]/.test(s) ? "'" + s : s.replace(/[\t\n]/g, ' '); }, rows = [['#', t('today'), t('order'), t('net'), 'ITBMS', t('total'), t('tip'), t('method')], ...ranged().map((o) => { const x = sumOf(o); return [o.no, `${day(o.paidAt)} ${clock(o.paidAt)}`, o.type === 'dine' ? `${t('dine')} ${o.table}` : `${t(o.type)} ${o.name}`, (x.net / 100).toFixed(2), (x.tax / 100).toFixed(2), (x.total / 100).toFixed(2), (x.tips / 100).toFixed(2), o.pays.map((p) => t(p.method)).join(' + ')]; })];
    navigator.clipboard.writeText(rows.map((r) => r.map(q).join('\t')).join('\n')).then(() => toast(t('copied')), () => toast(t('noCopy'))); },
  logoDel: () => { S.logo = ''; render(); },
};
document.addEventListener('click', (e) => { const b = e.target.closest('[data-a]'); if (b && !b.disabled) DO[b.dataset.a](b.dataset.v, b.dataset.k); });
document.addEventListener('input', (e) => { if (e.target.id === 'q') { q = e.target.value; $('#tiles').innerHTML = tiles(); }
  if (e.target.id === 'find') { find = e.target.value; $('#hist').innerHTML = hist(); } });
document.addEventListener('submit', (e) => { if (e.target.id !== 'setF') return; e.preventDefault(); const d = Object.fromEntries(new FormData(e.target)), n = +d.tables, fee = cents(d.fee), tip = +d.tip;
  const bad = !d.name.trim() ? t('needName') : !(Number.isInteger(n) && n > 0 && n <= 60) || S.orders.some((o) => o.status === 'open' && o.table > n) ? `${t('nTables')}: ${Math.max(1, ...S.orders.filter((o) => o.status === 'open').map((o) => o.table || 0))}–60` : fee == null ? t('needNum') : !(Number.isInteger(tip) && tip >= 0 && tip <= 30) ? `${t('tipSug')}: 0–30` : '';
  if (bad) { $('.err', e.target).textContent = bad; return; } Object.assign(S.cfg, { name: d.name.trim(), tables: n, fee, tip, kitchen: d.kitchen }); render(); toast(t('saved')); });
document.addEventListener('change', async (e) => { if (e.target.id !== 'logoF' || !e.target.files[0]) return; const u = URL.createObjectURL(e.target.files[0]), i = new Image();
  try { i.src = u; await i.decode(); const k = Math.min(1, 400 / Math.max(i.width, i.height)), c = document.createElement('canvas'); c.width = Math.round(i.width * k); c.height = Math.round(i.height * k); c.getContext('2d').drawImage(i, 0, 0, c.width, c.height); S.logo = c.toDataURL('image/png'); render(); toast(t('saved')); } catch { toast(t('logoBad')); } finally { URL.revokeObjectURL(u); } });
addEventListener('hashchange', () => { const v = viewNow(); if (v !== view) go(v); });
render();
}
