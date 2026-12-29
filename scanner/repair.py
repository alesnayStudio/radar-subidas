"""Mantenimiento: python -m scanner.repair 2026-12-02

Arregla un día publicado con el mercado ABIERTO (market_state "REGULAR", datos a medias) cuando el robot
no pudo volver a escanearlo tras el cierre (GitHub se saltó las ejecuciones). La lista de acciones no se
puede rehacer (el buscador de Yahoo solo da el momento actual), pero sí sus números: precio de cierre,
subida, hueco, cierre en el rango del día y volumen relativo se recalculan con las velas diarias oficiales.
Después ejecuta `python -m scanner.reclassify` para recalcular puntuaciones, rentabilidades y estadísticas.
"""
import json
import sys
from datetime import date, datetime, timedelta, timezone

import yfinance as yf

from . import config, extras, history


def repair(day_str: str) -> None:
    path = config.DAILY_DIR / f"{day_str}.json"
    day = json.loads(path.read_text(encoding="utf-8"))
    if day.get("market_state") != "REGULAR":
        print(f"{day_str} no es provisional ({day.get('market_state')}): nada que arreglar.")
        return
    d = date.fromisoformat(day_str)
    rows = day["top"] + day.get("extras", [])
    syms = [r["symbol"] for r in rows]
    df = yf.download(syms, start=(d - timedelta(days=10)).isoformat(), end=(d + timedelta(days=1)).isoformat(),
                     auto_adjust=False, progress=False, multi_level_index=True)
    df.index = df.index.date
    fixed = {}
    for r in rows:
        s = r["symbol"]
        try:
            o, h, l, c, v = (float(df[k][s].loc[d]) for k in ("Open", "High", "Low", "Close", "Volume"))
            prev = float(df["Close"][s].dropna().loc[:d].iloc[-2])
        except (KeyError, IndexError, ValueError) as e:
            print(f"  {s}: sin vela diaria ({type(e).__name__}), se deja como estaba")
            continue
        old = (r["change_pct"], r["close_strength"], r["rvol"])
        r.update(price=round(c, 2), day_high=round(h, 2), prev_close=round(prev, 2),
                 change_pct=round((c / prev - 1) * 100, 2), gap_pct=round((o / prev - 1) * 100, 2),
                 close_strength=round((c - l) / (h - l), 2) if h > l else 1.0, volume=int(v),
                 rvol=round(v / r["avg_volume"], 2) if r.get("avg_volume") else r["rvol"],
                 dollar_volume=round(v * c), market_state="POST")
        fixed[s] = r
        print(f"  {s:6} subida {old[0]:+.1f} -> {r['change_pct']:+.1f} | cierre en rango {old[1]} -> "
              f"{r['close_strength']} | RVOL {old[2]} -> {r['rvol']}")
    day["market_state"] = "POST"
    day["repaired_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    day["repair_note"] = "Escaneo hecho con el mercado abierto; números corregidos con las velas diarias (la lista es la de ese momento)."
    path.write_text(json.dumps(day, indent=1, ensure_ascii=False), encoding="utf-8")
    latest = config.DATA_DIR / "latest.json"
    if json.loads(latest.read_text(encoding="utf-8")).get("date") == day_str:
        latest.write_text(json.dumps(day, indent=1, ensure_ascii=False), encoding="utf-8")

    h, ex = history.load(), extras.load()
    for p in h + ex:
        r = fixed.get(p["symbol"]) if p["date"] == day_str else None
        if r:
            p.update(price=r["price"], change_pct=r["change_pct"], rvol=r["rvol"],
                     close_strength=r["close_strength"], day_gap=r["gap_pct"])
    history.save(h)
    if ex:
        extras.save(ex)
    print(f"{day_str}: {len(fixed)} de {len(rows)} acciones corregidas. Ahora: python -m scanner.reclassify")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    repair(sys.argv[1])
