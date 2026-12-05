/* grok.js - layout "Night Desk" (gaya Grok Bot) untuk dashboard. Hanya membaca data (D, M, S, m); tidak ada order. */
(async function () {
  'use strict';
  let L = null;   // buku besar paper-trade live, ditulis post_build.py tiap jam
  try { const r = await fetch('live_trades.json?t=' + Date.now(), { cache: 'no-store' }); if (r.ok) L = await r.json(); } catch (e) {}
  L = L || {}; L.closed = L.closed || [];
  const esc = s => String(s == null ? '' : s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
  const trades = L.closed, N = trades.length; let run = M.start_equity; const eq = [[0, run]]; trades.forEach(t => { run += t.pnl; eq.push([t.t1, run]); });
  const bal = run, nW = trades.filter(t => t.pnl > 0).length, nL = N - nW, tr = bal / M.start_equity - 1;
  const usd = x => '$' + num(x), G = '#26d0a0', R = '#ff5d6c', Y = '#f0b429', B = '#4da3ff', Mu = '#7d8aa0';
  const col = { ok: G, wait: Y, bad: R, idle: '#4b5565' };
  const dec = S.signal ? 'ENTER' : (!S.uptrend ? 'SKIP' : 'WAIT'), decC = S.signal ? G : (!S.uptrend ? R : Y);

  const A = [
    { n: 'SCANNER', ic: '◎', c: '#ff9f43', st: 'ok', tag: 'SCAN', l: 'close ' + num(S.close) },
    { n: 'TREND', ic: '▲', c: '#ff5d6c', st: S.uptrend ? 'ok' : 'bad', tag: S.uptrend ? 'PASS' : 'BLOCK', l: S.uptrend ? 'tren naik' : 'tren tidak naik' },
    { n: 'RSI', ic: '◆', c: B, st: S.signal ? 'ok' : (S.uptrend ? 'wait' : 'idle'), tag: S.signal ? 'FIRE' : (S.uptrend ? 'WAIT' : 'IDLE'), l: 'RSI ' + S.rsi.toFixed(1) + ' / ' + M.rsi_entry },
    { n: 'SIZER', ic: '⬢', c: '#a78bfa', st: 'ok', tag: 'SIZE', l: S.qty.toFixed(6) + ' · ' + num(S.risk_usdt, 0) + ' USDT risk' },
    { n: 'EXECUTOR', ic: '▣', c: G, st: L.open || S.signal ? 'ok' : 'idle', tag: L.open ? 'OPEN' : 'PAPER', l: L.open ? 'LONG @ ' + num(L.open.entry) : 'simulasi, tanpa order' },
    { n: 'LOGGER', ic: '✎', c: Y, st: 'ok', tag: 'WRITE', l: 'baris #' + (trades.length * 2 + 1) }
  ];
  const ag = a => '<div class="gk-a"><span class="gk-ic" style="background:' + a.c + '">' + a.ic + '</span><div><b>' + a.n + '</b><small style="color:' + col[a.st] + '">' + esc(a.l) + '</small></div><i style="background:' + col[a.st] + '">' + a.tag + '</i></div>';

  // equity area chart
  let svg = '';
  if (eq.length > 2) {
    const k = Math.max(1, Math.floor(eq.length / 200)), p = eq.filter((_, i) => i % k === 0 || i === eq.length - 1), v = p.map(x => x[1]);
    const lo = Math.min(...v), hi = Math.max(...v), W = 600, H = 150;
    const xy = p.map((x, i) => (i / (p.length - 1) * W).toFixed(1) + ',' + (H - 8 - (x[1] - lo) / ((hi - lo) || 1) * (H - 24)).toFixed(1));
    svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" class="gk-svg"><defs><linearGradient id="gkg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="' + B + '" stop-opacity=".5"/><stop offset="1" stop-color="' + B + '" stop-opacity="0"/></linearGradient></defs>' +
      '<polygon points="0,' + H + ' ' + xy.join(' ') + ' ' + W + ',' + H + '" fill="url(#gkg)"/><polyline points="' + xy.join(' ') + '" fill="none" stroke="' + B + '" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>';
  }
  if (!svg) svg = '<div class="gk-empty">Menunggu entry pertama. Kurva ini terisi otomatis dari trade bot.</div>';
  // realized P&L bars
  const last = trades.slice(-40), mx = Math.max(0.001, ...last.map(t => Math.abs(t.ret)));
  const bw = 100 / Math.max(1, last.length);
  const bars = !last.length ? '<div class="gk-empty">Belum ada trade yang ditutup.</div>' : '<svg viewBox="0 0 100 60" preserveAspectRatio="none" class="gk-svg" style="height:120px"><line x1="0" x2="100" y1="30" y2="30" stroke="#263040" stroke-width=".4"/>' +
    last.map((t, i) => { const h = Math.abs(t.ret) / mx * 28; return '<rect x="' + (i * bw + bw * .15).toFixed(2) + '" y="' + (t.ret >= 0 ? 30 - h : 30).toFixed(2) + '" width="' + (bw * .7).toFixed(2) + '" height="' + h.toFixed(2) + '" fill="' + (t.ret >= 0 ? G : R) + '"/>'; }).join('') + '</svg>';
  // exit reasons
  const rc = {}; trades.forEach(t => rc[t.reason] = (rc[t.reason] || 0) + 1);
  const rs = Object.entries(rc).sort((a, b) => b[1] - a[1]).slice(0, 5), rmax = rs.length ? rs[0][1] : 1;
  const reasons = rs.map(([r, c]) => '<div class="gk-hb"><span>' + esc(r) + '</span><s><u style="width:' + (c / rmax * 100) + '%;background:' + (/stop|sl/i.test(r) ? R : G) + '"></u></s><b>' + c + '</b></div>').join('') || '<small class="mu">belum ada trade</small>';
  // executions log
  const ev = []; trades.forEach(t => { ev.push({ t: t.t0, k: 'BUY', p: t.entry, r: 'EMA naik · RSI > ' + M.rsi_entry }); ev.push({ t: t.t1, k: 'SELL', p: t.exit, r: t.reason, v: t.ret }); });
  ev.sort((a, b) => b.t - a.t);
  const opRow = L.open ? '<div class="gk-ex"><span>' + fdt(L.open.t0).slice(5) + '</span><em style="color:' + B + '">OPEN</em><b>' + num(L.open.entry) + '</b><span class="r gkpnl" style="color:' + Mu + '">SL ' + num(L.open.sl) + ' · TP ' + num(L.open.tp) + '</span></div>' : '';
  const exe = '<div class="gk-ex gk-now"><span>NOW</span><em style="color:' + decC + '">' + dec + '</em><b>' + num(S.close) + '</b><span class="r">' + esc(S.status) + '</span></div>' + opRow + (ev.length || L.open ? '' : '<div class="gk-empty">Belum ada eksekusi. Terisi otomatis saat bot entry.</div>') + ev.slice(0, 7).map(e =>
    '<div class="gk-ex"><span>' + fdt(e.t).slice(5) + '</span><em style="color:' + (e.k === 'BUY' ? B : (e.v >= 0 ? G : R)) + '">' + e.k + '</em><b>' + num(e.p) + '</b><span class="r" style="color:' + (e.v == null ? Mu : e.v >= 0 ? G : R) + '">' + (e.v == null ? '' : spct(e.v)) + '</span></div>').join('');
  // checks table
  const chk = [['Harga > EMA' + M.ema_slow, num(S.close) + ' / ' + num(S.ema_slow), S.close > S.ema_slow], ['EMA' + M.ema_fast + ' > EMA' + M.ema_slow, num(S.ema_fast) + ' / ' + num(S.ema_slow), S.ema_fast > S.ema_slow],
    ['RSI naik > ' + M.rsi_entry, S.rsi.toFixed(1), !!S.signal], ['Volatilitas ATR', num(S.atr) + ' (' + (S.atr / S.close * 100).toFixed(2) + '%)', true], ['Rasio R:R', '1 : ' + S.rr, true]]
    .map(c => '<div class="gk-ck"><span>' + c[0] + '</span><b>' + c[1] + '</b><i style="color:' + (c[2] ? G : Y) + '">' + (c[2] ? 'pass' : 'watch') + '</i></div>').join('');
  const kv = (a, b, c) => '<div class="gk-kv"><span>' + a + '</span><b style="color:' + (c || 'inherit') + '">' + b + '</b></div>';
  const mets = kv('Total return', spct(m.total_return), m.total_return >= 0 ? G : R) + kv('Buy &amp; hold', spct(m.buy_hold)) + kv('Win rate', (m.win_rate * 100).toFixed(1) + '%') + kv('Profit factor', m.profit_factor.toFixed(2)) +
    kv('Sharpe', m.sharpe.toFixed(2)) + kv('Max drawdown', spct(m.max_drawdown), R) + kv('Rata2 / trade', spct(m.avg_trade)) + kv('Waktu di pasar', (m.exposure * 100).toFixed(1) + '%');
  const plan = kv('Entry', num(S.plan_entry)) + kv('Stop loss', num(S.plan_sl) + ' (' + spct(S.plan_sl / S.plan_entry - 1) + ')', R) + kv('Take profit', num(S.plan_tp) + ' (' + spct(S.plan_tp / S.plan_entry - 1) + ')', G) + kv('Ukuran', S.qty.toFixed(6) + ' ≈ ' + num(S.notional) + ' USDT') + kv('Risiko bila SL', '≈ ' + num(S.risk_usdt) + ' USDT');
  const tk = [['BTCUSDT', num(S.close), B], ['RSI', S.rsi.toFixed(1), S.rsi > M.rsi_entry ? G : Y], ['EMA' + M.ema_fast, num(S.ema_fast), Mu], ['EMA' + M.ema_slow, num(S.ema_slow), Mu], ['ATR', num(S.atr), Mu], ['TREN', S.uptrend ? 'NAIK' : 'TIDAK NAIK', S.uptrend ? G : R], ['KEPUTUSAN', dec, decC]]
    .map(x => '<span><b>' + x[0] + '</b> <i' + (x[0] === 'BTCUSDT' ? ' class="gkpx"' : '') + ' style="color:' + x[2] + '">' + x[1] + '</i></span>').join('');

  const css = 'body{background:#07090d}.gk{--b:#1b2430;--c:#0d1219;font-family:system-ui,sans-serif;margin-bottom:18px}.gk *{box-sizing:border-box}.gk .mu{color:' + Mu + '}' +
    '.gk-top{display:flex;flex-wrap:wrap;gap:14px 28px;align-items:center;margin-bottom:12px}.gk-logo{display:flex;gap:10px;align-items:center}.gk-face{width:42px;height:42px;border-radius:50%;background:radial-gradient(#fff,#c9d1dc);display:flex;gap:6px;align-items:center;justify-content:center}.gk-face b{width:5px;height:14px;background:#111;border-radius:3px}' +
    '.gk-top h1{margin:0;font-size:22px}.gk-top h1 span{color:' + Mu + ';font-weight:400}.gk-top small{display:block;color:' + Mu + ';font:11px ui-monospace,Menlo,monospace}.gk-top small b{color:' + G + '}' +
    '.gk-st{display:flex;gap:22px;margin-left:auto;flex-wrap:wrap}.gk-st div{font-size:9px;letter-spacing:.12em;color:#59647a}.gk-st strong{display:block;font-size:22px;letter-spacing:0;color:#e6ebf2}' +
    '.gk-tk{overflow:hidden;white-space:nowrap;border:1px solid var(--b);border-radius:10px;background:var(--c);padding:8px 0;margin-bottom:12px;font:12px ui-monospace,Menlo,monospace}.gk-tk div{display:inline-block;padding-left:100%;animation:gkm 40s linear infinite}.gk-tk span{margin-right:36px}.gk-tk i{font-style:normal}@keyframes gkm{to{transform:translateX(-100%)}}' +
    '.gk-g{display:grid;gap:12px;margin-bottom:12px}.g1{grid-template-columns:1.15fr 1fr}.g2{grid-template-columns:2fr 1fr}.g3{grid-template-columns:1fr 1fr}.g4{grid-template-columns:1.2fr 1fr 1fr}@media(max-width:900px){.g1,.g2,.g3,.g4{grid-template-columns:1fr}}' +
    '.gk-p{background:var(--c);border:1px solid var(--b);border-radius:14px;padding:14px;min-width:0}.gk-h{display:flex;justify-content:space-between;font-size:12px;margin:0 0 10px;color:#e6ebf2;font-weight:600}.gk-h span{color:#59647a;font:400 10px ui-monospace,Menlo,monospace}' +
    '.gk-ags{display:grid;grid-template-columns:1fr 70px 1fr;gap:8px;align-items:center}@media(max-width:600px){.gk-ags{grid-template-columns:1fr 1fr}.gk-orb{display:none}}.gk-col{display:grid;gap:8px}' +
    '.gk-a{display:flex;gap:8px;align-items:center;padding:7px 8px;border:1px solid var(--b);border-radius:10px;background:#0a0e14}.gk-ic{width:28px;height:28px;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#fff;font-size:13px;flex:none}.gk-a div{min-width:0;flex:1}.gk-a b{font-size:11px}.gk-a small{display:block;font:10px ui-monospace,Menlo,monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.gk-a i{font-style:normal;font-size:8px;font-weight:700;color:#071014;padding:2px 5px;border-radius:4px}' +
    '.gk-orb{width:64px;height:64px;border-radius:50%;background:radial-gradient(#fff,#bcc6d4);display:flex;gap:7px;align-items:center;justify-content:center;box-shadow:0 0 0 6px #121a25,0 0 30px #4da3ff33}.gk-orb b{width:6px;height:18px;background:#111;border-radius:3px}' +
    '.gk-bal{font-size:44px;font-weight:700;letter-spacing:-1px;line-height:1.05}.gk-sub{font:12px ui-monospace,Menlo,monospace;color:' + Mu + ';margin:4px 0 8px}.gk-svg{width:100%;height:150px;display:block}' +
    '.gk-kv,.gk-ck{display:flex;justify-content:space-between;gap:8px;padding:7px 0;border-bottom:1px solid #151d28;font-size:12px}.gk-kv span,.gk-ck span{color:' + Mu + '}.gk-ck b{font:11px ui-monospace,Menlo,monospace;margin-left:auto}.gk-ck i{font-style:normal;width:46px;text-align:right;font-size:11px}' +
    '.gk-ex{display:grid;grid-template-columns:70px 44px 1fr auto;gap:8px;font:11px ui-monospace,Menlo,monospace;padding:6px 4px;border-radius:6px}.gk-ex span{color:#59647a}.gk-ex em{font-style:normal;font-weight:700}.gk-ex .r{text-align:right;max-width:140px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.gk-now{background:#141c27}' +
    '.gk-hb{display:grid;grid-template-columns:90px 1fr 24px;gap:8px;align-items:center;font-size:11px;margin:9px 0}.gk-hb span{color:' + Mu + ';overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.gk-hb s{height:8px;background:#151d28;border-radius:4px;overflow:hidden}.gk-hb u{display:block;height:100%}' +
    '.gk-empty{color:#59647a;font:12px ui-monospace,Menlo,monospace;padding:18px 4px;text-align:center}.gk-strip{display:flex;flex-wrap:wrap;gap:6px 18px;padding:8px 12px;margin-bottom:10px;border-radius:8px;background:#0a0e14;border:1px solid var(--b);font-size:12px}.gk-strip b{margin-left:4px}.gk-tabs{display:flex;gap:6px;align-items:center;margin-bottom:8px}.gk-tabs button{background:#0a0e14;color:#8a96a8;border:1px solid var(--b);border-radius:8px;padding:5px 12px;font-size:12px;cursor:pointer}.gk-tabs button.on{color:#e6ebf2;border-color:#4da3ff}.gk-tabs span{margin-left:auto;font:11px ui-monospace,Menlo,monospace}';
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

  const sec = document.createElement('section'); sec.className = 'gk';
  sec.innerHTML = '<div class="gk-top"><div class="gk-logo"><div class="gk-face"><b></b><b></b></div><div><h1>Quant Bot <span>Night Desk</span></h1><small><b>●</b> <span id="gkclk"></span> · ' + esc(M.symbol) + ' · ' + esc(M.interval) + (M.demo ? ' · DATA TIRUAN' : ' · simulasi') + ' · desk v4</small></div></div>' +
    '<div class="gk-st"><div>TOTAL RETURN<strong style="color:' + (tr >= 0 ? G : R) + '">' + spct(tr) + '</strong></div><div>TRADES<strong>' + N + '</strong></div><div>WIN RATE<strong>' + (N ? (nW / N * 100).toFixed(0) + '%' : '—') + '</strong></div><div>OPEN<strong>' + (L.open ? 1 : 0) + '</strong></div><div>CANDLES<strong>' + num((D.candles || []).length, 0) + '</strong></div></div></div>' +
    '<div class="gk-tk"><div>' + tk + tk + '</div></div>' +
    '<div class="gk-g g1"><div class="gk-p"><p class="gk-h">Agents <span>' + A.length + ' agents · keputusan sekarang: <b style="color:' + decC + '">' + dec + '</b></span></p><div class="gk-ags"><div class="gk-col">' + A.slice(0, 3).map(ag).join('') + '</div><div class="gk-orb"><b></b><b></b></div><div class="gk-col">' + A.slice(3).map(ag).join('') + '</div></div></div>' +
    '<div class="gk-p"><p class="gk-h">Balance <span>start ' + usd(M.start_equity) + ' · paper live</span></p><div class="gk-bal">' + usd(bal) + '</div><div class="gk-sub">' + (bal / M.start_equity).toFixed(2) + 'x · ' + N + ' trades · ' + nW + 'W/' + nL + 'L · ' + (L.open ? '1' : '0') + ' open</div>' + svg + '</div></div>' +
    '<div class="gk-g g2"><div class="gk-p gk-slot" id="gkslot"><p class="gk-h">Chart <span>live Binance · realtime</span></p></div><div class="gk-p"><p class="gk-h">Metrics <span>backtest historis</span></p>' + mets + '</div></div>' +
    '<div class="gk-g g3"><div class="gk-p"><p class="gk-h">Scanner <span>' + S.status_kind + '</span></p>' + chk + '</div><div class="gk-p"><p class="gk-h">Rencana entry <span>' + (S.signal ? 'sinyal aktif' : 'simulasi bila entry sekarang') + '</span></p>' + plan + '</div></div>' +
    '<div class="gk-g g4"><div class="gk-p"><p class="gk-h">Executions <span>' + trades.length * 2 + ' fills</span></p>' + exe + '</div><div class="gk-p"><p class="gk-h">Realized P&amp;L <span>40 trade terakhir</span></p>' + bars + '</div><div class="gk-p"><p class="gk-h">Exit reasons <span>semua trade</span></p>' + reasons + '</div></div>';
  document.querySelector('.wrap').prepend(sec);

  // ---- panel Chart: tab "Live Binance" (default, tanpa iframe) dan "TradingView" (widget) ----
  const slot = $('gkslot'), lv = L.open || { entry: S.plan_entry, sl: S.plan_sl, tp: S.plan_tp };
  const bar = document.createElement('div'); bar.className = 'gk-tabs';
  bar.innerHTML = '<button class="on" data-p="a">Live Binance</button><button data-p="b">TradingView</button><span id="gklive" class="mu"></span>';
  const strip = document.createElement('div'); strip.className = 'gk-strip';
  strip.innerHTML = '<span class="mu">' + (L.open ? 'POSISI OPEN' : (S.signal ? 'RENCANA ENTRY' : 'SIMULASI ENTRY')) + '</span><span>Entry<b>' + num(lv.entry) + '</b></span><span>SL<b style="color:' + R + '">' + num(lv.sl) + ' (' + spct(lv.sl / lv.entry - 1) + ')</b></span><span>TP<b style="color:' + G + '">' + num(lv.tp) + ' (' + spct(lv.tp / lv.entry - 1) + ')</b></span>';
  const oldCard = $('chart').closest('.card'), oh = oldCard.querySelector('h2');
  if (oh) oh.style.display = 'none';
  oldCard.style.cssText = 'margin:0;border:0;background:none;padding:0';
  const paneB = document.createElement('div'); paneB.style.cssText = 'display:none;position:relative;height:520px;overflow:hidden';
  const ctl = document.createElement('div'); ctl.className = 'gk-tabs'; slot.appendChild(bar); slot.appendChild(ctl); slot.appendChild(strip); slot.appendChild(oldCard); slot.appendChild(paneB);
  let tvOn = false;
  function mountTV() {
    const inner = document.createElement('div'); inner.className = 'tradingview-widget-container__widget'; inner.style.cssText = 'width:100%;height:100%';
    const holder = document.createElement('div'); holder.className = 'tradingview-widget-container'; holder.style.cssText = 'width:100%;height:100%'; holder.appendChild(inner);
    const sc = document.createElement('script'); sc.async = true; sc.src = 'https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js';
    sc.onerror = () => { inner.innerHTML = '<div class="gk-empty">Widget TradingView gagal dimuat. Pakai tab "Live Binance".</div>'; };
    sc.text = JSON.stringify({ autosize: true, symbol: 'BINANCE:' + M.symbol, interval: ({ '1m': '1', '5m': '5', '15m': '15', '30m': '30', '1h': '60', '4h': '240', '1d': 'D' })[M.interval] || '60', timezone: 'Asia/Jakarta', theme: 'dark', style: '1', locale: 'id', backgroundColor: '#0d1219', gridColor: '#151d28', allow_symbol_change: false, calendar: false, support_host: 'https://www.tradingview.com', studies: ['MAExp@tv-basicstudies', 'RSI@tv-basicstudies'] });
    holder.appendChild(sc); paneB.appendChild(holder);
    paneB.insertAdjacentHTML('beforeend', '<div class="gk-empty" style="position:absolute;inset:auto 0 0 0;pointer-events:none;z-index:-1">Jika area ini abu-abu/kosong, widget TradingView diblokir browser/ad-blocker. Pakai tab "Live Binance".</div>');
  }
  bar.onclick = e => {
    const b = e.target.closest('button'); if (!b) return;
    bar.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
    const a = b.dataset.p === 'a'; ctl.style.display = a ? 'flex' : 'none'; oldCard.style.display = a ? '' : 'none'; paneB.style.display = a ? 'none' : 'block';
    if (!a && !tvOn) { tvOn = true; mountTV(); }
    if (a) { try { chart.applyOptions({ width: $('chart').clientWidth }); } catch (x) {} }
  };

  // ---- feed live Binance: pilih simbol (BTC / XAU) dan timeframe ----
  const SYMS = [['BTC', M.symbol], ['XAU', 'PAXGUSDT']], IVS = ['1m', '5m', '15m', '1h', '4h', '1d'];
  if (IVS.indexOf(M.interval) < 0) IVS.push(M.interval);
  let cur = { s: M.symbol, iv: M.interval }, gen = 0, sock = null;
  ctl.innerHTML = SYMS.map(x => '<button data-s="' + x[1] + '"' + (x[1] === cur.s ? ' class="on"' : '') + '>' + x[0] + '</button>').join('') + '<i style="width:10px"></i>' +
    IVS.map(v => '<button data-i="' + v + '"' + (v === cur.iv ? ' class="on"' : '') + '>' + v + '</button>').join('') + '<span id="gkpx2" class="mu"></span>';
  const aF = 2 / (M.ema_fast + 1), aS = 2 / (M.ema_slow + 1);
  let curT = null, pF = null, pS = null, lF = null, lS = null;
  const ap = c => { if (c.time !== curT) { pF = lF; pS = lS; curT = c.time; } lF = pF == null ? c.close : pF + aF * (c.close - pF); lS = pS == null ? c.close : pS + aS * (c.close - pS); return [lF, lS]; };
  const say = (c, t) => { const e = $('gklive'); if (e) e.innerHTML = '<span style="color:' + c + '">●</span> ' + t; };
  async function klines(sym, iv) {
    let err;
    for (const h of ['https://data-api.binance.vision', 'https://api.binance.com']) {
      try {
        const r = await fetch(h + '/api/v3/klines?symbol=' + sym + '&interval=' + iv + '&limit=1000');
        if (!r.ok) throw new Error(r.status);
        return (await r.json()).map(k => ({ time: Math.floor(k[0] / 1000), open: +k[1], high: +k[2], low: +k[3], close: +k[4] }));
      } catch (e) { err = e; }
    }
    throw err;
  }
  function connect(my, i) {
    if (my !== gen) return;
    const s = cur.s, iv = cur.iv;
    try {
      sock = new WebSocket(['wss://data-stream.binance.vision', 'wss://stream.binance.com:9443'][i % 2] + '/ws/' + s.toLowerCase() + '@kline_' + iv);
      sock.onopen = () => say(G, 'LIVE · ' + s + ' ' + iv + (M.demo ? ' · backtest masih demo' : ''));
      sock.onmessage = e => {
        const x = JSON.parse(e.data).k, c = { time: Math.floor(x.t / 1000), open: +x.o, high: +x.h, low: +x.l, close: +x.c };
        cs.update(c); const v = ap(c); l1.update({ time: c.time, value: v[0] }); l2.update({ time: c.time, value: v[1] });
        const p2 = $('gkpx2'); if (p2) p2.textContent = num(c.close);
        if (s === M.symbol) {
          document.querySelectorAll('.gkpx').forEach(el => el.textContent = num(c.close));
          const u = document.querySelector('.gkpnl'); if (u && L.open) { const r = c.close / L.open.entry - 1; u.textContent = 'floating ' + spct(r); u.style.color = r >= 0 ? G : R; }
        }
      };
      sock.onclose = () => { say(Y, 'reconnect…'); setTimeout(() => connect(my, i + 1), 3000); };
      sock.onerror = () => sock.close();
    } catch (e) { say(R, 'offline'); }
  }
  async function load() {
    const my = ++gen;
    if (sock) { sock.onclose = null; try { sock.close(); } catch (e) {} sock = null; }
    say(Y, 'memuat ' + cur.s + ' ' + cur.iv + '…');
    try {
      const k = await klines(cur.s, cur.iv); if (my !== gen) return;
      curT = pF = pS = lF = lS = null;
      const f = [], s2 = []; k.forEach(c => { const v = ap(c); f.push({ time: c.time, value: v[0] }); s2.push({ time: c.time, value: v[1] }); });
      cs.setData(k); l1.setData(f.slice(M.ema_fast)); l2.setData(s2.slice(M.ema_slow));
      clearLines(); cs.setMarkers([]);
      if (cur.s === M.symbol && cur.iv === M.interval && !M.demo) {   // tampilkan lagi marker & level bot
        try { if (typeof mk !== 'undefined') cs.setMarkers(mk.filter(x => x.time >= k[0].time)); drawLevels(S.plan_entry, S.plan_sl, S.plan_tp, '(rencana)'); } catch (e) {}
      }
      strip.style.display = cur.s === M.symbol ? '' : 'none';
      chart.timeScale().setVisibleLogicalRange({ from: k.length - 160, to: k.length + 8 });
      connect(my, 0);
    } catch (e) { if (my === gen) say(R, 'offline: Binance tidak terjangkau dari jaringan ini'); console.error(e); }
  }
  ctl.onclick = e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.s) cur.s = b.dataset.s; if (b.dataset.i) cur.iv = b.dataset.i;
    ctl.querySelectorAll('button').forEach(x => x.classList.toggle('on', x.dataset.s === cur.s || x.dataset.i === cur.iv));
    load();
  };
  load();
  const clk = $('gkclk');
  (function tick() { clk.textContent = new Date().toISOString().slice(11, 19) + ' UTC'; setTimeout(tick, 1000); })();
})();
