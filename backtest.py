"""Mesin backtest (dengan fee + slippage) dan walk-forward optimization."""
from dataclasses import dataclass, replace
from itertools import product

import numpy as np
import pandas as pd

from data import INTERVAL_MS
from strategy import add_features, position_size


@dataclass
class Result:
    trades: pd.DataFrame
    equity: pd.Series
    metrics: dict
    open_pos: dict = None


def bars_per_year(interval):
    return 365 * 24 * 3600 * 1000 / INTERVAL_MS[interval]


def run_backtest(df, cfg, start=0, end=None):
    """Simulasi candle demi candle.
    - Sinyal dibaca pada penutupan candle i-1, entry di OPEN candle i (tidak ada look-ahead).
    - Jika SL dan TP tersentuh di candle yang sama, diasumsikan SL duluan (konservatif).
    - start/end: hanya berdagang pada rentang ini (indikator tetap dihitung dari data sebelumnya).
    """
    end = len(df) if end is None else end
    d = add_features(df.iloc[:end].reset_index(drop=True), cfg)
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    atr_v, sig = d["atr"].to_numpy(), d["signal"].to_numpy()
    days = d["open_time"].dt.strftime("%Y-%m-%d").to_numpy()
    times = d["open_time"]

    cash, pos, trades = cfg.start_equity, None, []
    eq = np.full(end, np.nan)
    day, day_eq0, in_pos_bars = None, cash, 0

    for i in range(start, end):
        if days[i] != day:
            day = days[i]
            day_eq0 = cash + (pos["qty"] * o[i] if pos else 0.0)

        # 1) entry di open candle ini, berdasarkan sinyal candle sebelumnya
        if pos is None and i >= 1 and sig[i - 1] and atr_v[i - 1] > 0 \
                and cash > day_eq0 * (1 - cfg.daily_loss_limit):
            ep = o[i] * (1 + cfg.slippage)
            sl = ep - cfg.atr_sl * atr_v[i - 1]
            tp = ep + cfg.atr_tp * atr_v[i - 1]
            qty = position_size(cash, ep, sl, cfg)
            if qty > 0:
                cash -= qty * ep * (1 + cfg.fee)
                pos = dict(i=i, ep=ep, sl=sl, tp=tp, qty=qty, sig_i=i - 1)

        # 2) cek exit pada candle ini
        if pos is not None:
            reason = xp = None
            if l[i] <= pos["sl"]:
                reason, xp = "SL", min(o[i], pos["sl"]) * (1 - cfg.slippage)
            elif h[i] >= pos["tp"]:
                reason, xp = "TP", max(o[i], pos["tp"])
            elif i - pos["i"] >= cfg.max_bars_in_trade:
                reason, xp = "TIME", c[i] * (1 - cfg.slippage)
            if reason:
                proceeds = pos["qty"] * xp * (1 - cfg.fee)
                cost = pos["qty"] * pos["ep"] * (1 + cfg.fee)
                cash += proceeds
                trades.append(dict(
                    sig_i=pos["sig_i"], entry_time=times[pos["i"]], exit_time=times[i],
                    entry=pos["ep"], exit=xp, qty=pos["qty"], sl=pos["sl"], tp=pos["tp"],
                    reason=reason, bars=i - pos["i"], pnl=proceeds - cost, net_ret=proceeds / cost - 1))
                pos = None

        if pos is not None:
            in_pos_bars += 1
        eq[i] = cash + (pos["qty"] * c[i] if pos else 0.0)

    tr = pd.DataFrame(trades)
    equity = pd.Series(eq[start:end], index=times.iloc[start:end].to_numpy(), name="equity")
    open_pos = None
    if pos is not None:
        open_pos = dict(entry_time=times[pos["i"]], entry=pos["ep"], sl=pos["sl"], tp=pos["tp"],
                        qty=pos["qty"], last_close=float(c[end - 1]))
    return Result(tr, equity, _metrics(tr, equity, c[start:end], cfg, in_pos_bars), open_pos)


def _metrics(tr, equity, closes, cfg, in_pos_bars):
    eq = equity.to_numpy()
    n = len(eq)
    total = eq[-1] / cfg.start_equity - 1 if n else 0.0
    r = equity.pct_change().dropna()
    bpy = bars_per_year(cfg.interval)
    sharpe = float(r.mean() / r.std() * np.sqrt(bpy)) if len(r) > 2 and r.std() > 0 else 0.0
    dd = float((equity / equity.cummax() - 1).min()) if n else 0.0
    years = n / bpy
    cagr = (eq[-1] / cfg.start_equity) ** (1 / years) - 1 if years > 0 and eq[-1] > 0 else float("nan")
    m = dict(trades=len(tr), total_return=total, cagr=cagr, sharpe=sharpe, max_drawdown=dd,
             exposure=in_pos_bars / n if n else 0.0,
             buy_hold=closes[-1] / closes[0] - 1 if n else 0.0,
             win_rate=0.0, profit_factor=0.0, avg_trade=0.0)
    if len(tr):
        wins, losses = tr.loc[tr.pnl > 0, "pnl"].sum(), -tr.loc[tr.pnl <= 0, "pnl"].sum()
        m.update(win_rate=float((tr.pnl > 0).mean()),
                 profit_factor=float(wins / losses) if losses > 0 else float("inf"),
                 avg_trade=float(tr.net_ret.mean()))
    return m


def format_metrics(m, title=""):
    pf = "inf" if m["profit_factor"] == float("inf") else f"{m['profit_factor']:.2f}"
    lines = [
        f"--- {title} ---" if title else "---",
        f"Jumlah trade     : {m['trades']}",
        f"Total return     : {m['total_return']*100:+.2f}%   (buy & hold: {m['buy_hold']*100:+.2f}%)",
        f"CAGR             : {m['cagr']*100:+.2f}%",
        f"Sharpe (tahunan) : {m['sharpe']:.2f}",
        f"Max drawdown     : {m['max_drawdown']*100:.2f}%",
        f"Win rate         : {m['win_rate']*100:.1f}%",
        f"Profit factor    : {pf}",
        f"Rata2 per trade  : {m['avg_trade']*100:+.2f}%",
        f"Waktu di pasar   : {m['exposure']*100:.1f}%",
    ]
    return "\n".join(lines)


DEFAULT_GRID = {
    "ema_fast": [10, 20, 30],
    "ema_slow": [50, 100, 200],
    "atr_sl": [1.0, 1.5, 2.0],
    "atr_tp": [2.0, 3.0, 4.0],
}


def _combos(grid):
    keys = list(grid)
    for vals in product(*(grid[k] for k in keys)):
        p = dict(zip(keys, vals))
        if p.get("ema_fast", 0) < p.get("ema_slow", 10**9):
            yield p


def walk_forward(df, cfg, grid=None, folds=3, min_trades=10):
    """Anchored walk-forward: cari parameter terbaik di data lama (in-sample),
    lalu uji di periode berikutnya yang belum pernah dilihat (out-of-sample)."""
    grid = grid or DEFAULT_GRID
    size = len(df) // (folds + 1)
    rows = []
    for j in range(folds):
        a, b, e = size * (j + 1), size * (j + 1), size * (j + 2)
        if j == folds - 1:
            e = len(df)
        best, best_score = None, -1e9
        for p in _combos(grid):
            res = run_backtest(df, replace(cfg, **p), start=0, end=a)
            m = res.metrics
            if m["trades"] < min_trades:
                continue
            score = m["total_return"] / max(abs(m["max_drawdown"]), 0.01)
            if score > best_score:
                best, best_score = (p, m), score
        if best is None:
            print(f"Fold {j+1}: tidak ada kombinasi dengan >= {min_trades} trade, dilewati.")
            continue
        p, m_in = best
        oos = run_backtest(df, replace(cfg, **p), start=b, end=e).metrics
        base = run_backtest(df, cfg, start=b, end=e).metrics
        rows.append(dict(fold=j + 1, params=p, in_ret=m_in["total_return"], in_sharpe=m_in["sharpe"],
                         oos_ret=oos["total_return"], oos_sharpe=oos["sharpe"], oos_dd=oos["max_drawdown"],
                         oos_trades=oos["trades"], base_ret=base["total_return"], bh=oos["buy_hold"]))
    return rows


def print_walk_forward(rows):
    if not rows:
        print("Tidak ada hasil walk-forward.")
        return
    print(f"{'Fold':<5}{'IS ret':>9}{'OOS ret':>10}{'OOS Sharpe':>12}{'OOS DD':>9}{'Trades':>8}{'Default':>9}{'B&H':>8}  Parameter terbaik (IS)")
    for r in rows:
        print(f"{r['fold']:<5}{r['in_ret']*100:>8.1f}%{r['oos_ret']*100:>9.1f}%{r['oos_sharpe']:>12.2f}"
              f"{r['oos_dd']*100:>8.1f}%{r['oos_trades']:>8}{r['base_ret']*100:>8.1f}%{r['bh']*100:>7.1f}%  {r['params']}")
    comp = np.prod([1 + r["oos_ret"] for r in rows]) - 1
    comp_base = np.prod([1 + r["base_ret"] for r in rows]) - 1
    print(f"\nGabungan OOS (parameter hasil optimasi): {comp*100:+.2f}%")
    print(f"Gabungan OOS (parameter default)       : {comp_base*100:+.2f}%")
    print("Jika OOS jauh lebih buruk dari IS, itu tanda overfitting. Percayai angka OOS, bukan IS.")


def save_equity_chart(res, path, title="Equity curve"):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    fig, ax = plt.subplots(figsize=(10, 4))
    res.equity.plot(ax=ax)
    ax.set_title(title)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return True
