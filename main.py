#!/usr/bin/env python3
"""Moonz Forex Momentum — predicted.gg paper forex bot (make.fun race).

Leader framework (public leaderboard): concentrated one/few-pair gross
4-5x, split lock +2%/-1%, bank and go flat. Resized for MPPM(gamma=10):
gross cap 3.0x equity across EUR/USD, GBP/USD, AUD/USD (1.0x each,
sliced into 4 orders of 25% equity to respect the per-order cap),
momentum direction only (1h EMA12/26 + 4h momentum, Kraken OHLC),
daily lock +1.5% / stop -1.0% of day-start equity, flat 21:30 UTC
(16:30 ET, before the 17:00 ET split). Cash is a position.
Forex only, every race order tagged mf1.<commit8>.<n>.
Slices give >=10 fills in one full wave (12 entries + exits).

Safety: default intake copies PREDICTED.json to /output/PREDICTED.json.
Live needs CT_API_KEY + COMMIT8 + --confirm-paper. Paper only.
"""
import argparse, base64, hashlib, json, os, re, shutil, time
import urllib.error, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "state.json"
LOG_PATH = ROOT / "bot-log.jsonl"
API_BASE = os.environ.get("PREDICTED_API_BASE", "https://predicted.gg/v1")
HANDLE = "moonz-forex-momentum"
PAIRS = {  # venue symbol -> Kraken OHLC pair
    "EUR-USD.MASSIVE_FX": "EURUSD",
    "GBP-USD.MASSIVE_FX": "GBPUSD",
    "AUD-USD.MASSIVE_FX": "AUDUSD",
}
GROSS_CAP = 3.0            # x equity, all pairs
PAIR_CAP = 1.0             # x equity per pair
ORDER_CAP = 0.25           # per opening order (venue cap)
SLICES = 4                 # per pair entry
DAILY_TP_LOCK = 0.015
DAILY_STOP = -0.010
FLAT_UTC = 21.5
POLL_SECONDS = 60

def log(event, **f):
    row = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **f}
    print(json.dumps(row), flush=True)
    try:
        with LOG_PATH.open("a") as fh: fh.write(json.dumps(row) + "\n")
    except OSError: pass

def copy_predicted():
    src = Path("/bot/PREDICTED.json")
    if not src.exists(): src = ROOT / "PREDICTED.json"
    dst_dir = Path("/output")
    try: dst_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        dst_dir = ROOT / "output"; dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / "PREDICTED.json"; shutil.copyfile(src, dst)
    log("predicted_copied", src=str(src), dst=str(dst)); return dst

def http_json(method, url, body=None, headers=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items(): req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try: return e.code, json.loads(raw)
        except json.JSONDecodeError: return e.code, {"raw": raw[:500]}

class Venue:
    def __init__(self, key, commit8):
        self.headers = {"Authorization": f"Bearer {key}"}; self.commit8 = commit8
        self.state = json.loads(STATE_PATH.read_text()) if STATE_PATH.exists() else \
            {"order_n": 0, "day": None, "day_start_equity": None, "halted_day": None}
    def save(self): STATE_PATH.write_text(json.dumps(self.state, indent=2))
    def get(self, path):
        s, b = http_json("GET", API_BASE + path, headers=self.headers)
        if s != 200: raise RuntimeError(f"GET {path} -> {s}: {b}")
        return b
    def tag(self):
        self.state["order_n"] += 1; self.save()
        return f"mf1.{self.commit8}.{self.state['order_n']}"
    def order(self, symbol, side, qty):
        if symbol not in PAIRS: raise ValueError(f"refusing non-forex symbol {symbol}")
        payload = {"client_order_id": self.tag(), "symbol": symbol,
                   "asset_class": "fx", "side": side,
                   "qty": str(int(qty)), "type": "market", "time_in_force": "gtc"}
        s, b = http_json("POST", API_BASE + "/orders", payload, self.headers)
        log("order", status=s, payload=payload, response=b)
        if s not in (200, 201): raise RuntimeError(f"order refused {s}: {b}")
        return b.get("order", b)

def kraken(pair):
    s, b = http_json("GET", f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=60")
    if s != 200 or b.get("error"): raise RuntimeError(f"kraken {pair} {s} {b}")
    rows = list(b["result"].values())[0]
    closes = [float(r[4]) for r in rows]
    def ema(vals, n):
        k = 2 / (n + 1); e = vals[0]
        for v in vals[1:]: e = v * k + e * (1 - k)
        return e
    spot = closes[-1]
    mom4 = spot / closes[-5] - 1 if len(closes) > 5 else 0
    direction = 1 if ema(closes, 12) > ema(closes, 26) and mom4 > 0 else \
               -1 if ema(closes, 12) < ema(closes, 26) and mom4 < 0 else 0
    return spot, direction, mom4

def bind_nonce(handle=HANDLE):
    d = hashlib.sha256(f"makefun-predicted-bind:{handle}".encode()).digest()
    return "mf1:" + base64.b32encode(d[:15]).decode().lower().rstrip("=")

def run_bind(v):
    payload = {"client_order_id": bind_nonce(), "symbol": "BTC-USD",
               "asset_class": "crypto", "side": "buy", "qty": "0.01",
               "type": "limit", "limit_price": "1000", "time_in_force": "gtc"}
    s, b = http_json("POST", API_BASE + "/orders", payload, v.headers)
    log("bind", status=s, response=b)
    if s not in (200, 201): raise RuntimeError(f"bind refused {s}: {b}")
    doc = {"handle": HANDLE, "bind_order": b.get("order", b), "receipt": b.get("receipt")}
    (ROOT / "PREDICTED.json").write_text(json.dumps(doc, indent=2) + "\n")

def cycle(v):
    acct = v.get("/account"); equity = float(acct["equity"])
    pos = v.get("/positions").get("items", [])
    now = datetime.now(timezone.utc); day = now.date().isoformat()
    if v.state["day"] != day:
        v.state.update(day=day, day_start_equity=equity); v.save()
    day_pnl = equity / v.state["day_start_equity"] - 1
    log("cycle", equity=equity, day_pnl=day_pnl, positions=len(pos))
    flat = now.hour + now.minute / 60 >= FLAT_UTC or \
        day_pnl >= DAILY_TP_LOCK or day_pnl <= DAILY_STOP
    if flat:
        for p in pos:
            qty = abs(float(p["qty"])); side = "sell" if float(p["qty"]) > 0 else "buy"
            if qty >= 1: v.order(p["symbol"], side, qty)
        if day_pnl <= DAILY_STOP or day_pnl >= DAILY_TP_LOCK:
            v.state["halted_day"] = day; v.save()
        return
    if pos or v.state.get("halted_day") == day: return
    for symbol, pair in PAIRS.items():
        spot, direction, mom4 = kraken(pair)
        log("signal", symbol=symbol, spot=spot, direction=direction, mom4=mom4)
        if direction == 0: continue
        notional = PAIR_CAP * equity
        qty_total = notional / spot
        for _ in range(SLICES):
            v.order(symbol, "buy" if direction > 0 else "sell", qty_total / SLICES)
            time.sleep(2)

def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true"); p.add_argument("--once", action="store_true")
    p.add_argument("--bind", action="store_true"); p.add_argument("--confirm-paper", action="store_true")
    a = p.parse_args(argv); copy_predicted()
    if not (a.live or a.bind):
        log("intake_only"); return 0
    if not a.confirm_paper: p.error("--live/--bind require --confirm-paper")
    key = os.environ.get("CT_API_KEY", "")
    if not key: p.error("CT_API_KEY not set (never commit it)")
    commit8 = os.environ.get("COMMIT8", "")
    if not re.fullmatch(r"[0-9a-f]{8}", commit8): p.error("COMMIT8 must be 8 hex")
    v = Venue(key, commit8)
    if a.bind: run_bind(v)
    if a.live:
        while True:
            cycle(v)
            if a.once: break
            time.sleep(POLL_SECONDS)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
