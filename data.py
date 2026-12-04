"""Ambil & simpan data candle (OHLCV) dari Binance. Endpoint market data publik: tanpa API key."""
import time

import numpy as np
import pandas as pd
import requests

from config import BASE_DIR

CACHE_DIR = BASE_DIR / "data"
INTERVAL_MS = {
    "1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000,
    "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000,
}
COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
        "qav", "trades", "tb_base", "tb_quote", "ignore"]
KEEP = ["open_time", "open", "high", "low", "close", "volume", "close_time"]


FALLBACK_URLS = ["https://data-api.binance.vision", "https://api.binance.com", "https://api.binance.us"]


def _fetch(url, symbol, interval, start_ms=None, limit=1000):
    """Coba url utama, lalu sumber cadangan (berguna jika Binance diblokir di wilayah tertentu, mis. server GitHub di AS)."""
    errs = []
    for u in [url] + [x for x in FALLBACK_URLS if x != url]:
        try:
            return _fetch_one(u, symbol, interval, start_ms, limit)
        except Exception as e:
            errs.append(f"{u}: {e}")
    raise RuntimeError("Semua sumber data gagal:\n  " + "\n  ".join(errs))


def _fetch_one(url, symbol, interval, start_ms=None, limit=1000):
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    if start_ms is not None:
        params["startTime"] = int(start_ms)
    last_err = None
    for attempt in range(4):
        try:
            r = requests.get(f"{url}/api/v3/klines", params=params, timeout=20)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (418, 429):
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
        except requests.RequestException as e:
            last_err = e
            time.sleep(2)
    raise RuntimeError(f"Gagal mengambil data dari {url}: {last_err}")


def _to_df(rows):
    df = pd.DataFrame(rows, columns=COLS)
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = df[c].astype(float)
    df["open_time"] = pd.to_datetime(df["open_time"].astype("int64"), unit="ms", utc=True)
    df["close_time"] = pd.to_datetime(df["close_time"].astype("int64"), unit="ms", utc=True)
    return df[KEEP]


def download(cfg):
    """Unduh data historis (inkremental: hanya menambah yang baru). Mengembalikan candle yang sudah closed."""
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"{cfg.symbol}_{cfg.interval}.csv"
    step = INTERVAL_MS[cfg.interval]
    now_ms = int(time.time() * 1000)
    start_ms = now_ms - cfg.days * 86_400_000
    old = None
    if path.exists():
        old = pd.read_csv(path)
        old["open_time"] = pd.to_datetime(old["open_time"], utc=True)
        old["close_time"] = pd.to_datetime(old["close_time"], utc=True)
        start_ms = max(start_ms, int(old["open_time"].iloc[-1].timestamp() * 1000))

    rows, cur = [], start_ms
    while cur < now_ms:
        batch = _fetch(cfg.data_url, cfg.symbol, cfg.interval, cur)
        if not batch:
            break
        rows += batch
        cur = batch[-1][0] + step
        if len(batch) < 1000:
            break
        time.sleep(0.15)

    df = _to_df(rows) if rows else old
    if old is not None and rows:
        df = pd.concat([old, df])
    df = df.drop_duplicates("open_time", keep="last").sort_values("open_time")
    df = df[df["close_time"] < pd.Timestamp.now(tz="UTC")]           # buang candle yang belum selesai
    df = df[df["open_time"] >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=cfg.days)]
    df = df.reset_index(drop=True)
    df.to_csv(path, index=False)
    return df


def fetch_recent(cfg, limit=400):
    """Candle terbaru (termasuk candle yang sedang berjalan) untuk bot live."""
    return _to_df(_fetch(cfg.data_url, cfg.symbol, cfg.interval, None, limit))


def synthetic(n=8000, seed=7, interval="1h", start_price=30000.0):
    """Data tiruan (random walk dengan rezim tren) untuk uji coba tanpa internet. BUKAN data pasar asli."""
    rng = np.random.default_rng(seed)
    step = INTERVAL_MS[interval]
    drift = np.zeros(n)
    i = 0
    while i < n:
        length = int(rng.integers(150, 900))
        drift[i:i + length] = rng.choice([-0.0003, 0.0, 0.0004, 0.0008])
        i += length
    vol = 0.006
    ret = drift + rng.normal(0, vol, n)
    close = start_price * np.exp(np.cumsum(ret))
    open_ = np.concatenate([[start_price], close[:-1]])
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, vol * 0.6, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, vol * 0.6, n)))
    t0 = pd.Timestamp("2025-01-01", tz="UTC")
    open_time = t0 + pd.to_timedelta(np.arange(n) * step, unit="ms")
    return pd.DataFrame({
        "open_time": open_time, "open": open_, "high": high, "low": low, "close": close,
        "volume": rng.uniform(50, 500, n),
        "close_time": open_time + pd.to_timedelta(step - 1, unit="ms"),
    })


def get_data(cfg, demo=False):
    """Satu pintu untuk mengambil data: demo (tiruan) atau Binance (dengan cache)."""
    if demo:
        print("[DEMO] Memakai data TIRUAN. Hasilnya hanya untuk uji alat, bukan bukti strategi.")
        return synthetic(interval=cfg.interval)
    try:
        df = download(cfg)
    except Exception as e:
        path = CACHE_DIR / f"{cfg.symbol}_{cfg.interval}.csv"
        if not path.exists():
            raise
        print(f"[PERINGATAN] Unduh gagal ({e}). Memakai cache lama.")
        df = pd.read_csv(path)
        df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
        df["close_time"] = pd.to_datetime(df["close_time"], utc=True)
    print(f"Data {cfg.symbol} {cfg.interval}: {len(df)} candle, "
          f"{df['open_time'].iloc[0]:%Y-%m-%d} s/d {df['open_time'].iloc[-1]:%Y-%m-%d}")
    return df
