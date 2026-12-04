# Quant Bot - riset & belajar trading kuantitatif (gratis)

Alur: **data Binance -> sinyal berbasis aturan -> manajemen risiko -> backtest (fee+slippage) -> walk-forward
-> (opsional) filter AI Gemini -> paper trading / testnet -> notifikasi Telegram.**

> Ini alat riset, bukan jaminan profit. Hasil backtest tidak menjamin hasil live. Jangan pakai uang yang
> tidak sanggup hilang. Bot ini TIDAK diuji dengan uang sungguhan.

## Instalasi (Windows PowerShell)
    cd C:\trading-bot\quant-bot
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    pip install matplotlib        # opsional, untuk grafik equity
    copy .env.example .env        # lalu isi .env bila perlu

## Perintah
| Perintah | Fungsi |
|---|---|
| `python main.py backtest --demo` | Uji alat dengan data tiruan (tanpa internet) |
| `python main.py backtest` | Backtest data Binance asli (default BTCUSDT 1h, 365 hari) |
| `python main.py optimize` | Walk-forward: cari parameter di data lama, uji di data baru |
| `python main.py dashboard --wf` | Buat halaman web `docs/index.html` (grafik, entry, SL/TP, status sinyal) |
| `python main.py ai-test --calls 30` | Uji apakah filter AI memperbaiki hasil |
| `python main.py models` | Daftar model Gemini yang tersedia untuk API key kamu |
| `python main.py trade --mode paper` | Bot simulasi (uang tidak nyata) |
| `python main.py trade --mode testnet` | Order sungguhan di Binance Testnet (uang palsu) |
| `python main.py status` | Lihat equity & posisi bot |

Opsi umum: `--symbol ETHUSDT --interval 4h --days 730`

## Struktur
- `config.py` semua parameter | `data.py` unduh data | `strategy.py` indikator, sinyal, position sizing
- `backtest.py` mesin backtest + walk-forward | `ai_filter.py` filter Gemini | `trader.py` bot live
- `main.py` CLI | hasil: `reports/`, log trade: `logs/trades.csv`, status bot: `state/`

## Cara membaca hasil
- **Profit factor > 1.3, Sharpe > 1, drawdown yang sanggup kamu tahan** adalah titik awal, bukan bukti.
- Di `optimize`, **percayai kolom OOS**. Jika IS bagus tapi OOS jelek = overfitting.
- Bandingkan selalu dengan buy & hold. Strategi yang rata-rata hanya 10% waktu di pasar bisa wajar kalah return, tapi harus unggul di drawdown.

## Batasan yang perlu kamu ketahui
- SL/TP dipantau bot (polling), bukan order OCO di exchange. Jika bot mati, posisi tidak terlindungi.
- Long-only spot (tanpa short/leverage). Satu posisi pada satu waktu. Satu simbol.
- Testnet memakai harga testnet untuk eksekusi tetapi candle dari pasar asli, sehingga bisa ada selisih kecil.

## Dashboard web (seperti halaman GitHub Pages)
Lokal: `python main.py dashboard --wf`, lalu klik dua kali `docs\index.html`.

Online gratis dan update otomatis tiap jam (GitHub Pages + GitHub Actions):
1. Buat repo publik baru di GitHub, lalu upload isi folder ini (file `.env` tidak ikut, sudah di `.gitignore`).
2. Settings > Pages > Source: *Deploy from a branch*, Branch: `main`, folder: `/docs`.
3. Settings > Actions > General > Workflow permissions: *Read and write permissions*.
4. Tab Actions > update-dashboard > Run workflow. Setelah selesai, buka `https://USERNAME.github.io/NAMA-REPO/`.

Jika server GitHub (di AS) tidak bisa mengakses Binance, `data.py` otomatis mencoba sumber cadangan (data-api.binance.vision, api.binance.com, api.binance.us).
