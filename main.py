"""Pintu masuk tunggal. Contoh:
  python main.py backtest --demo            # uji alat tanpa internet
  python main.py backtest                   # data Binance sungguhan
  python main.py optimize                   # walk-forward (anti-overfitting)
  python main.py dashboard --wf             # buat halaman web (docs/index.html)
  python main.py ai-test --calls 30         # uji apakah filter AI membantu
  python main.py trade --mode paper         # bot simulasi
"""
import argparse
from dataclasses import replace

from config import BASE_DIR, Config


def main():
    ap = argparse.ArgumentParser(description="Quant trading bot (belajar & riset)")
    ap.add_argument("command", choices=["download", "backtest", "optimize", "dashboard", "ai-test", "models", "trade", "status"])
    ap.add_argument("--symbol", default=None)
    ap.add_argument("--interval", default=None)
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--demo", action="store_true", help="pakai data tiruan (tanpa internet)")
    ap.add_argument("--calls", type=int, default=30, help="jumlah panggilan AI untuk ai-test")
    ap.add_argument("--folds", type=int, default=3)
    ap.add_argument("--mode", choices=["paper", "testnet"], default="paper")
    ap.add_argument("--ai", action="store_true", help="aktifkan filter AI di bot live")
    ap.add_argument("--once", action="store_true", help="jalankan satu siklus saja")
    ap.add_argument("--wf", action="store_true", help="sertakan walk-forward di dashboard (lebih lama)")
    ap.add_argument("--out", default="docs/index.html", help="lokasi file dashboard")
    ap.add_argument("--poll", type=int, default=30, help="jeda antar siklus bot (detik)")
    a = ap.parse_args()

    cfg = Config()
    for k in ("symbol", "interval", "days"):
        if getattr(a, k) is not None:
            cfg = replace(cfg, **{k: getattr(a, k)})

    if a.command == "download":
        from data import download
        df = download(cfg)
        print(f"Tersimpan: {len(df)} candle di data/{cfg.symbol}_{cfg.interval}.csv")
    elif a.command == "backtest":
        from backtest import format_metrics, run_backtest, save_equity_chart
        from data import get_data
        df = get_data(cfg, a.demo)
        res = run_backtest(df, cfg)
        print(format_metrics(res.metrics, f"{cfg.symbol} {cfg.interval} (fee {cfg.fee*100:.2f}% + slippage {cfg.slippage*100:.2f}%)"))
        out = BASE_DIR / "reports"
        out.mkdir(exist_ok=True)
        res.trades.to_csv(out / "backtest_trades.csv", index=False)
        if save_equity_chart(res, out / "equity.png", f"{cfg.symbol} {cfg.interval} equity"):
            print("Grafik: reports/equity.png")
        print("Daftar trade: reports/backtest_trades.csv")
    elif a.command == "optimize":
        from backtest import print_walk_forward, walk_forward
        from data import get_data
        df = get_data(cfg, a.demo)
        print("Walk-forward berjalan (bisa 1-3 menit)...")
        print_walk_forward(walk_forward(df, cfg, folds=a.folds))
    elif a.command == "dashboard":
        from dashboard import build
        from data import get_data
        df = get_data(cfg, a.demo)
        out = build(cfg, df, BASE_DIR / a.out, with_wf=a.wf, demo=a.demo)
        print(f"Dashboard dibuat: {out}  (buka dengan klik dua kali file tersebut)")
    elif a.command == "ai-test":
        from ai_filter import evaluate
        from data import get_data
        evaluate(get_data(cfg, a.demo), cfg, a.calls)
    elif a.command == "models":
        from ai_filter import list_models
        print("\n".join(list_models()))
        print("\nIsi GEMINI_MODEL di .env dengan salah satu nama di atas.")
    elif a.command == "trade":
        from trader import run
        run(cfg, a.mode, a.ai, a.poll, a.once)
    elif a.command == "status":
        from trader import status
        status(cfg, a.mode)


if __name__ == "__main__":
    main()
