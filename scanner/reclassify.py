"""Mantenimiento: python -m scanner.reclassify

Tras mejorar el clasificador, vuelve a clasificar los días ya guardados usando sus titulares (sin
descargar noticias), para que las estadísticas por catalizador sean coherentes. Mantiene el orden del
ranking que se mostró ese día; solo corrige etiqueta, nota y puntuación. Después recalcula las
rentabilidades pendientes, "Aguantan la subida" del último día y las estadísticas.
"""
import json
import sys
from datetime import date

from . import ath, catalysts, config, extras, fundamentals, history, news, paths, scoring


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    labels: dict[tuple[str, str], dict] = {}
    files = sorted(config.DAILY_DIR.glob("*.json"))
    for f in files:
        day = json.loads(f.read_text(encoding="utf-8"))
        if not day.get("market"):
            day["market"] = history.market_context(date.fromisoformat(day["date"]))
        rows = day["top"] + day.get("extras", [])  # extras: las de fuera del Top (desde el 29-dic)
        if any((r.get("ath") or {}).get("basis") != "splits" for r in rows):  # falta o es de una versión anterior
            aths = ath.ath_info(rows, day["date"])
            for r in rows:
                r["ath"] = aths.get(r["symbol"])
        for r in rows:
            # Nota de calidad: si falta se descarga la ficha; si la ficha guardada se corrigió, se actualiza
            # (sin descargar de nuevo las demás, para no cambiar la nota de días pasados con cuentas nuevas)
            saved = fundamentals.cached(r["symbol"])
            if "quality" not in r or not r["quality"] or (saved and fundamentals.summary(saved) != r["quality"]):
                r["quality"] = fundamentals.summary(saved or fundamentals.get(r["symbol"]))
            old = r["catalyst"]["type"]
            r["news"] = [n for n in r["news"] if news.is_relevant(n["title"], news.company_patterns(r["symbol"], r["name"]))]
            r["catalyst"] = catalysts.classify_full(r, news.company_names(r["symbol"], r["name"]))
            r["news"] = catalysts.key_headlines_first(r["news"], r["catalyst"]["type"])
            timing, at = catalysts.earnings_timing(r["earnings_ts"], r["market_date"])
            r["earnings_event"] = {"timing": timing, "at": at} if timing else None
            r["score"], r["score_parts"] = scoring.score(r, r["catalyst"]["quality"])
            labels[(day["date"], r["symbol"])] = {**r, "_spy": ((day.get("market") or {}).get("SPY") or {}).get("change_pct")}
            if old != r["catalyst"]["type"]:
                print(f"  {day['date']} {r['symbol']:6} {old} -> {r['catalyst']['type']}")
        f.write_text(json.dumps(day, indent=1, ensure_ascii=False), encoding="utf-8")

    h, ex = history.load(), extras.load()
    for p in h + ex:
        r = labels.get((p["date"], p["symbol"]))
        if r:
            p.update(catalyst=r["catalyst"]["type"], catalyst_label=r["catalyst"]["label"], score=r["score"],
                     ath_status=(r.get("ath") or {}).get("status"),
                     pct_from_ath=(r.get("ath") or {}).get("pct_from_ath"),
                     close_strength=r.get("close_strength"), spy_change=r["_spy"],
                     quality=(r.get("quality") or {}).get("grade"),
                     size_pts=(r.get("score_parts") or {}).get("size"), avg_dollar_vol=history._avg_money(r))

    last = files[-1].stem
    h = history.update_returns(h, date.fromisoformat(last))
    history.save(h)
    history.compute_stats(h)
    if ex:
        ex = history.update_returns(ex, date.fromisoformat(last))
        extras.save(ex)
    paths.update(h + ex, date.fromisoformat(last))

    # Rehace "Aguantan la subida" del último día (por si se calculó con la última vela incompleta)
    latest = json.loads(files[-1].read_text(encoding="utf-8"))
    latest["holding_up"] = {**history.holding_up(h, last), "window": config.HOLD_WINDOW}
    for path in (files[-1], config.DATA_DIR / "latest.json"):
        path.write_text(json.dumps(latest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Reclasificados {len(labels)} registros en {len(files)} días; estadísticas recalculadas.")


if __name__ == "__main__":
    main()
