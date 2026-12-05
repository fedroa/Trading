/* desk.js v5 - terminal bergaya MT5 (paper trading) + analisa model bot, semua realtime dari Binance.
 * Mengganti seluruh angka tiruan. Akun virtual disimpan di localStorage browser (bukan uang sungguhan). */
(function () {
  'use strict';
  const G = '#26d0a0', R = '#ff5d6c', Y = '#f0b429', B = '#4da3ff', Mu = '#7d8aa0';
  const pretty = s => s === 'PAXGUSDT' ? 'XAU' : s.replace(/USDT$/, '');
  const SYMS = [M.symbol]; if (SYMS.indexOf('PAXGUSDT') < 0) SYMS.push('PAXGUSDT');
  const IVS = ['1m', '5m', '15m', '1h', '4h', '1d']; if (IVS.indexOf(M.interval) < 0) IVS.push(M.interval);
  const STEPS = { '1m': 60, '5m': 300, '15m': 900, '30m': 1800, '1h': 3600, '4h': 14400, '1d': 86400 };
  const FEE = M.fee, SLIP = M.slippage, RISK = M.risk, TH = M.rsi_entry, f2 = x => num(x, 2), f6 = x => (+x).toFixed(6);
  const col = x => x >= 0 ? G : R, sg = x => (x >= 0 ? '+' : '') + f2(x), $g = id => document.getElementById(id);
  const hm = t => new Date(t * 1000).toLocaleString('id-ID', { hour12: false, day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });

  // ---------- akun virtual ----------
  const KEY = 'qbd_acc_v1'; let A; try { A = JSON.parse(localStorage.getItem(KEY)); } catch (e) {}
  if (!A || A.bal == null) A = { bal: M.start_equity, pos: [], hist: [], seq: 1, auto: false, sig: {}, log: [], short: false };
  A.log = A.log || []; A.sig = A.sig || {}; A.short = !!A.short;
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(A)); } catch (e) {} };
  const Q = {};   // simbol -> {bid, ask, last, chg}
  let cur = { s: M.symbol, iv: M.interval }, K = [], E = null, gen = 0, ksock = null, an = null, tab = 'pos';
  const bidOf = s => Q[s] && Q[s].bid || (s === cur.s && K.length ? K[K.length - 1].close : 0);
  const askOf = s => Q[s] && Q[s].ask || bidOf(s);
  const pxClose = p => p.dir > 0 ? bidOf(p.sym) : askOf(p.sym);
  const floating = () => A.pos.reduce((a, p) => a + (pxClose(p) ? p.dir * (pxClose(p) - p.open) * p.vol : 0), 0);
  const margin = () => A.pos.reduce((a, p) => a + p.open * p.vol, 0);
  const equity = () => A.bal + floating();

  function openPos(sym, dir, vol, sl, tp, tag) {
    const price = dir > 0 ? askOf(sym) : bidOf(sym);
    if (!price) return 'Harga belum tersedia, tunggu feed live.';
    if (!(vol > 0)) return 'Volume harus lebih dari 0.';
    if (dir > 0 && ((sl && sl >= price) || (tp && tp <= price))) return 'BUY: SL harus di bawah dan TP di atas harga ' + f2(price) + '.';
    if (dir < 0 && ((sl && sl <= price) || (tp && tp >= price))) return 'SELL: SL harus di atas dan TP di bawah harga ' + f2(price) + '.';
    const notional = price * vol, free = equity() - margin();
    if (notional > free) return 'Margin tidak cukup (butuh ' + f2(notional) + ', bebas ' + f2(free) + ' USDT).';
    const fee = notional * FEE; A.bal -= fee;
    A.pos.push({ id: A.seq++, t: Math.floor(Date.now() / 1000), sym, dir, vol, open: price, sl: sl || 0, tp: tp || 0, fee, tag: tag || 'Manual' });
    save(); return null;
  }
  function closePos(p, price, why) {
    const profit = p.dir * (price - p.open) * p.vol, fee = price * p.vol * FEE; A.bal += profit - fee;
    A.pos = A.pos.filter(x => x !== p);
    A.hist.unshift({ id: p.id, t: p.t, t1: Math.floor(Date.now() / 1000), sym: p.sym, dir: p.dir, vol: p.vol, open: p.open, close: price, why, tag: p.tag, profit: profit - fee - p.fee });
    A.hist = A.hist.slice(0, 200); save();
  }
  function checkStops() {
    A.pos.slice().forEach(p => {
      const b = bidOf(p.sym), a = askOf(p.sym); if (!b) return;
      if (p.dir > 0) { if (p.sl && b <= p.sl) closePos(p, p.sl, 'SL'); else if (p.tp && b >= p.tp) closePos(p, p.tp, 'TP'); }
      else { if (p.sl && a >= p.sl) closePos(p, p.sl, 'SL'); else if (p.tp && a <= p.tp) closePos(p, p.tp, 'TP'); }
    });
  }

  // ---------- indikator (sama dengan main.py: EMA span, RSI & ATR Wilder 14) ----------
  function indic(K) {
    const aF = 2 / (M.ema_fast + 1), aS = 2 / (M.ema_slow + 1), E = { f: [], s: [], rsi: [], atr: [], G: [], L: [] };
    let f, s, g, l, atr;
    K.forEach((c, i) => {
      const pc = i ? K[i - 1].close : c.close, d = c.close - pc, gg = Math.max(d, 0), ll = Math.max(-d, 0), tr = Math.max(c.high - c.low, Math.abs(c.high - pc), Math.abs(c.low - pc));
      if (!i) { f = s = c.close; g = gg; l = ll; atr = c.high - c.low; } else { f += aF * (c.close - f); s += aS * (c.close - s); g += (gg - g) / 14; l += (ll - l) / 14; atr += (tr - atr) / 14; }
      E.f.push(f); E.s.push(s); E.G.push(g); E.L.push(l); E.atr.push(atr); E.rsi.push(l === 0 ? (g === 0 ? 50 : 100) : 100 - 100 / (1 + g / l));
    });
    return E;
  }
  const calc = () => { E = indic(K); };
  const analyse = () => analyseOf(K, E, cur.s, cur.iv);
  function analyseOf(K, E, sym, iv) {
    const n = K.length; if (n < M.ema_slow + 20 || !E) return null;
    const c = n - 1, p = n - 2, atr = E.atr[p], free = equity() - margin();
    const mk = d => {   // d = +1 (BUY) atau -1 (SELL): aturan SELL adalah cermin aturan BUY
      const up = d > 0, lvl = up ? TH : 100 - TH;
      const trend = up ? K[c].close > E.s[c] && E.f[c] > E.s[c] : K[c].close < E.s[c] && E.f[c] < E.s[c];
      const trendC = up ? K[p].close > E.s[p] && E.f[p] > E.s[p] : K[p].close < E.s[p] && E.f[p] < E.s[p];
      const crossC = up ? E.rsi[p - 1] <= lvl && E.rsi[p] > lvl : E.rsi[p - 1] >= lvl && E.rsi[p] < lvl;
      const crossL = up ? E.rsi[p] <= lvl && E.rsi[c] > lvl : E.rsi[p] >= lvl && E.rsi[c] < lvl;
      const price = (up ? askOf(sym) : bidOf(sym)) || K[c].close, sl = price - d * M.atr_sl * atr, tp = price + d * M.atr_tp * atr;
      const lot = Math.max(0, Math.min(RISK * equity() / (M.atr_sl * atr + price * SLIP), free * 0.99 / price));
      const rt = lvl / (100 - lvl), need = up ? rt * 13 * E.L[p] - 13 * E.G[p] : 13 * E.G[p] / rt - 13 * E.L[p];
      const state = trendC && crossC ? 'SIGNAL' : (trend && crossL ? 'SETUP' : (trend ? 'WAIT' : 'NO'));
      return { dir: d, state, trend, price, sl, tp, lot, trig: K[p].close + d * Math.max(need, 0), wrong: up ? E.rsi[p] > lvl : E.rsi[p] < lvl };
    };
    const Lg = mk(1), Sh = mk(-1), rk = { SIGNAL: 3, SETUP: 2, WAIT: 1, NO: 0 }, pr = rk[Sh.state] > rk[Lg.state] ? Sh : Lg;
    return Object.assign({}, pr, { atr, above: pr.wrong, rsiP: E.rsi[p], rsi: E.rsi[c], f: E.f[c], s: E.s[c], close: K[c].close, trendL: Lg.trend, trendS: Sh.trend, sigTime: K[p].time, left: K[c].time + (STEPS[iv] || 3600) - Date.now() / 1000 });
  }

  // ---------- UI ----------
  const css = 'body{background:#07090d}.gk{--b:#1b2430;--c:#0d1219;font-family:system-ui,sans-serif;margin-bottom:18px}.gk *{box-sizing:border-box}.gk .mu{color:' + Mu + '}' +
    '.gk-top{display:flex;flex-wrap:wrap;gap:14px 26px;align-items:center;margin-bottom:12px}.gk-face{width:42px;height:42px;border-radius:50%;background:radial-gradient(#fff,#c9d1dc);display:flex;gap:6px;align-items:center;justify-content:center}.gk-face b{width:5px;height:14px;background:#111;border-radius:3px}' +
    '.gk-top h1{margin:0;font-size:22px}.gk-top h1 span{color:' + Mu + ';font-weight:400}.gk-top small{display:block;color:' + Mu + ';font:11px ui-monospace,Menlo,monospace}.gk-st{display:flex;gap:20px;margin-left:auto;flex-wrap:wrap}.gk-st div{font-size:9px;letter-spacing:.12em;color:#59647a}.gk-st strong{display:block;font-size:20px;letter-spacing:0;color:#e6ebf2}' +
    '.gk-tk{display:flex;flex-wrap:wrap;gap:6px 26px;border:1px solid var(--b);border-radius:10px;background:var(--c);padding:8px 14px;margin-bottom:12px;font:12px ui-monospace,Menlo,monospace}.gk-tk i{font-style:normal}' +
    '.gk-g{display:grid;gap:12px;margin-bottom:12px;grid-template-columns:1fr 370px}@media(max-width:1000px){.gk-g{grid-template-columns:1fr}}.gk-col{display:grid;gap:12px;align-content:start;min-width:0}' +
    '.gk-p{background:var(--c);border:1px solid var(--b);border-radius:14px;padding:14px;min-width:0}.gk-h{display:flex;justify-content:space-between;font-size:12px;margin:0 0 10px;color:#e6ebf2;font-weight:600}.gk-h span{color:#59647a;font:400 10px ui-monospace,Menlo,monospace}' +
    '.gk-bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:8px}.gk-bar button,.gk-btn{background:#0a0e14;color:#8a96a8;border:1px solid var(--b);border-radius:8px;padding:5px 11px;font-size:12px;cursor:pointer}.gk-bar button.on,.gk-btn.on{color:#e6ebf2;border-color:' + B + '}.gk-bar span{margin-left:auto;font:11px ui-monospace,Menlo,monospace}' +
    '.gk-r{display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid #151d28;font-size:12px}.gk-r span{color:' + Mu + '}.gk-r b{font:12px ui-monospace,Menlo,monospace;text-align:right}' +
    '.gk-dec{padding:10px 12px;border-radius:10px;border:1px solid var(--b);background:#0a0e14;margin:10px 0;font-size:12px;line-height:1.5}.gk-dec h3{margin:0 0 4px;font-size:15px}' +
    '.gk-in{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px}.gk-in label{font-size:10px;color:' + Mu + ';display:block}.gk-in input,.gk-in select{width:100%;background:#0a0e14;color:#e6ebf2;border:1px solid var(--b);border-radius:8px;padding:7px;font:12px ui-monospace,Menlo,monospace}' +
    '.gk-tr{display:grid;grid-template-columns:1fr 1fr;gap:8px}.gk-tr button{border:0;border-radius:10px;padding:10px;font-weight:700;font-size:13px;color:#fff;cursor:pointer}.gk-tr small{display:block;font:11px ui-monospace,Menlo,monospace;font-weight:400}' +
    '.gk-t{width:100%;border-collapse:collapse;font:11px ui-monospace,Menlo,monospace}.gk-t th{color:#59647a;text-align:right;font-weight:400;padding:6px 8px;border-bottom:1px solid var(--b)}.gk-t td{text-align:right;padding:6px 8px;border-bottom:1px solid #131b26}.gk-t th:first-child,.gk-t td:first-child{text-align:left}.gk-tw{overflow-x:auto}' +
    '.gk-empty{color:#59647a;font:12px ui-monospace,Menlo,monospace;padding:16px 4px;text-align:center}.gk-sum{font:12px ui-monospace,Menlo,monospace;color:' + Mu + ';margin-bottom:8px;display:flex;flex-wrap:wrap;gap:4px 18px;align-items:center}.gk-sum b{color:#e6ebf2}';
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

  const row = (l, id) => '<div class="gk-r"><span>' + l + '</span><b id="' + id + '">—</b></div>';
  const sec = document.createElement('section'); sec.className = 'gk';
  sec.innerHTML = '<div class="gk-top"><div style="display:flex;gap:10px;align-items:center"><div class="gk-face"><b></b><b></b></div><div><h1>Quant Bot <span>Terminal</span></h1><small><b style="color:' + G + '">●</b> <span id="gkclk"></span> · akun virtual (paper) · desk v7</small></div></div>' +
    '<div class="gk-st"><div>BALANCE<strong id="sBal">—</strong></div><div>EQUITY<strong id="sEq">—</strong></div><div>FLOATING P/L<strong id="sFl">—</strong></div><div>OPEN<strong id="sOp">0</strong></div><div>WIN RATE<strong id="sWr">—</strong></div></div></div>' +
    '<div class="gk-tk" id="gktk"></div>' +
    '<div class="gk-g"><div class="gk-p" id="gkslot"><p class="gk-h">Chart <span>live Binance · realtime</span></p><div class="gk-bar" id="gkctl"></div></div>' +
    '<div class="gk-col"><div class="gk-p"><p class="gk-h">Bot otomatis <span>' + pretty(M.symbol) + ' ' + M.interval + ' · akun virtual</span></p><button class="gk-btn" id="botT" style="width:100%;padding:10px;font-weight:700"></button><button class="gk-btn" id="botSh" style="width:100%;margin-top:8px"></button><div class="gk-dec" id="botS" style="margin:10px 0 6px"></div><div id="botL" style="font:11px ui-monospace,Menlo,monospace;color:' + Mu + '"></div></div><div class="gk-p"><p class="gk-h">Analisa model bot <span id="anH"></span></p>' +
    row('Tren (harga &amp; EMA' + M.ema_fast + ' vs EMA' + M.ema_slow + ')', 'anT') + row('RSI(14) · BUY: naik &gt; ' + TH + ' · SELL: turun &lt; ' + (100 - TH), 'anR') + row('ATR(14) · candle tutup terakhir', 'anA') + row('Candle ' + '<i id="anIv"></i> ditutup dalam', 'anC') +
    '<div class="gk-dec" id="anD">Memuat data…</div>' + row('Entry (arah analisa)', 'anE') + row('Stop loss (' + M.atr_sl + ' × ATR)', 'anS') + row('Take profit (' + M.atr_tp + ' × ATR)', 'anP') + row('Lot (risiko ' + (RISK * 100) + '% ekuitas)', 'anL') + row('Risiko bila kena SL / R:R', 'anK') +
    '<div style="display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap"><button class="gk-btn" id="anF">Isi tiket dari analisa</button></div></div>' +
    '<div class="gk-p"><p class="gk-h">Order tiket <span>akun virtual · margin 1:1</span></p><div class="gk-in"><div><label>Simbol</label><select id="tkS">' + SYMS.map(s => '<option value="' + s + '">' + pretty(s) + ' (' + s + ')</option>').join('') + '</select></div><div><label>Volume (unit)</label><input id="tkV" type="number" step="0.0001" min="0" value="0.001"></div><div><label>Stop loss</label><input id="tkSL" type="number" step="any" placeholder="opsional"></div><div><label>Take profit</label><input id="tkTP" type="number" step="any" placeholder="opsional"></div></div>' +
    '<div class="gk-tr"><button id="tkSell" style="background:#c0392b">SELL<small id="tkBid">—</small></button><button id="tkBuy" style="background:#1e9e7c">BUY<small id="tkAsk">—</small></button></div><div class="gk-empty" id="tkMsg" style="padding:8px 0 0"></div></div>' +
    '<div class="gk-p"><p class="gk-h">Market watch <span>bid / ask realtime</span></p><div class="gk-tw"><table class="gk-t"><thead><tr><th>Simbol</th><th>Bid</th><th>Ask</th><th>Chg 24j</th></tr></thead><tbody id="mw"></tbody></table></div></div></div></div>' +
    '<div class="gk-p"><div class="gk-bar"><button class="on" data-t="pos">Trade</button><button data-t="hist">History</button><span id="trSum"></span></div><div class="gk-sum" id="accSum"></div><div class="gk-tw" id="trBody"></div></div>';
  const wrap = document.querySelector('.wrap'); wrap.prepend(sec);

  // chart lama (lightweight) dipindah ke panel; seluruh konten tiruan lain disembunyikan
  const oldCard = $('chart').closest('.card'), oh = oldCard.querySelector('h2'); if (oh) oh.style.display = 'none';
  oldCard.style.cssText = 'margin:0;border:0;background:none;padding:0'; $g('gkslot').appendChild(oldCard);
  [].slice.call(wrap.children).forEach(el => { if (el !== sec) el.style.display = 'none'; });
  try { clearLines(); cs.setMarkers([]); } catch (e) {}

  const ctl = $g('gkctl');
  ctl.innerHTML = SYMS.map(s => '<button data-s="' + s + '"' + (s === cur.s ? ' class="on"' : '') + '>' + pretty(s) + '</button>').join('') + '<i style="width:8px"></i>' + IVS.map(v => '<button data-i="' + v + '"' + (v === cur.iv ? ' class="on"' : '') + '>' + v + '</button>').join('') + '<span id="gklive" class="mu"></span>';
  $g('mw').innerHTML = SYMS.map(s => '<tr style="cursor:pointer" data-s="' + s + '"><td>' + pretty(s) + '</td><td id="mb_' + s + '">—</td><td id="ma_' + s + '">—</td><td id="mc_' + s + '">—</td></tr>').join('');
  $g('gktk').innerHTML = SYMS.map(s => '<span><b>' + pretty(s) + '</b> <i id="tk_' + s + '">—</i></span>').join('') + ['RSI', 'EMA' + M.ema_fast, 'EMA' + M.ema_slow, 'ATR'].map((n, i) => '<span><b>' + n + '</b> <i id="tkx' + i + '" class="mu">—</i></span>').join('') + '<span><b>KEPUTUSAN</b> <i id="tkD">—</i></span>';
  const say = (c, t) => { const e = $g('gklive'); if (e) e.innerHTML = '<span style="color:' + c + '">●</span> ' + t; };

  // ---------- feed: kline (chart) ----------
  async function klines(sym, iv) {
    let err;
    for (const h of ['https://data-api.binance.vision', 'https://api.binance.com']) {
      try { const r = await fetch(h + '/api/v3/klines?symbol=' + sym + '&interval=' + iv + '&limit=1000'); if (!r.ok) throw new Error(r.status);
        return (await r.json()).map(k => ({ time: Math.floor(k[0] / 1000), open: +k[1], high: +k[2], low: +k[3], close: +k[4] })); } catch (e) { err = e; }
    }
    throw err;
  }
  const setEma = (t, i) => { l1.update({ time: t, value: E.f[i] }); l2.update({ time: t, value: E.s[i] }); };
  function kconnect(my, i) {
    if (my !== gen) return; const s = cur.s, iv = cur.iv;
    try {
      ksock = new WebSocket(['wss://data-stream.binance.vision', 'wss://stream.binance.com:9443'][i % 2] + '/ws/' + s.toLowerCase() + '@kline_' + iv);
      ksock.onopen = () => say(G, 'LIVE · ' + pretty(s) + ' ' + iv);
      ksock.onmessage = e => {
        const x = JSON.parse(e.data).k, c = { time: Math.floor(x.t / 1000), open: +x.o, high: +x.h, low: +x.l, close: +x.c }, n = K.length;
        if (n && K[n - 1].time === c.time) K[n - 1] = c; else if (!n || c.time > K[n - 1].time) { K.push(c); if (K.length > 1500) K.shift(); }
        calc(); cs.update(c); setEma(c.time, K.length - 1);
      };
      ksock.onclose = () => { say(Y, 'reconnect…'); setTimeout(() => kconnect(my, i + 1), 3000); }; ksock.onerror = () => ksock.close();
    } catch (e) { say(R, 'offline'); }
  }
  async function load() {
    const my = ++gen; if (ksock) { ksock.onclose = null; try { ksock.close(); } catch (e) {} ksock = null; }
    say(Y, 'memuat ' + pretty(cur.s) + ' ' + cur.iv + '…'); $g('anIv').textContent = cur.iv;
    try {
      const k = await klines(cur.s, cur.iv); if (my !== gen) return;
      K = k; calc(); cs.setData(K);
      l1.setData(K.map((c, i) => ({ time: c.time, value: E.f[i] })).slice(M.ema_fast)); l2.setData(K.map((c, i) => ({ time: c.time, value: E.s[i] })).slice(M.ema_slow));
      chart.timeScale().setVisibleLogicalRange({ from: K.length - 160, to: K.length + 8 }); lsig = ''; kconnect(my, 0);
    } catch (e) { if (my === gen) say(R, 'offline: Binance tidak terjangkau dari jaringan ini'); console.error(e); }
  }
  // ---------- feed: bid/ask semua simbol ----------
  function qconnect(i) {
    try {
      const st = SYMS.map(s => s.toLowerCase()).map(s => s + '@bookTicker/' + s + '@miniTicker').join('/');
      const q = new WebSocket(['wss://data-stream.binance.vision', 'wss://stream.binance.com:9443'][i % 2] + '/stream?streams=' + st);
      q.onmessage = e => { const m = JSON.parse(e.data), d = m.data, s = d.s; Q[s] = Q[s] || {};
        if (m.stream.indexOf('bookTicker') > 0) { Q[s].bid = +d.b; Q[s].ask = +d.a; } else { Q[s].last = +d.c; Q[s].chg = +d.c / +d.o - 1; } };
      q.onclose = () => setTimeout(() => qconnect(i + 1), 3000); q.onerror = () => q.close();
    } catch (e) {}
  }

  // ---------- bot otomatis: memantau simbol & TF bawaan model, terpisah dari chart yang tampil ----------
  const bot = { K: [], E: null, an: null };
  function blog(t) { A.log.unshift({ t: Math.floor(Date.now() / 1000), m: t }); A.log = A.log.slice(0, 30); save(); }
  async function botLoad() {
    try { bot.K = await klines(M.symbol, M.interval); bot.E = indic(bot.K); botSock(0); } catch (e) { setTimeout(botLoad, 10000); }
  }
  function botSock(i) {
    try {
      const w = new WebSocket(['wss://data-stream.binance.vision', 'wss://stream.binance.com:9443'][i % 2] + '/ws/' + M.symbol.toLowerCase() + '@kline_' + M.interval);
      w.onmessage = e => {
        const x = JSON.parse(e.data).k, c = { time: Math.floor(x.t / 1000), open: +x.o, high: +x.h, low: +x.l, close: +x.c }, n = bot.K.length;
        if (n && bot.K[n - 1].time === c.time) bot.K[n - 1] = c; else if (!n || c.time > bot.K[n - 1].time) { bot.K.push(c); if (bot.K.length > 1500) bot.K.shift(); }
        bot.E = indic(bot.K);
      };
      w.onclose = () => setTimeout(() => botSock(i + 1), 3000); w.onerror = () => w.close();
    } catch (e) {}
  }
  let botTxt = '';
  function botUI(a) {
    const t = A.auto ? '🤖 AUTO-ENTRY: ON' : '🤖 AUTO-ENTRY: OFF'; const b = $g('botT');
    if (b.textContent !== t) { b.textContent = t; b.classList.toggle('on', A.auto); b.style.background = A.auto ? '#12362d' : ''; }
    const t2 = A.short ? '↕ ARAH: LONG + SHORT' : '↗ ARAH: LONG SAJA'; const b2 = $g('botSh'); if (b2.textContent !== t2) { b2.textContent = t2; b2.classList.toggle('on', A.short); }
    const nm = a && (a.dir > 0 ? 'BUY' : 'SELL'), sm = a && { SIGNAL: ['SINYAL ' + nm, a.dir > 0 ? G : R], SETUP: ['SETUP ' + nm, Y], WAIT: ['WAIT ' + nm, Y], NO: ['NO TRADE', Mu] }[a.state];
    set('botS', a ? 'Memantau <b>' + pretty(M.symbol) + ' ' + M.interval + '</b> · status <b style="color:' + sm[1] + '">' + sm[0] + '</b><br><span class="mu">tren ' + (a.trendL ? 'naik' : (a.trendS ? 'turun' : 'tidak jelas')) + ' · RSI ' + a.rsi.toFixed(1) + ' · candle tutup ' + Math.max(0, Math.floor(a.left / 60)) + ' mnt lagi</span><br>' + (A.auto ? 'Bot akan ' + (A.short ? 'BUY atau SELL' : 'BUY') + ' otomatis saat <b>SINYAL</b> muncul (halaman harus terbuka).' : 'Auto-entry mati. Klik tombol di atas untuk mengaktifkan.') : 'Memuat data bot…');
    const lg = A.log.slice(0, 5).map(l => '<div>' + hm(l.t) + ' · ' + l.m + '</div>').join('') || '<div>Belum ada aktivitas bot.</div>';
    if (lg !== botTxt) { botTxt = lg; set('botL', lg); }
  }

  // ---------- garis di chart ----------
  let lines = [], lsig = '';
  function drawLines() {
    const mine = A.pos.filter(p => p.sym === cur.s), lv = an && (an.state === 'SIGNAL' || an.state === 'SETUP') ? an : null;
    const sig = cur.s + '|' + mine.map(p => p.id + ':' + p.sl + ':' + p.tp).join(',') + '|' + (lv ? lv.state + Math.round(lv.sl) + Math.round(lv.tp) : '');
    if (sig === lsig) return; lsig = sig;
    lines.forEach(l => { try { cs.removePriceLine(l); } catch (e) {} }); lines = [];
    const add = (price, color, title, style) => { if (price) lines.push(cs.createPriceLine({ price, color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title })); };
    mine.forEach(p => { add(p.open, B, (p.dir > 0 ? 'BUY #' : 'SELL #') + p.id, 0); add(p.sl, R, 'SL #' + p.id, 2); add(p.tp, G, 'TP #' + p.id, 2); });
    if (lv) { add(lv.price, B, 'Entry analisa', 1); add(lv.sl, R, 'SL analisa', 1); add(lv.tp, G, 'TP analisa', 1); }
  }

  // ---------- render berkala ----------
  const set = (id, html, c) => { const e = $g(id); if (e) { e.innerHTML = html; if (c) e.style.color = c; } };
  let posSig = null;
  function render() {
    checkStops(); an = analyse();
    bot.an = bot.E ? analyseOf(bot.K, bot.E, M.symbol, M.interval) : null; const ba = bot.an;
    if (ba && A.auto && ba.state === 'SIGNAL') {
      const key = M.symbol + (ba.dir > 0 ? '' : 'S');
      if (A.sig[key] !== ba.sigTime) {
        A.sig[key] = ba.sigTime; const nm = ba.dir > 0 ? 'BUY' : 'SELL';
        if (ba.dir < 0 && !A.short) blog('Sinyal SELL terdeteksi, dilewati karena mode SHORT mati.');
        else if (A.pos.some(p => p.tag === 'Bot' && p.sym === M.symbol)) blog('Sinyal ' + nm + ' diabaikan: posisi bot masih terbuka.');
        else if (!(ba.lot > 0)) blog('Sinyal ' + nm + ' diabaikan: margin tidak cukup.');
        else { const err = openPos(M.symbol, ba.dir, +f6(ba.lot), ba.sl, ba.tp, 'Bot'); blog(err ? 'Gagal entry: ' + err : 'ENTRY ' + nm + ' ' + pretty(M.symbol) + ' @ ' + f2(ba.price) + ' · SL ' + f2(ba.sl) + ' · TP ' + f2(ba.tp)); }
        save(); posSig = null;
      }
    }
    botUI(ba);
    const fl = floating(), eq = A.bal + fl, free = eq - margin(), wins = A.hist.filter(h => h.profit > 0).length;
    set('sBal', f2(A.bal)); set('sEq', f2(eq)); set('sFl', sg(fl), col(fl)); set('sOp', A.pos.length); set('sWr', A.hist.length ? (wins / A.hist.length * 100).toFixed(0) + '%' : '—');
    SYMS.forEach(s => { const q = Q[s] || {}, b = bidOf(s), a = askOf(s); set('mb_' + s, b ? f2(b) : '—', R); set('ma_' + s, a ? f2(a) : '—', G); set('mc_' + s, q.chg == null ? '—' : spct(q.chg), col(q.chg || 0)); set('tk_' + s, b ? f2((b + a) / 2) : '—', B); });
    const ts = $g('tkS').value; set('tkBid', bidOf(ts) ? f2(bidOf(ts)) : '—'); set('tkAsk', askOf(ts) ? f2(askOf(ts)) : '—');
    if (an) {
      const dr = an.dir, bs = dr > 0 ? 'BUY' : 'SELL', lv = dr > 0 ? TH : 100 - TH, vb = dr > 0 ? 'naik melewati ' : 'turun melewati ', tw = dr > 0 ? 'naik' : 'turun';
      set('tkx0', an.rsi.toFixed(1), an.rsi > TH ? G : (an.rsi < 100 - TH ? R : Y)); set('tkx1', f2(an.f)); set('tkx2', f2(an.s)); set('tkx3', f2(an.atr));
      const sm = { SIGNAL: ['SINYAL ' + bs, dr > 0 ? G : R], SETUP: ['SETUP ' + bs, Y], WAIT: ['WAIT ' + bs, Y], NO: ['NO TRADE', Mu] }[an.state];
      set('tkD', sm[0], sm[1]); set('anH', pretty(cur.s) + ' · ' + cur.iv);
      const tr = an.trendL ? ['NAIK', G] : (an.trendS ? ['TURUN', R] : ['TIDAK JELAS', Y]);
      set('anT', tr[0] + ' · ' + f2(an.close) + ' / ' + f2(an.s), tr[1]);
      set('anR', an.rsi.toFixed(1), an.rsi > TH ? G : (an.rsi < 100 - TH ? R : Y)); set('anA', f2(an.atr) + ' (' + (an.atr / an.price * 100).toFixed(2) + '%)');
      const ls = Math.max(0, an.left), mm = Math.floor(ls / 60), ss = Math.floor(ls % 60), cd = (mm >= 60 ? Math.floor(mm / 60) + 'j ' + (mm % 60) + 'm ' : mm + 'm ') + ss + 's'; set('anC', cd);
      const slp = spct(an.sl / an.price - 1), tpp = spct(an.tp / an.price - 1); let txt;
      if (an.state === 'SIGNAL') txt = 'Sinyal ' + bs + ' dikonfirmasi pada candle yang baru tutup (tren ' + tw + ' + RSI ' + vb + lv + '). Entry di ' + (dr > 0 ? 'ask ' : 'bid ') + f2(an.price) + ' · SL ' + f2(an.sl) + ' (' + slp + ') · TP ' + f2(an.tp) + ' (' + tpp + '). Sinyal berlaku selama candle ini berjalan.';
      else if (an.state === 'SETUP') txt = 'Setup ' + bs + ' terbentuk di candle berjalan: RSI ' + an.rsi.toFixed(1) + ' sudah ' + (dr > 0 ? 'di atas ' : 'di bawah ') + lv + '. Konfirmasi saat candle tutup (' + cd + '). Batal bila RSI kembali ' + (dr > 0 ? 'di bawah ' : 'di atas ') + lv + '.';
      else if (an.state === 'WAIT') txt = an.above ? 'Tren ' + tw + ', tetapi RSI penutupan terakhir (' + an.rsiP.toFixed(1) + ') masih ' + (dr > 0 ? 'di atas ' : 'di bawah ') + lv + ', jadi candle ini belum bisa memicu sinyal (RSI live ' + an.rsi.toFixed(1) + '). Model menunggu RSI tutup ' + (dr > 0 ? '≤ ' : '≥ ') + lv + ', lalu ' + vb + lv + ' di candle berikutnya. Belum waktunya entry.' : 'Tren ' + tw + ', menunggu pemicu ' + bs + ': candle harus ditutup ' + (dr > 0 ? 'di atas' : 'di bawah') + ' ≈ ' + f2(an.trig) + ' (RSI sekarang ' + an.rsi.toFixed(1) + ' → perlu ' + vb + lv + '). Belum waktunya entry.';
      else txt = 'Tidak ada setup: tren tidak searah (harga ' + (an.close > an.s ? 'di atas' : 'di bawah') + ' EMA' + M.ema_slow + ', EMA' + M.ema_fast + ' ' + (an.f > an.s ? 'di atas' : 'di bawah') + ' EMA' + M.ema_slow + '). Model hanya trade saat harga dan EMA' + M.ema_fast + ' sama-sama di satu sisi EMA' + M.ema_slow + '.';
      set('anD', '<h3 style="color:' + sm[1] + '">' + sm[0] + '</h3>' + txt);
      const act = an.state === 'SIGNAL' || an.state === 'SETUP';
      set('anE', f2(an.price) + ' <span class="mu">' + (act ? bs : 'acuan ' + bs) + '</span>'); set('anS', f2(an.sl) + ' (' + slp + ')', R); set('anP', f2(an.tp) + ' (' + tpp + ')', G);
      set('anL', f6(an.lot) + ' ≈ ' + f2(an.lot * an.price) + ' USDT'); set('anK', '≈ ' + f2(an.lot * Math.abs(an.price - an.sl)) + ' USDT · 1 : ' + (M.atr_tp / M.atr_sl).toFixed(1));
    }

    drawLines();
    set('accSum', 'Balance: <b>' + f2(A.bal) + '</b> Equity: <b>' + f2(eq) + '</b> Margin: <b>' + f2(margin()) + '</b> Free margin: <b>' + f2(free) + '</b> <button class="gk-btn" id="accReset" style="margin-left:auto">Reset akun</button>');
    if (tab === 'pos') {
      const sg2 = A.pos.map(p => p.id + ':' + p.sl + ':' + p.tp).join(',');
      if (sg2 !== posSig) {
        posSig = sg2;
        set('trBody', A.pos.length ? '<table class="gk-t"><thead><tr><th>Order</th><th>Waktu</th><th>Tipe</th><th>Volume</th><th>Simbol</th><th>Harga buka</th><th>S/L</th><th>T/P</th><th>Sekarang</th><th>Profit</th><th></th></tr></thead><tbody>' + A.pos.map(p => '<tr><td>#' + p.id + (p.tag === 'Bot' ? ' 🤖' : '') + '</td><td>' + hm(p.t) + '</td><td style="color:' + (p.dir > 0 ? G : R) + '">' + (p.dir > 0 ? 'buy' : 'sell') + '</td><td>' + f6(p.vol) + '</td><td>' + pretty(p.sym) + '</td><td>' + f2(p.open) + '</td><td>' + (p.sl ? f2(p.sl) : '—') + '</td><td>' + (p.tp ? f2(p.tp) : '—') + '</td><td id="pc' + p.id + '">—</td><td id="pp' + p.id + '">—</td><td><button class="gk-btn" data-close="' + p.id + '">✕</button></td></tr>').join('') + '</tbody></table>' : '<div class="gk-empty">Belum ada posisi terbuka. Isi tiket lalu tekan BUY / SELL, atau aktifkan auto-entry.</div>');
      }
      A.pos.forEach(p => { const c = pxClose(p), pr = c ? p.dir * (c - p.open) * p.vol : 0; set('pc' + p.id, c ? f2(c) : '—'); set('pp' + p.id, c ? sg(pr) : '—', col(pr)); });
      set('trSum', A.pos.length + ' posisi · ' + sg(fl) + ' USDT');
    } else {
      const tot = A.hist.reduce((a, h) => a + h.profit, 0);
      set('trBody', A.hist.length ? '<table class="gk-t"><thead><tr><th>Order</th><th>Buka</th><th>Tutup</th><th>Tipe</th><th>Volume</th><th>Simbol</th><th>Harga buka</th><th>Harga tutup</th><th>Alasan</th><th>Profit</th></tr></thead><tbody>' + A.hist.map(h => '<tr><td>#' + h.id + (h.tag === 'Bot' ? ' 🤖' : '') + '</td><td>' + hm(h.t) + '</td><td>' + hm(h.t1) + '</td><td style="color:' + (h.dir > 0 ? G : R) + '">' + (h.dir > 0 ? 'buy' : 'sell') + '</td><td>' + f6(h.vol) + '</td><td>' + pretty(h.sym) + '</td><td>' + f2(h.open) + '</td><td>' + f2(h.close) + '</td><td>' + h.why + '</td><td style="color:' + col(h.profit) + '">' + sg(h.profit) + '</td></tr>').join('') + '</tbody></table>' : '<div class="gk-empty">Belum ada riwayat trade.</div>');
      set('trSum', A.hist.length + ' trade · total ' + sg(tot) + ' USDT');
    }
  }

  // ---------- interaksi ----------
  const msg = (t, c) => { const e = $g('tkMsg'); e.textContent = t; e.style.color = c || Mu; };
  function order(dir) {
    const err = openPos($g('tkS').value, dir, parseFloat($g('tkV').value), parseFloat($g('tkSL').value) || 0, parseFloat($g('tkTP').value) || 0, 'Manual');
    if (err) msg(err, R); else { msg((dir > 0 ? 'BUY' : 'SELL') + ' dieksekusi (akun virtual).', G); posSig = null; render(); }
  }
  $g('tkBuy').onclick = () => order(1); $g('tkSell').onclick = () => order(-1);
  $g('anF').onclick = () => { if (!an) return; $g('tkS').value = cur.s; $g('tkV').value = f6(an.lot); $g('tkSL').value = an.sl.toFixed(2); $g('tkTP').value = an.tp.toFixed(2); msg('Tiket terisi dari analisa. Tekan BUY untuk entry.', B); };
  $g('botSh').onclick = () => { A.short = !A.short; blog(A.short ? 'Mode SHORT (SELL) diaktifkan.' : 'Mode SHORT dimatikan: bot hanya BUY.'); render(); };
  $g('botT').onclick = () => { A.auto = !A.auto; blog(A.auto ? 'Auto-entry diaktifkan.' : 'Auto-entry dimatikan.'); render(); };
  ctl.onclick = e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.s) { cur.s = b.dataset.s; $g('tkS').value = cur.s; } if (b.dataset.i) cur.iv = b.dataset.i;
    ctl.querySelectorAll('button').forEach(x => x.classList.toggle('on', x.dataset.s === cur.s || x.dataset.i === cur.iv)); load();
  };
  $g('mw').onclick = e => { const r = e.target.closest('tr'); if (r) { cur.s = r.dataset.s; $g('tkS').value = cur.s; ctl.querySelectorAll('button').forEach(x => x.classList.toggle('on', x.dataset.s === cur.s || x.dataset.i === cur.iv)); load(); } };
  sec.addEventListener('click', e => {
    const t = e.target.closest('[data-t]'); if (t) { tab = t.dataset.t; sec.querySelectorAll('[data-t]').forEach(x => x.classList.toggle('on', x === t)); posSig = null; render(); }
    const c = e.target.closest('[data-close]'); if (c) { const p = A.pos.filter(x => x.id === +c.dataset.close)[0]; if (p) { const px = pxClose(p); if (px) closePos(p, px, 'Manual'); posSig = null; render(); } }
    if (e.target.id === 'accReset' && confirm('Reset akun virtual ke saldo awal? Semua posisi dan riwayat dihapus.')) { A = { bal: M.start_equity, pos: [], hist: [], seq: 1, auto: false, sig: {}, log: [], short: false }; save(); posSig = null; render(); }
  });
  $g('tkS').onchange = () => render();

  load(); qconnect(0); botLoad(); render(); setInterval(render, 300);
  (function tick() { $g('gkclk').textContent = new Date().toISOString().slice(11, 19) + ' UTC'; setTimeout(tick, 1000); })();
})();
