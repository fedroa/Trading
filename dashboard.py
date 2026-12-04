"""Buat dashboard web (satu file HTML mandiri): grafik candle, penanda entry/exit, SL/TP,
equity curve, status sinyal terkini, metrik, dan hasil walk-forward. Bisa di-host gratis di GitHub Pages."""
import json
import math
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from backtest import run_backtest, walk_forward
from config import BASE_DIR
from strategy import add_features, position_size

LIB = BASE_DIR / "assets" / "lightweight-charts.standalone.production.js"


def _ts(x):
    return int(pd.Timestamp(x).timestamp())


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return float(o) if math.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def _state(d, cfg, res):
    last, prev = d.iloc[-1], d.iloc[-2]
    uptrend = bool(last["close"] > last["ema_slow"] and last["ema_fast"] > last["ema_slow"])
    cross = bool(prev["rsi"] < cfg.rsi_entry <= last["rsi"])
    signal = bool(last["signal"])
    entry, a = float(last["close"]), float(last["atr"])
    sl, tp = entry - cfg.atr_sl * a, entry + cfg.atr_tp * a
    qty = position_size(cfg.start_equity, entry * (1 + cfg.slippage), sl, cfg)
    if signal:
        status, kind = "SINYAL BELI: entry di open candle berikutnya", "good"
    elif uptrend:
        status, kind = f"Tren naik, menunggu RSI naik melewati {cfg.rsi_entry:g} (RSI sekarang {last['rsi']:.1f})", "warn"
    else:
        status, kind = "Tren tidak mendukung: tidak ada entry", "idle"
    op = None
    if res.open_pos:
        o = res.open_pos
        op = dict(entry_time=_ts(o["entry_time"]), entry=o["entry"], sl=o["sl"], tp=o["tp"],
                  qty=o["qty"], last=o["last_close"], pnl_pct=o["last_close"] / o["entry"] - 1)
    return dict(time=_ts(last["open_time"]), close=entry, ema_fast=float(last["ema_fast"]),
                ema_slow=float(last["ema_slow"]), rsi=float(last["rsi"]), uptrend=uptrend, cross=cross,
                signal=signal, atr=a, plan_entry=entry, plan_sl=sl, plan_tp=tp, qty=qty, notional=qty * entry,
                risk_usdt=cfg.start_equity * cfg.risk_per_trade, rr=cfg.atr_tp / cfg.atr_sl,
                status=status, status_kind=kind, open_pos=op)


def _verdict(m, wf):
    comp = float(np.prod([1 + r["oos_ret"] for r in wf]) - 1) if wf else None
    if m["trades"] < 30:
        return "Jumlah trade terlalu sedikit untuk menyimpulkan apa pun.", "warn"
    if m["total_return"] <= 0 or (m["profit_factor"] or 0) < 1:
        return (f"Strategi ini RUGI pada periode uji (return {m['total_return']*100:+.1f}% vs buy & hold "
                f"{m['buy_hold']*100:+.1f}%, profit factor {m['profit_factor']:.2f}). Belum ada bukti keunggulan: "
                f"jangan dipakai dengan uang nyata."), "bad"
    if comp is not None and comp <= 0:
        return "Backtest positif tetapi walk-forward (data baru) negatif: indikasi overfitting.", "warn"
    return ("Lolos uji awal. Lanjutkan paper trading beberapa minggu dan uji di aset/periode lain "
            "sebelum mempertimbangkan apa pun."), "good"


def build(cfg, df, out_path, with_wf=False, bars=2500, demo=False):
    res = run_backtest(df, cfg)
    d = add_features(df.reset_index(drop=True), cfg)
    wf = walk_forward(df, cfg) if with_wf else None
    view = d.iloc[-bars:]
    t0 = _ts(view["open_time"].iloc[0])
    step = max(1, len(res.equity) // 1500)
    eq = res.equity.iloc[::step]
    verdict, vkind = _verdict(res.metrics, wf)
    if demo:
        verdict, vkind = ("Ini DATA TIRUAN hanya untuk uji tampilan, bukan hasil pasar asli. Jalankan workflow "
                          "update-dashboard (tab Actions) atau perintah dashboard di komputer untuk data Binance asli."), "warn"
    trades = []
    for _, t in res.trades.iterrows():
        trades.append(dict(t0=_ts(t["entry_time"]), t1=_ts(t["exit_time"]), entry=t["entry"], exit=t["exit"],
                           sl=t["sl"], tp=t["tp"], reason=t["reason"], ret=t["net_ret"], pnl=t["pnl"]))
    payload = _clean(dict(
        meta=dict(symbol=cfg.symbol, interval=cfg.interval, demo=demo, fee=cfg.fee, slippage=cfg.slippage,
                  start_equity=cfg.start_equity, risk=cfg.risk_per_trade, ema_fast=cfg.ema_fast,
                  ema_slow=cfg.ema_slow, atr_sl=cfg.atr_sl, atr_tp=cfg.atr_tp, rsi_entry=cfg.rsi_entry,
                  updated=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                  first=_ts(d["open_time"].iloc[0]), last=_ts(d["open_time"].iloc[-1]), t0=t0),
        candles=[[_ts(r.open_time), r.open, r.high, r.low, r.close] for r in view.itertuples()],
        ema_fast=[[_ts(r.open_time), r.ema_fast] for r in view.itertuples()],
        ema_slow=[[_ts(r.open_time), r.ema_slow] for r in view.itertuples()],
        trades=trades,
        equity=[[_ts(i), float(v)] for i, v in zip(eq.index, eq.to_numpy())],
        metrics=res.metrics, state=_state(d, cfg, res), wf=wf, verdict=verdict, verdict_kind=vkind))
    html = TEMPLATE.replace("__LIB__", LIB.read_text(encoding="utf-8")) \
                   .replace("__DATA__", json.dumps(payload, allow_nan=False, separators=(",", ":")))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return out_path


TEMPLATE = r"""<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Quant Bot Dashboard</title>
<style>
:root{--bg:#0b0f14;--card:#121821;--line:#222c3a;--tx:#d5dbe3;--mut:#8a96a8;--up:#26a69a;--dn:#ef5350;--ac:#4da3ff;--wn:#f0b429}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.5 system-ui,Segoe UI,Roboto,sans-serif}
.wrap{max-width:1200px;margin:0 auto;padding:16px}
header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:12px}
h1{font-size:22px;margin:0}h2{font-size:15px;margin:0 0 10px;color:var(--mut);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.mut{color:var(--mut)}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin-bottom:12px}
.banner{border-left:4px solid var(--mut);padding:10px 14px;border-radius:6px;background:var(--card);margin-bottom:12px}
.banner.bad{border-color:var(--dn)}.banner.warn{border-color:var(--wn)}.banner.good{border-color:var(--up)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.m{background:#0e141c;border:1px solid var(--line);border-radius:8px;padding:10px}.m b{display:block;font-size:18px}.m span{color:var(--mut);font-size:12px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media(max-width:800px){.two{grid-template-columns:1fr}}
.status{padding:8px 12px;border-radius:8px;font-weight:600;margin-bottom:10px;background:#1a2230}
.status.good{background:rgba(38,166,154,.18);color:var(--up)}.status.warn{background:rgba(240,180,41,.15);color:var(--wn)}
.kv{display:flex;justify-content:space-between;border-bottom:1px dashed var(--line);padding:4px 0}.kv:last-child{border:0}
#chart{height:480px}#eqchart{height:200px}.up{color:var(--up)}.dn{color:var(--dn)}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:6px 8px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{color:var(--mut);position:sticky;top:0;background:var(--card)}
tbody tr{cursor:pointer}tbody tr:hover,tr.sel{background:#1a2432}.scroll{max-height:340px;overflow:auto}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--mut);margin-top:8px}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px}
.tabs{display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap}.tab{background:#0e141c;border:1px solid var(--line);color:var(--mut);padding:6px 12px;border-radius:8px;cursor:pointer;font:inherit}.tab.on{color:var(--tx);border-color:var(--ac);background:#14202e}
.chip{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;background:#1a2230;font-size:12px;margin-right:8px}.dot{width:8px;height:8px;border-radius:50%;background:#667;display:inline-block}.dot.on{background:var(--up);box-shadow:0 0 6px var(--up)}.dot.off{background:var(--dn)}
#tv{height:540px}.note{margin:8px 0 0;font-size:12px;color:var(--mut)}
footer{color:var(--mut);font-size:12px;margin:18px 0}
</style></head><body><div class="wrap">
<header><h1 id="title"></h1><span><span class="chip"><i class="dot" id="dot"></i><span id="livetxt">live: mati</span></span><span class="mut" id="upd"></span></span></header>
<div id="verdict" class="banner"></div>
<div class="two">
  <div class="card"><h2>Status sinyal terkini</h2><div id="status" class="status"></div><div id="statekv"></div></div>
  <div class="card"><h2>Hasil backtest</h2><div class="grid" id="metrics"></div></div>
</div>
<div class="card"><div class="tabs"><button class="tab on" id="tabtv">TradingView (real-time)</button><button class="tab" id="tabbot">Chart bot: entry, SL, TP</button></div>
<div id="tvpane"><div class="tabs" id="symbtns"></div><div id="tv"></div><p class="note">Chart real-time gratis dari TradingView. Ketik di kotak pencarian simbol di dalam chart untuk ganti aset, dan atur timeframe atau indikator sesuai selera (pengaturan tidak tersimpan untuk pengunjung lain). Chart ini tidak bisa menampilkan penanda entry/SL/TP bot, yang hanya ada di tab &quot;Chart bot&quot;. Bot hanya menganalisis BTCUSDT.</p></div>
<div id="botpane" style="display:none"><div id="chart"></div>
<div class="legend"><span><i style="background:#2196f3"></i>BUY</span><span><i style="background:var(--up)"></i>Exit untung (TP)</span><span><i style="background:var(--dn)"></i>Exit rugi (SL/waktu)</span><span><i style="background:#f0b429"></i>EMA cepat</span><span><i style="background:#b388ff"></i>EMA lambat</span></div><p class="note">Klik baris trade di tabel bawah untuk zoom. Candle terakhir bergerak langsung dari Binance (EMA dan sinyal dihitung ulang tiap jam oleh server).</p></div>
</div>
<div class="card"><h2>Equity curve (modal simulasi)</h2><div id="eqchart"></div></div>
<div class="card" id="wfcard" style="display:none"><h2>Walk-forward (uji di data yang belum dilihat)</h2><div class="scroll"><table id="wf"></table></div><p class="mut" id="wfsum"></p></div>
<div class="card"><h2>Daftar trade</h2><div class="scroll"><table id="tr"><thead><tr><th>#</th><th>Masuk</th><th>Keluar</th><th>Entry</th><th>SL</th><th>TP</th><th>Exit</th><th>Hasil</th><th>Sebab</th></tr></thead><tbody></tbody></table></div></div>
<footer id="foot"></footer>
</div>
<script>__LIB__</script>
<script>
const D = __DATA__;
const $ = id => document.getElementById(id);
const pct=(x,d=2)=>x==null?'—':(x*100).toFixed(d)+'%';
const spct=(x,d=2)=>x==null?'—':(x>=0?'+':'')+(x*100).toFixed(d)+'%';
const num=(x,d=2)=>x==null?'—':x.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const fdt=t=>new Date(t*1000).toISOString().slice(0,16).replace('T',' ');
const cls=x=>x>=0?'up':'dn';
const M=D.meta,S=D.state,m=D.metrics;
$('title').textContent=M.symbol+' · '+M.interval+(M.demo?' (DATA TIRUAN)':'');
$('upd').textContent='Diperbarui: '+M.updated+' · data s/d '+fdt(M.last);
$('verdict').className='banner '+D.verdict_kind;$('verdict').innerHTML='<b>Kesimpulan otomatis:</b> '+D.verdict;
$('status').className='status '+S.status_kind;$('status').textContent=S.status;
const kv=[['Harga terakhir (close)',num(S.close)],
 ['Tren naik? (harga &gt; EMA'+M.ema_slow+' &amp; EMA'+M.ema_fast+' &gt; EMA'+M.ema_slow+')',S.uptrend?'<b class="up">YA</b>':'<b class="dn">TIDAK</b>'],
 ['RSI sekarang / pemicu',S.rsi.toFixed(1)+' / naik melewati '+M.rsi_entry],
 [S.signal?'Rencana entry (~open berikutnya)':'Simulasi bila entry sekarang',num(S.plan_entry)],
 ['Stop loss ('+M.atr_sl+' x ATR)','<span class="dn">'+num(S.plan_sl)+' ('+spct(S.plan_sl/S.plan_entry-1)+')</span>'],
 ['Take profit ('+M.atr_tp+' x ATR)','<span class="up">'+num(S.plan_tp)+' ('+spct(S.plan_tp/S.plan_entry-1)+')</span>'],
 ['Ukuran posisi (risiko '+pct(M.risk,0)+' dari modal simulasi)',S.qty.toFixed(6)+' ≈ '+num(S.notional)+' USDT'],
 ['Risiko bila kena SL','≈ '+num(S.risk_usdt)+' USDT (rasio R:R 1:'+S.rr.toFixed(1)+')']];
if(S.open_pos){const o=S.open_pos;kv.unshift(['Posisi simulasi terbuka sejak '+fdt(o.entry_time),'entry '+num(o.entry)+' · <b class="'+cls(o.pnl_pct)+'">'+spct(o.pnl_pct)+'</b>']);}
$('statekv').innerHTML=kv.map(r=>'<div class="kv"><span class="mut">'+r[0]+'</span><span>'+r[1]+'</span></div>').join('');
const cards=[['Total return',spct(m.total_return),cls(m.total_return)],['Buy &amp; hold',spct(m.buy_hold),cls(m.buy_hold)],
 ['Jumlah trade',m.trades,''],['Win rate',pct(m.win_rate,1),''],['Profit factor',m.profit_factor==null?'n/a':m.profit_factor.toFixed(2),m.profit_factor>=1?'up':'dn'],
 ['Sharpe',m.sharpe.toFixed(2),cls(m.sharpe)],['Max drawdown',pct(m.max_drawdown),'dn'],['Rata2 / trade',spct(m.avg_trade),cls(m.avg_trade)],['Waktu di pasar',pct(m.exposure,1),'']];
$('metrics').innerHTML=cards.map(c=>'<div class="m"><span>'+c[0]+'</span><b class="'+c[2]+'">'+c[1]+'</b></div>').join('');

const base={autoSize:true,layout:{background:{type:'solid',color:'#121821'},textColor:'#aab4c3'},
 grid:{vertLines:{color:'#1a2230'},horzLines:{color:'#1a2230'}},rightPriceScale:{borderColor:'#2a3342'},
 timeScale:{borderColor:'#2a3342',timeVisible:true,secondsVisible:false},crosshair:{mode:0}};
const chart=LightweightCharts.createChart($('chart'),base);
const cs=chart.addCandlestickSeries({upColor:'#26a69a',downColor:'#ef5350',borderVisible:false,wickUpColor:'#26a69a',wickDownColor:'#ef5350'});
cs.setData(D.candles.map(x=>({time:x[0],open:x[1],high:x[2],low:x[3],close:x[4]})));
const l1=chart.addLineSeries({color:'#f0b429',lineWidth:1,priceLineVisible:false,lastValueVisible:false});
l1.setData(D.ema_fast.filter(x=>x[1]!=null).map(x=>({time:x[0],value:x[1]})));
const l2=chart.addLineSeries({color:'#b388ff',lineWidth:1,priceLineVisible:false,lastValueVisible:false});
l2.setData(D.ema_slow.filter(x=>x[1]!=null).map(x=>({time:x[0],value:x[1]})));
const mk=[];
D.trades.forEach(t=>{
 if(t.t0>=M.t0)mk.push({time:t.t0,position:'belowBar',color:'#2196f3',shape:'arrowUp',text:'BUY'});
 if(t.t1>=M.t0)mk.push({time:t.t1,position:'aboveBar',color:t.ret>=0?'#26a69a':'#ef5350',shape:'arrowDown',text:t.reason+' '+spct(t.ret,1)});
});
mk.sort((a,b)=>a.time-b.time);cs.setMarkers(mk);

let lines=[];
function clearLines(){lines.forEach(l=>cs.removePriceLine(l));lines=[];}
function drawLevels(e,sl,tp,tag){
 clearLines();
 lines.push(cs.createPriceLine({price:e,color:'#2196f3',lineWidth:1,lineStyle:0,axisLabelVisible:true,title:tag+' Entry'}));
 lines.push(cs.createPriceLine({price:sl,color:'#ef5350',lineWidth:1,lineStyle:2,axisLabelVisible:true,title:'SL'}));
 lines.push(cs.createPriceLine({price:tp,color:'#26a69a',lineWidth:1,lineStyle:2,axisLabelVisible:true,title:'TP'}));
}
const step=({'1m':60,'5m':300,'15m':900,'30m':1800,'1h':3600,'4h':14400,'1d':86400})[M.interval];
function showTrade(i){
 const t=D.trades[i];
 if(t.t1<M.t0){alert('Trade ini lebih lama dari rentang grafik.');return;}
 tab(2);drawLevels(t.entry,t.sl,t.tp,'');
 const pad=Math.max(30*step,(t.t1-t.t0));
 setTimeout(()=>chart.timeScale().setVisibleRange({from:Math.max(M.t0,t.t0-pad),to:t.t1+pad}),120);
 document.querySelectorAll('#tr tbody tr').forEach(r=>r.classList.toggle('sel',+r.dataset.i===i));
 $('tabbot').scrollIntoView({behavior:'smooth',block:'center'});
}
const n=D.candles.length;
chart.timeScale().setVisibleLogicalRange({from:n-160,to:n+8});
if(S.open_pos)drawLevels(S.open_pos.entry,S.open_pos.sl,S.open_pos.tp,'(posisi)');
else if(S.signal)drawLevels(S.plan_entry,S.plan_sl,S.plan_tp,'(rencana)');

const ec=LightweightCharts.createChart($('eqchart'),base);
const es=ec.addLineSeries({color:'#4da3ff',lineWidth:2});
es.setData(D.equity.map(x=>({time:x[0],value:x[1]})));
es.createPriceLine({price:M.start_equity,color:'#667',lineStyle:2,lineWidth:1,title:'modal awal'});
ec.timeScale().fitContent();

const tb=document.querySelector('#tr tbody');
tb.innerHTML=D.trades.map((t,i)=>'<tr data-i="'+i+'"><td>'+(i+1)+'</td><td>'+fdt(t.t0)+'</td><td>'+fdt(t.t1)+'</td><td>'+num(t.entry)+'</td><td class="dn">'+num(t.sl)+'</td><td class="up">'+num(t.tp)+'</td><td>'+num(t.exit)+'</td><td class="'+cls(t.ret)+'">'+spct(t.ret)+'</td><td>'+t.reason+'</td></tr>').reverse().join('');
tb.querySelectorAll('tr').forEach(r=>r.onclick=()=>showTrade(+r.dataset.i));

if(D.wf&&D.wf.length){
 $('wfcard').style.display='';
 $('wf').innerHTML='<thead><tr><th>Fold</th><th>Return IS</th><th>Return OOS</th><th>Sharpe OOS</th><th>DD OOS</th><th>Trade</th><th>Default</th><th>B&amp;H</th><th>Parameter terbaik (IS)</th></tr></thead><tbody>'+
 D.wf.map(r=>'<tr><td>'+r.fold+'</td><td>'+spct(r.in_ret,1)+'</td><td class="'+cls(r.oos_ret)+'">'+spct(r.oos_ret,1)+'</td><td>'+r.oos_sharpe.toFixed(2)+'</td><td>'+pct(r.oos_dd,1)+'</td><td>'+r.oos_trades+'</td><td>'+spct(r.base_ret,1)+'</td><td>'+spct(r.bh,1)+'</td><td style="text-align:left">'+JSON.stringify(r.params)+'</td></tr>').join('')+'</tbody>';
 const comp=D.wf.reduce((a,r)=>a*(1+r.oos_ret),1)-1,cb=D.wf.reduce((a,r)=>a*(1+r.base_ret),1)-1;
 $('wfsum').innerHTML='Gabungan OOS (parameter hasil optimasi): <b class="'+cls(comp)+'">'+spct(comp)+'</b> · parameter default: <b class="'+cls(cb)+'">'+spct(cb)+'</b>. Percayai OOS, bukan IS.';
}

$('statekv').insertAdjacentHTML('afterbegin','<div class="kv"><span class="mut">Harga live</span><span id="livep">'+(M.demo?'tidak aktif (data tiruan)':'menghubungkan...')+'</span></div>');
function setLive(on){$('dot').className='dot '+(on?'on':'off');$('livetxt').textContent=on?'live: tersambung':'live: terputus (data statis)';}
function setPrice(p){
 const el=$('livep');let t='<b>'+num(p)+'</b>';
 if(S.open_pos){const r=p/S.open_pos.entry-1;t+=' · posisi simulasi: <b class="'+cls(r)+'">'+spct(r)+'</b>';}
 else if(S.signal){t+=' · vs entry rencana '+spct(p/S.plan_entry-1);}
 el.innerHTML=t;
}
function applyKline(t,o,h,l,c){try{cs.update({time:t,open:o,high:h,low:l,close:c});}catch(e){}setPrice(c);}
async function backfill(){
 try{
  const r=await fetch('https://data-api.binance.vision/api/v3/klines?symbol='+M.symbol+'&interval='+M.interval+'&limit=200');
  const k=await r.json();const lastT=D.candles[D.candles.length-1][0];
  k.forEach(x=>{const t=Math.floor(x[0]/1000);if(t>=lastT)applyKline(t,+x[1],+x[2],+x[3],+x[4]);});
 }catch(e){}
}
function connect(){
 let ws;
 try{ws=new WebSocket('wss://data-stream.binance.vision/ws/'+M.symbol.toLowerCase()+'@kline_'+M.interval);}catch(e){setLive(false);return;}
 ws.onopen=()=>setLive(true);
 ws.onmessage=e=>{const k=JSON.parse(e.data).k;if(k)applyKline(Math.floor(k.t/1000),+k.o,+k.h,+k.l,+k.c);};
 ws.onclose=()=>{setLive(false);setTimeout(connect,5000);};
 ws.onerror=()=>ws.close();
}
if(!M.demo){backfill().then(connect);}else{$('livetxt').textContent='live: mati (data tiruan)';}

const SYMS=[['BINANCE:'+M.symbol,'BTC (Binance)'],['COMEX:GC1!','Emas futures (GC1!)'],['OANDA:XAUUSD','Emas spot (XAUUSD)']];
const TVI=({'1m':'1','5m':'5','15m':'15','30m':'30','1h':'60','4h':'240','1d':'D'})[M.interval]||'60';
function loadTV(sym){
 $('tv').innerHTML='';
 const w=document.createElement('div');w.className='tradingview-widget-container';w.style.height='100%';
 const inner=document.createElement('div');inner.className='tradingview-widget-container__widget';inner.style.height='100%';
 const sc=document.createElement('script');sc.src='https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js';sc.async=true;
 sc.innerHTML=JSON.stringify({autosize:true,symbol:sym,interval:TVI,timezone:'Etc/UTC',theme:'dark',style:'1',locale:'en',allow_symbol_change:true,support_host:'https://www.tradingview.com'});
 w.appendChild(inner);w.appendChild(sc);$('tv').appendChild(w);
 document.querySelectorAll('#symbtns .tab').forEach(b=>b.classList.toggle('on',b.dataset.sym===sym));
}
$('symbtns').innerHTML=SYMS.map(x=>'<button class="tab" data-sym="'+x[0]+'">'+x[1]+'</button>').join('');
document.querySelectorAll('#symbtns .tab').forEach(b=>b.onclick=()=>loadTV(b.dataset.sym));
let botShown=false;
function tab(n){
 $('tvpane').style.display=n==1?'':'none';$('botpane').style.display=n==2?'':'none';
 $('tabtv').classList.toggle('on',n==1);$('tabbot').classList.toggle('on',n==2);
 if(n==2&&!botShown){botShown=true;setTimeout(()=>chart.timeScale().setVisibleLogicalRange({from:n0-160,to:n0+8}),60);}
}
const n0=D.candles.length;
$('tabtv').onclick=()=>tab(1);$('tabbot').onclick=()=>tab(2);
loadTV(SYMS[0][0]);
$('foot').innerHTML='Biaya diasumsikan: fee '+pct(M.fee)+' + slippage '+pct(M.slippage)+' per eksekusi. Entry di open candle setelah sinyal; jika SL dan TP tersentuh pada candle yang sama, dianggap SL lebih dulu.<br><b>Hanya untuk riset &amp; edukasi, bukan saran keuangan.</b> Hasil backtest tidak menjamin hasil di masa depan.';
</script></body></html>
"""
