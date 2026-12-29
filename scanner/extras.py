"""«Fuera del Top»: resultados con cierre fuerte que pasan los filtros pero no caben en el Top 10.

En los días fuertes de resultados pasan los filtros 40-150 acciones y el Top solo enseña 10 (auditoría
29-dic: 1.465 pasaron, 440 guardadas). Aquí se recogen las demás que cumplen la base de las reglas ⭐
(resultados + cierre ≥80% + subida <25%); la web filtra después con las reglas guardadas de cada uno.

Van APARTE a propósito (extras.json, no history.json): no tocan el Top, ni sus estadísticas, ni el
semáforo. Son para papel hasta comprobar que rinden como las del Top.
"""
import json

from . import catalysts, config

EXTRAS_FILE = config.DATA_DIR / "extras.json"
MIN_CLOSE = 0.80
MAX_CHANGE = 24.99
MAX_CHECKS = 60  # cuántas de fuera de la lista corta se comprueban en el calendario de resultados
MAX_NEWS = 40    # ... y a cuántas de ellas se les buscan noticias (tiempo del robot)


def load() -> list[dict]:
    if EXTRAS_FILE.exists():
        return json.loads(EXTRAS_FILE.read_text(encoding="utf-8"))["picks"]
    return []


def save(picks: list[dict]) -> None:
    EXTRAS_FILE.write_text(json.dumps({"picks": picks}, indent=1, ensure_ascii=False), encoding="utf-8")


def numbers_ok(r: dict) -> bool:
    return (r.get("close_strength") or 0) >= MIN_CLOSE and r["change_pct"] <= MAX_CHANGE


def just_reported(r: dict) -> bool:
    """¿Acaba de presentar resultados? Se mira el calendario ANTES de buscar noticias (más barato)."""
    timing, _ = catalysts.earnings_timing(r["earnings_ts"], r["market_date"])
    if timing:
        return timing == "reported"
    # Yahoo suele adelantar la fecha al trimestre siguiente nada más publicar
    report = catalysts.last_report(r["symbol"], r["market_date"])
    lag = catalysts.sessions_since(report, r["market_date"])
    r["reaction_report"] = report if lag == 0 else None  # así classify_full no repite la consulta
    return lag is not None and lag <= 1


def select(candidates: list[dict], shortlist: list[dict], top: list[dict], analyze) -> list[dict]:
    """`candidates`: todas las que pasan filtros, de mejor a peor nota previa. `shortlist`: las ya analizadas.
    `analyze(r)` busca noticias, clasifica y puntúa. Devuelve las de fuera del Top, de mejor a peor nota."""
    in_top = {r["symbol"] for r in top}
    analyzed = {r["symbol"] for r in shortlist}
    rest = [r for r in candidates if r["symbol"] not in analyzed and numbers_ok(r)][:MAX_CHECKS]
    for r in [r for r in rest if just_reported(r)][:MAX_NEWS]:
        analyze(r)
        analyzed.add(r["symbol"])
    out = [r for r in candidates if r["symbol"] in analyzed and r["symbol"] not in in_top
           and numbers_ok(r) and r["catalyst"]["type"] in catalysts.EARNINGS_KINDS]
    return sorted(out, key=lambda r: r["score"], reverse=True)
