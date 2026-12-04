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
footer{color:var(--mut);font-size:12px;margin:18px 0}
</style></head><body><div class="wrap">
<header><h1 id="title"></h1><span class="mut" id="upd"></span></header>
<div id="verdict" class="banner"></div>
<div class="two">
  <div class="card"><h2>Status sinyal terkini</h2><div id="status" class="status"></div><div id="statekv"></div></div>
  <div class="card"><h2>Hasil backtest</h2><div class="grid" id="metrics"></div></div>
</div>
<div class="card"><h2>Grafik harga, entry, SL &amp; TP <span class="mut" style="text-transform:none;font-weight:400">(klik baris trade di bawah untuk zoom)</span></h2>
<div id="chart"></div>
<div class="legend"><span><i style="background:#2196f3"></i>BUY</span><span><i style="background:var(--up)"></i>Exit untung (TP)</span><span><i style="background:var(--dn)"></i>Exit rugi (SL/waktu)</span><span><i style="background:#f0b429"></i>EMA cepat</span><span><i style="background:#b388ff"></i>EMA lambat</span></div></div>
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
 drawLevels(t.entry,t.sl,t.tp,'');
 const pad=Math.max(30*step,(t.t1-t.t0));
 chart.timeScale().setVisibleRange({from:Math.max(M.t0,t.t0-pad),to:t.t1+pad});
 document.querySelectorAll('#tr tbody tr').forEach(r=>r.classList.toggle('sel',+r.dataset.i===i));
 $('chart').scrollIntoView({behavior:'smooth',block:'center'});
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
$('foot').innerHTML='Biaya diasumsikan: fee '+pct(M.fee)+' + slippage '+pct(M.slippage)+' per eksekusi. Entry di open candle setelah sinyal; jika SL dan TP tersentuh pada candle yang sama, dianggap SL lebih dulu.<br><b>Hanya untuk riset &amp; edukasi, bukan saran keuangan.</b> Hasil backtest tidak menjamin hasil di masa depan.';
</script></body></html>
"""
