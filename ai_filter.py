"""Filter AI opsional (Gemini, tier gratis). AI hanya BOLEH menyetujui/menolak sinyal dari aturan,
dan hasilnya harus diuji dulu (perintah ai-test) sebelum dipercaya."""
import hashlib
import json
import os
import re
import time

import numpy as np
import pandas as pd
import requests

from backtest import run_backtest
from config import BASE_DIR
from strategy import add_features

API = "https://generativelanguage.googleapis.com/v1beta"
CACHE_FILE = BASE_DIR / "data" / "ai_cache.json"

PROMPT = (
    "Kamu adalah risk filter untuk bot trading spot long-only. Strategi dasar: beli pullback dalam tren naik "
    "(harga di atas EMA lambat, RSI naik kembali). Tugasmu: menilai apakah sinyal beli ini sebaiknya "
    "DISETUJUI atau DITOLAK berdasarkan data berikut. Jangan berasumsi ada berita atau data lain. "
    "Balas HANYA JSON: {\"approve\": true/false, \"confidence\": angka 0-1, \"reason\": \"maks 20 kata\"}.\n"
    "DATA: "
)


def model_name():
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def _key():
    k = os.getenv("GEMINI_API_KEY")
    if not k:
        raise RuntimeError("GEMINI_API_KEY belum diisi. Isi di file .env")
    return k


def list_models():
    """Daftar model yang tersedia untuk API key kamu (nama model sering berubah)."""
    r = requests.get(f"{API}/models?pageSize=100", headers={"x-goog-api-key": _key()}, timeout=30)
    r.raise_for_status()
    return [m["name"].replace("models/", "") for m in r.json().get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])]


def snapshot(d, i, n=12):
    """Ringkasan kondisi pasar sampai candle i saja (tanpa data masa depan)."""
    row = d.iloc[i]
    c = d["close"]
    pct = lambda k: round(float((c.iloc[i] / c.iloc[i - k] - 1) * 100), 2)
    return {
        "time": str(row["open_time"]), "close": round(float(row["close"]), 2),
        "ema_fast": round(float(row["ema_fast"]), 2), "ema_slow": round(float(row["ema_slow"]), 2),
        "rsi": round(float(row["rsi"]), 1), "atr_pct": round(float(row["atr"] / row["close"] * 100), 3),
        "dist_to_ema_slow_pct": round(float((row["close"] / row["ema_slow"] - 1) * 100), 2),
        "ret_1_pct": pct(1), "ret_6_pct": pct(6), "ret_24_pct": pct(24),
        "last_closes": [round(float(x), 2) for x in c.iloc[i - n + 1:i + 1]],
    }


def _load_cache():
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def ask(snap):
    """Tanya Gemini. Hasil di-cache supaya kuota gratis tidak terbuang."""
    cache = _load_cache()
    key = hashlib.sha1((model_name() + json.dumps(snap, sort_keys=True)).encode()).hexdigest()
    if key in cache:
        return cache[key]
    body = {"contents": [{"parts": [{"text": PROMPT + json.dumps(snap)}]}],
            "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"}}
    url = f"{API}/models/{model_name()}:generateContent"
    for attempt in range(5):
        r = requests.post(url, headers={"x-goog-api-key": _key(), "Content-Type": "application/json"},
                          json=body, timeout=60)
        if r.status_code in (429, 503):
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code == 404:
            raise RuntimeError(f"Model '{model_name()}' tidak ditemukan. Jalankan: python main.py models, "
                               f"lalu isi GEMINI_MODEL di .env")
        r.raise_for_status()
        break
    else:
        raise RuntimeError("Gemini terus menolak (kuota gratis habis?). Coba lagi nanti.")
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    m = re.search(r"\{.*\}", text, re.S)
    out = json.loads(m.group(0)) if m else {"approve": False, "confidence": 0, "reason": "respons tidak valid"}
    out = {"approve": bool(out.get("approve")), "confidence": float(out.get("confidence", 0) or 0),
           "reason": str(out.get("reason", ""))[:200]}
    cache[key] = out
    CACHE_FILE.parent.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache), encoding="utf-8")
    time.sleep(float(os.getenv("GEMINI_DELAY_S", "4")))
    return out


def evaluate(df, cfg, calls=30):
    """Apakah filter AI memperbaiki hasil? Ambil sampel trade dari backtest, tanya AI pada saat sinyal
    (tanpa melihat hasil), lalu bandingkan hasil nyata trade yang disetujui vs ditolak."""
    res = run_backtest(df, cfg)
    tr = res.trades
    if tr.empty:
        print("Tidak ada trade untuk dievaluasi.")
        return
    d = add_features(df.reset_index(drop=True), cfg)
    idx = np.unique(np.linspace(0, len(tr) - 1, min(calls, len(tr))).astype(int))
    rows = []
    for n, k in enumerate(idx, 1):
        t = tr.iloc[k]
        v = ask(snapshot(d, int(t["sig_i"])))
        rows.append(dict(time=t["entry_time"], approve=v["approve"], conf=v["confidence"],
                         net_ret=t["net_ret"], reason=t["reason"], why=v["reason"]))
        print(f"[{n}/{len(idx)}] {t['entry_time']:%Y-%m-%d %H:%M}  AI={'YA ' if v['approve'] else 'TIDAK'}  "
              f"hasil={t['net_ret']*100:+.2f}% ({t['reason']})")
    r = pd.DataFrame(rows)
    print("\n=== Ringkasan filter AI (rata-rata return bersih per trade) ===")
    print(f"Semua sampel ({len(r)}) : {r.net_ret.mean()*100:+.2f}%")
    for flag, name in ((True, "Disetujui AI"), (False, "Ditolak AI  ")):
        s = r[r.approve == flag]
        print(f"{name} ({len(s):>3}) : {s.net_ret.mean()*100:+.2f}%" if len(s) else f"{name} (  0) : -")
    print("Catatan: sampel kecil (puluhan trade) TIDAK signifikan secara statistik. "
          "Pakai AI hanya jika konsisten lebih baik pada sampel besar.")
    out = BASE_DIR / "reports"
    out.mkdir(exist_ok=True)
    r.to_csv(out / "ai_test.csv", index=False)
