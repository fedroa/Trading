"""Indikator, sinyal entry, dan position sizing."""
import numpy as np
import pandas as pd


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    out = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    return out.where(dn != 0, 100.0)


def atr(df, n=14):
    pc = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def add_features(df, cfg):
    """Tambah indikator + kolom 'signal' (True = sinyal beli pada penutupan candle ini)."""
    d = df.copy()
    d["ema_fast"] = ema(d["close"], cfg.ema_fast)
    d["ema_slow"] = ema(d["close"], cfg.ema_slow)
    d["rsi"] = rsi(d["close"], cfg.rsi_period)
    d["atr"] = atr(d, cfg.atr_period)
    uptrend = (d["close"] > d["ema_slow"]) & (d["ema_fast"] > d["ema_slow"])
    cross_up = (d["rsi"].shift(1) < cfg.rsi_entry) & (d["rsi"] >= cfg.rsi_entry)
    d["signal"] = (uptrend & cross_up & d["atr"].notna()).fillna(False).astype(bool)
    warm = max(cfg.ema_slow, cfg.rsi_period, cfg.atr_period) * 2   # buang masa pemanasan indikator
    d.iloc[:warm, d.columns.get_loc("signal")] = False
    return d


def position_size(equity, entry, stop, cfg):
    """Jumlah koin sehingga rugi bila kena SL ~ risk_per_trade x equity. Tanpa leverage."""
    per_unit = entry - stop
    if per_unit <= 0 or entry <= 0:
        return 0.0
    qty = equity * cfg.risk_per_trade / per_unit
    max_qty = equity / (entry * (1 + cfg.fee))
    return max(0.0, min(qty, max_qty))
