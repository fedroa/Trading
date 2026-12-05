"""post_build.py - dijalankan SETELAH `python main.py dashboard --wf`.
1) Memastikan docs/index.html memuat <script src="desk.js"> (main.py membuat ulang file itu tiap jam).
2) Memperbarui docs/live_trades.json: buku besar PAPER-TRADE ke depan (forward test).
   Entry baru hanya dicatat saat bot benar-benar memberi sinyal (S.signal); exit dicek dari candle
   berikutnya (SL lebih dulu bila SL & TP kena di candle yang sama). Tidak mencatat saat data demo.
   Tidak ada order sungguhan - hanya pencatatan simulasi."""
import json, os, re, time, pathlib

DOCS = pathlib.Path(os.environ.get('DOCS_DIR', 'docs'))
IDX, LED = DOCS / 'index.html', DOCS / 'live_trades.json'
STEP = {'1m': 60, '5m': 300, '15m': 900, '30m': 1800, '1h': 3600, '4h': 14400, '1d': 86400}
NOW = int(os.environ.get('LEDGER_NOW', time.time()))

html = IDX.read_text(encoding='utf-8')
import hashlib
dj = DOCS / 'desk.js'
ver = hashlib.md5(dj.read_bytes()).hexdigest()[:8] if dj.exists() else '0'   # ubah isi desk.js -> URL berubah -> cache browser dilewati
tag = '<script src="desk.js?v=' + ver + '"></script>'
if tag not in html:
    html = re.sub(r'<script src="(?:live|tv|grok|desk)\.js[^"]*"></script>\s*', '', html)
    html = html.replace('</body>', tag + '</body>', 1)
    IDX.write_text(html, encoding='utf-8')

i = html.find('const D = ')
D, _ = json.JSONDecoder().raw_decode(html[i + len('const D = '):])
M, S, C = D['meta'], D['state'], D['candles']          # candle: [t, open, high, low, close]
step = STEP.get(M['interval'], 3600)

led = json.loads(LED.read_text()) if LED.exists() else {}
led.setdefault('closed', []); led.setdefault('open', None); led.setdefault('last_signal', 0)
led['start_equity'] = M['start_equity']; led['demo'] = bool(M.get('demo'))

if not M.get('demo'):
    done = [c for c in C if c[0] + step <= NOW]        # hanya candle yang sudah tutup

    def close_trade(op, price, t1, why):
        q, e = op['qty'], op['entry']
        pnl = q * (price - e) - M['fee'] * q * (e + price)
        led['closed'].append({**op, 'exit': price, 't1': t1, 'reason': why, 'pnl': round(pnl, 4), 'ret': pnl / (q * e)})
        led['open'] = None

    op = led['open']
    if op:
        for t, o, h, l, c in done:
            if t < op['t0']:
                continue
            if l <= op['sl']:
                close_trade(op, min(o, op['sl']), t + step, 'SL'); break
            if h >= op['tp']:
                close_trade(op, max(o, op['tp']), t + step, 'TP'); break

    sig_t = S['time']
    if S.get('signal') and not led['open'] and sig_t > led['last_signal'] and sig_t + step <= NOW:
        led['open'] = {'t0': sig_t + step, 'entry': S['plan_entry'], 'sl': S['plan_sl'], 'tp': S['plan_tp'],
                       'qty': S['qty'], 'notional': S['notional']}
        led['last_signal'] = sig_t

led['updated'] = NOW
LED.write_text(json.dumps(led, indent=1), encoding='utf-8')
print('ledger:', len(led['closed']), 'closed,', 'open' if led['open'] else 'no open', '| demo' if led['demo'] else '')
