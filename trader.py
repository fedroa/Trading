"""Bot live: mode 'paper' (simulasi, uang tidak nyata) atau 'testnet' (order sungguhan di Binance Testnet).
Aturan entry/SL/TP SAMA dengan backtest. SL/TP dipantau oleh bot (bukan order di exchange), jadi bot
harus tetap menyala. Jangan dipakai untuk uang sungguhan sebelum diuji lama dan dikembangkan lebih lanjut."""
import csv
import hashlib
import hmac
import json
import os
import time
from decimal import Decimal, ROUND_DOWN
from urllib.parse import urlencode

import pandas as pd
import requests

from config import BASE_DIR
from data import INTERVAL_MS, fetch_recent
from strategy import add_features, position_size

STATE_DIR = BASE_DIR / "state"
LOG_DIR = BASE_DIR / "logs"


def notify(text):
    """Cetak ke layar dan (jika dikonfigurasi) kirim ke Telegram."""
    print(f"[{pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M:%S}] {text}", flush=True)
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if tok and chat:
        try:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          json={"chat_id": chat, "text": text}, timeout=15)
        except requests.RequestException:
            pass


class Exchange:
    """Pembungkus tipis Binance Spot. Mode paper hanya butuh harga; testnet butuh API key testnet."""

    def __init__(self, cfg, mode):
        self.cfg, self.mode = cfg, mode
        self.base = cfg.testnet_url if mode == "testnet" else cfg.data_url
        self.key = os.getenv("BINANCE_TESTNET_KEY", "")
        self.secret = os.getenv("BINANCE_TESTNET_SECRET", "")
        if mode == "testnet" and not (self.key and self.secret):
            raise RuntimeError("Isi BINANCE_TESTNET_KEY dan BINANCE_TESTNET_SECRET di .env")
        self._info = None

    def price(self):
        r = requests.get(f"{self.base}/api/v3/ticker/price", params={"symbol": self.cfg.symbol}, timeout=15)
        r.raise_for_status()
        return float(r.json()["price"])

    def _signed(self, method, path, params):
        params = dict(params, timestamp=int(time.time() * 1000), recvWindow=10000)
        qs = urlencode(params)
        sig = hmac.new(self.secret.encode(), qs.encode(), hashlib.sha256).hexdigest()
        r = requests.request(method, f"{self.base}{path}?{qs}&signature={sig}",
                             headers={"X-MBX-APIKEY": self.key}, timeout=20)
        if r.status_code != 200:
            raise RuntimeError(f"Binance {r.status_code}: {r.text[:300]}")
        return r.json()

    def info(self):
        if self._info is None:
            r = requests.get(f"{self.base}/api/v3/exchangeInfo", params={"symbol": self.cfg.symbol}, timeout=20)
            r.raise_for_status()
            s = r.json()["symbols"][0]
            f = {x["filterType"]: x for x in s["filters"]}
            notional = f.get("NOTIONAL") or f.get("MIN_NOTIONAL") or {}
            self._info = dict(base=s["baseAsset"], quote=s["quoteAsset"],
                              step=Decimal(f["LOT_SIZE"]["stepSize"]), min_qty=float(f["LOT_SIZE"]["minQty"]),
                              min_notional=float(notional.get("minNotional", 0)))
        return self._info

    def round_qty(self, qty):
        step = self.info()["step"]
        return float((Decimal(str(qty)) // step) * step)

    def free_balance(self, asset):
        acc = self._signed("GET", "/api/v3/account", {})
        for b in acc["balances"]:
            if b["asset"] == asset:
                return float(b["free"])
        return 0.0

    def _market(self, side, qty):
        q = format(Decimal(str(self.round_qty(qty))), "f")
        o = self._signed("POST", "/api/v3/order", dict(symbol=self.cfg.symbol, side=side, type="MARKET",
                                                        quantity=q, newOrderRespType="FULL"))
        eq = float(o["executedQty"])
        if eq <= 0:
            raise RuntimeError(f"Order tidak terisi: {o}")
        return float(o["cummulativeQuoteQty"]) / eq, eq

    def market_buy(self, qty):
        return self._market("BUY", qty)

    def market_sell(self, qty):
        free = self.free_balance(self.info()["base"])        # fee bisa dipotong dari koin yang dibeli
        return self._market("SELL", min(qty, free))


def state_path(cfg, mode):
    STATE_DIR.mkdir(exist_ok=True)
    return STATE_DIR / f"state_{cfg.symbol}_{cfg.interval}_{mode}.json"


def load_state(cfg, mode):
    p = state_path(cfg, mode)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return dict(equity=cfg.start_equity, day=None, day_start_equity=cfg.start_equity,
                last_bar=None, position=None, closed_trades=0)


def save_state(cfg, mode, state):
    state_path(cfg, mode).write_text(json.dumps(state, indent=2), encoding="utf-8")


def log_trade(row):
    LOG_DIR.mkdir(exist_ok=True)
    p = LOG_DIR / "trades.csv"
    new = not p.exists()
    with p.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def _close(cfg, state, ex, mode, reason, price, now):
    pos = state["position"]
    if mode == "testnet":
        xp, _ = ex.market_sell(pos["qty"])
    elif reason == "SL":
        xp = min(price, pos["sl"]) * (1 - cfg.slippage)
    elif reason == "TP":
        xp = max(price, pos["tp"]) if price >= pos["tp"] else pos["tp"]
    else:
        xp = price * (1 - cfg.slippage)
    proceeds = pos["qty"] * xp * (1 - cfg.fee)
    cost = pos["qty"] * pos["entry"] * (1 + cfg.fee)
    pnl = proceeds - cost
    state["equity"] += pnl
    state["position"] = None
    state["closed_trades"] = state.get("closed_trades", 0) + 1
    log_trade(dict(time=str(now), mode=mode, symbol=cfg.symbol, side="SELL", price=round(xp, 6), qty=pos["qty"],
                   reason=reason, pnl=round(pnl, 4), equity=round(state["equity"], 4)))
    notify(f"[{mode}] EXIT {reason} {cfg.symbol} @ {xp:.2f} | PnL {pnl:+.2f} USDT | equity {state['equity']:.2f}")


def step(cfg, state, ex, df, now, mode="paper", use_ai=False):
    """Satu siklus keputusan. df = candle terbaru (termasuk yang sedang berjalan). Mengubah `state`."""
    interval_s = INTERVAL_MS[cfg.interval] / 1000
    closed = df[df["close_time"] < now].reset_index(drop=True)
    forming = df[df["close_time"] >= now]
    if len(closed) < cfg.ema_slow * 2 or forming.empty:
        return
    d = add_features(closed, cfg)

    today = now.strftime("%Y-%m-%d")
    if state.get("day") != today:
        state["day"], state["day_start_equity"] = today, state["equity"]

    # ---- kelola posisi terbuka ----
    pos = state.get("position")
    if pos:
        entry_bar = pd.Timestamp(pos["entry_bar_time"])
        since = df[df["open_time"] >= entry_bar]
        low, high = float(since["low"].min()), float(since["high"].max())
        held = int((closed["open_time"] >= entry_bar).sum())
        reason = "SL" if low <= pos["sl"] else "TP" if high >= pos["tp"] \
            else "TIME" if held >= cfg.max_bars_in_trade + 1 else None
        if reason:
            _close(cfg, state, ex, mode, reason, ex.price(), now)
        return

    # ---- cari entry baru (hanya sekali per candle yang baru closed) ----
    bar_id = str(closed["open_time"].iloc[-1])
    if state.get("last_bar") == bar_id:
        return
    state["last_bar"] = bar_id
    if not bool(d["signal"].iloc[-1]):
        return
    age = (now - forming["open_time"].iloc[0]).total_seconds()
    if age > min(300, 0.1 * interval_s):
        notify(f"Sinyal {bar_id} terlambat ({age:.0f}s setelah candle baru), dilewati.")
        return
    if state["equity"] <= state["day_start_equity"] * (1 - cfg.daily_loss_limit):
        notify("Batas rugi harian tercapai, tidak ada entry baru hari ini.")
        return
    if use_ai:
        from ai_filter import ask, snapshot
        v = ask(snapshot(d, len(d) - 1))
        if not v["approve"]:
            notify(f"AI MENOLAK sinyal {bar_id}: {v['reason']}")
            return
        notify(f"AI menyetujui sinyal ({v['confidence']:.2f}): {v['reason']}")

    price = ex.price()
    atr_v = float(d["atr"].iloc[-1])
    est = price * (1 + cfg.slippage)
    qty = position_size(state["equity"], est, est - cfg.atr_sl * atr_v, cfg)
    if mode == "testnet":
        info = ex.info()
        qty = min(qty, ex.free_balance(info["quote"]) / (est * (1 + cfg.fee)) * 0.99)
        qty = ex.round_qty(qty)
        if qty < info["min_qty"] or qty * est < info["min_notional"]:
            notify("Ukuran order di bawah minimum exchange, dilewati.")
            return
        fill, qty = ex.market_buy(qty)
    else:
        fill = est
    if qty <= 0:
        return
    state["position"] = dict(entry=fill, qty=qty, sl=fill - cfg.atr_sl * atr_v, tp=fill + cfg.atr_tp * atr_v,
                             entry_time=str(now), entry_bar_time=str(forming["open_time"].iloc[0]))
    p = state["position"]
    log_trade(dict(time=str(now), mode=mode, symbol=cfg.symbol, side="BUY", price=round(fill, 6), qty=qty,
                   reason="SIGNAL", pnl=0, equity=round(state["equity"], 4)))
    notify(f"[{mode}] ENTRY {cfg.symbol} @ {fill:.2f} qty {qty:.6f} | SL {p['sl']:.2f} | TP {p['tp']:.2f}")


def run(cfg, mode="paper", use_ai=False, poll_s=30, once=False):
    ex = Exchange(cfg, mode)
    state = load_state(cfg, mode)
    notify(f"Bot mulai: {cfg.symbol} {cfg.interval} mode={mode} AI={'on' if use_ai else 'off'} "
           f"equity={state['equity']:.2f}")
    last_err = 0.0
    while True:
        try:
            df = fetch_recent(cfg)
            step(cfg, state, ex, df, pd.Timestamp.now(tz="UTC"), mode, use_ai)
            save_state(cfg, mode, state)
        except KeyboardInterrupt:
            notify("Bot dihentikan.")
            break
        except Exception as e:                                  # jaringan putus, API error, dll.
            if time.time() - last_err > 600:
                notify(f"ERROR: {e}")
                last_err = time.time()
        if once:
            break
        time.sleep(poll_s)


def status(cfg, mode="paper"):
    s = load_state(cfg, mode)
    print(f"Equity: {s['equity']:.2f}  | trade selesai: {s.get('closed_trades', 0)}")
    print("Posisi:", json.dumps(s["position"], indent=2) if s["position"] else "tidak ada")
