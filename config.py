"""Semua pengaturan penting ada di sini. Ubah angka di sini, bukan di kode lain."""
import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_env():
    """Baca file .env (jika ada) tanpa library tambahan."""
    p = BASE_DIR / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()


@dataclass
class Config:
    # ---- pasar ----
    symbol: str = "BTCUSDT"
    interval: str = "1h"          # 1m 5m 15m 30m 1h 4h 1d
    days: int = 365               # panjang data historis
    data_url: str = os.getenv("BINANCE_DATA_URL", "https://data-api.binance.vision")
    testnet_url: str = os.getenv("BINANCE_TESTNET_URL", "https://testnet.binance.vision")

    # ---- strategi (long-only, spot): beli saat pullback dalam tren naik ----
    ema_fast: int = 20
    ema_slow: int = 100
    rsi_period: int = 14
    rsi_entry: float = 45.0       # entry saat RSI naik kembali melewati level ini
    atr_period: int = 14
    atr_sl: float = 1.5           # stop loss = entry - 1.5 x ATR
    atr_tp: float = 3.0           # take profit = entry + 3.0 x ATR
    max_bars_in_trade: int = 72   # keluar paksa jika terlalu lama

    # ---- biaya (dipakai backtest DAN paper trading) ----
    fee: float = 0.001            # 0.1% per sisi (Binance spot standar)
    slippage: float = 0.0005      # 0.05% per eksekusi market

    # ---- manajemen risiko ----
    start_equity: float = 1000.0  # modal simulasi (USDT)
    risk_per_trade: float = 0.01  # risiko 1% modal per trade
    daily_loss_limit: float = 0.03  # stop entry baru jika rugi harian >= 3%
