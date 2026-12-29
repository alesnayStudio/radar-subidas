"""Clasifica el motivo de la subida a partir de los titulares (reglas por palabras clave, gratis).

Más adelante se puede sustituir/complementar por un LLM; la interfaz (classify) no cambiaría.
"""
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")

CATALYSTS = {
    "earnings_guidance": {
        "label": "Resultados + mejora de previsiones", "quality": 1.0,
        "note": "El catalizador con más continuidad histórica (post-earnings drift).",
    },
    "earnings": {
        "label": "Resultados trimestrales", "quality": 0.85,
        "note": "Mira si además mejoran previsiones: es lo que sostiene la subida.",
    },
    "analyst": {
        "label": "Mejora de analista", "quality": 0.6,
        "note": "Impulso moderado; suele diluirse si no hay más noticias.",
    },
    "contract": {
        "label": "Contrato / alianza", "quality": 0.6,
        "note": "Valora el tamaño del contrato frente a los ingresos de la empresa.",
    },
    "fda": {
        "label": "Biotech / FDA / ensayo", "quality": 0.5,
        "note": "Muy volátil: puede revertir con fuerza.",
    },
    "corporate": {
        "label": "Evento corporativo (índice, spin-off, activista, permiso)", "quality": 0.5,
        "note": "Flujos de fondos que compran o venden por obligación: el efecto suele ser temporal.",
    },
    "sector": {
        "label": "Movimiento sectorial / macro", "quality": 0.4,
        "note": "Sube con su sector; depende del contexto general.",
    },
    "acquisition": {
        "label": "Compra / fusión con otra empresa", "quality": 0.5,
        "note": "El mercado premia la operación; vigila cómo se financia y si la aprueban reguladores.",
    },
    "capital": {
        "label": "Financiación / recompra", "quality": 0.45,
        "note": "Mejora del balance o recompra de acciones: impulso limitado salvo que cambie la tesis.",
    },
    "takeover": {
        "label": "OPA / la compran", "quality": 0.3,
        "note": "Si la compran, el precio se queda pegado al de la oferta: poco recorrido.",
    },
    "pre_earnings": {
        "label": "Subida antes de resultados", "quality": 0.15,
        "note": "Aún no ha presentado resultados: el día que los publique puede moverse ±10-20% en cualquier sentido.",
    },
    "none": {
        "label": "Sin noticia clara", "quality": 0.1,
        "note": "Precaución: subida sin catalizador identificable.",
    },
}

PATTERNS = {
    "earnings_guidance": r"(raise[sd]?|lifts?|boosts?|hikes?|ups|upgrade[sd]?|increases?|upbeat|strong|above-consensus)\s+(its\s+)?([\w-]+\s+){0,2}(guidance|outlook|forecast)",  # "raises 2027 EBITDA outlook"
    "earnings": r"\bearnings\b|\bresults\b|\bquarterly\b|\bq[1-4]\b|\beps\b|\bbeats?\b|tops?\s+(estimates|expectations|forecasts)|same-store sales|(revenue|sales|profit)s?\s+(beat|jump|surge|soar|rise|top|climb)",
    # Objetivo de una OPA (la compran a ella): sube hasta el precio ofrecido y se queda ahí
    "takeover": r"take[- ]private|go(ing|es)? private|to be (acquired|bought)|agrees? to be (acquired|bought)|acquired by|buyout (offer|deal|bid)|takeover (bid|offer)|tender offer|receives? .{0,30}(offer|bid|proposal)|explor\w+ (a )?sale|(reinstat|restart|resum)\w* .{0,15}sale process"
                # "DoorDash Takeover Talks", "CD&R, GTCR Weigh Record-Scale Buyout", "Unlikely Buyout Offer"
                r"|(takeover|acquisition|buyout|merger|sale) talks|(takeover|buyout) (interest|approach|proposal)"
                r"|(weigh|explor|consider)\w* .{0,25}(buyout|takeover|take-private|sale of)|take-private bid|buyout offer"
                # "AstraZeneca made $10 billion offer for Rhythm", "Second Bidder Interest"
                r"|\b(offer|bid|proposal) (for|to buy)\b|(second|rival|another|new) (bidder|suitor|offer)|bidder interest|bidding war"
                # XIFR 24-dic: "XPLR Infrastructure agrees to $11 cash buyout"
                r"|agree\w* to .{0,30}\bbuyout\b|\b(all-)?cash\b.{0,25}\bbuyout\b",
    # Ella compra a otra o se fusiona
    "acquisition": r"\bacquires?\b|\bto acquire\b|acquisition of|\bmerger\b|\bmerge\b|\bto buy\b|\bbuys\b",
    "capital": r"refinanc|credit (facilit|agreement)|amend\w* .{0,20}credit|term loan|\bbuyback\b|repurchase|special dividend|debt (deal|reduction|paydown)",
    "fda": r"\bfda\b|approv(al|es|ed)|phase\s*(1|2|3|i{1,3})\b|\btrial\b|clinical|topline|breakthrough therapy|\bema\b"
           # "Shares Gain 15% on Psoriasis Data"
           r"|\b(psoriasis|cancer|tumou?r|leukemia|lymphoma|obesity|depression|alzheimer\S*|hair-loss|asthma|eczema)\b.{0,20}\bdata\b",
    "analyst": r"\bupgrad(?!\w* (their |its )?(servers|systems|devices|hardware|infrastructure|networks?|pcs?|fleet)\b)|price target (raise|hike|boost)|raises? (price )?target|initiat\w* (coverage|at)|overweight|(?<!will )(?<!could )(?<!can )\boutperform\b|buy rating|bullish (call|on)|top (\d{4} )?picks?\b"
               # "Morgan Stanley Call Sends TeraWulf Stock Surging", "Goldman says ... mispriced"
               r"|\b(morgan stanley|goldman|jpmorgan|j\.?p\.? ?morgan|bank of america|bofa|citi(group)?|ubs|barclays|wells fargo|jefferies|bernstein|deutsche bank|evercore|piper sandler|raymond james|mizuho|btig|needham|wedbush|oppenheimer|cantor|truist|stifel|hsbc|kepler)\b.{0,40}\b(call|says|sees|names|picks|bullish|upgrade)",
    "contract": r"contract|partnership|partners with|(?<!credit )agreement(?! to sell)|collaborat|awarded|\border\b|deal with|selected (by|as)"
                # "AT&T, Verizon and T-Mobile Pick Satellite Partner", "AST SpaceMobile Lands AT&T/T-Mobile/Verizon D2D Deal"
                r"|\bpick(s|ed)?\b.{0,40}\bpartner\b|\b(lands?|inks?|signs?|secures?|wins?)\b.{0,40}\bdeal\b"
                # "AGLT Stock Jumps on $300M Digit 5 Robot Orders", "Humanoid Robot Orders Top $300 Million"
                r"|\$[\d.,]+\s?([mb]|million|billion|bn)\b.{0,25}\borders\b|\borders (top|exceed|surpass)\w* \$",
    "corporate": r"spin-?off|completes? (the )?separation|separation from|begins (trading|operations) as|\bipo\b|trading debut|debut|added to (the )?(s&p|nasdaq|russell)|join(s|ing)? (the )?(s&p|nasdaq-100|russell)|index (inclusion|addition)"
                 r"|(smallcap 600|midcap 400|s&p 500|nasdaq-100) (addition|entry|inclusion|debut)"
                 r"|\b(to sell|sells|selling|sale of)\b.{0,60}\b(segment|division|business|unit)\b"
                 # FLO 22-dic: "Activist Investor Hestia Urges Board Changes"; SA 23-dic: "British Columbia restores key mining approval"
                 r"|\bactivist\b|\b(mining|mine|permit|project)\b.{0,20}\b(approval|approved|certificate)\b",
    "sector": r"sector|(ai|tech|chip|memory|hardware|semiconductor|neocloud|crypto|bank|energy|solar)\w*\s+(\w+\s+)?(rally|rebound|trade|selloff)\b|(market|broad|broader) rally|(lifts?|sparks?|ignites?|boosts?)\s+(\w+\s+){0,2}(stocks|shares|trade|rally)\b|stocks (are )?(rall|surg|jump|soar|ris)\w*|peers|industry|rate cut|tariff|\bfed\b|broader|\brival\b|next (takeover )?target|sympathy"
              # USAR, MP, UUUU 22/28-dic: tierras raras por las restricciones de China
              r"|rare[- ]earths? (stocks|shares)|export (ban|curbs?|restrictions?|controls?)",
}

# Frases de "clickbait" que contienen "buy" pero no hablan de ninguna compra de empresa
# "Maintains Buy rating" no es un cambio de opinión; "(Upgrade)" al final es la nota del autor en Seeking Alpha
_ANALYST_NOISE = re.compile(r"\bmaintain\w*|\breiterat\w*|\((upgrade|downgrade)\)", re.I)
_ANALYST_CHANGE = re.compile(r"\b(raise[sd]?|hikes?|boosts?|lifts?)\b.{0,20}target|\bupgrade[sd]? to\b|target raised", re.I)
_BUY_NOISE = re.compile(
    r"too late to buy|should you buy|(time|stocks?|reasons?|ways) to buy|buy (now|today|the dip)|"
    r"\ba buy\b|worth buying|buy or sell|buy rating|strong buy", re.I)
# "Options Spot-On: ... Contracts Were Traded, With ... Open Interest" habla de opciones, no de un contrato
_CONTRACT_NOISE = re.compile(r"\boptions?\b|contracts? (were )?traded|open interest|weekly recap", re.I)
# "approval" sin nada médico: SA 23-dic (permiso de una mina) salía como biotech
_FDA_NOISE = re.compile(r"\b(mine|mining|permits?|merger|shareholders?|stockholders?|zoning|pipeline project)\b", re.I)
# Comprar materia prima no es comprar una empresa: "Energy Fuels to buy Australian monazite"
_GOODS_BUY = re.compile(r"\b(to buy|buys?|acquires?)\b.{0,30}\b(monazite|ore|concentrate|uranium|lithium|crude|feedstock)\b", re.I)
# Directivos o fondos que compran acciones ("President Buys $1.2 Million in Company Stock", "Cathie Wood Buys $24.7M")
# ... y también "Stephen A. Arnette Acquires 40,677 RSUs at Amentum" (AMTM 24-nov: acciones de un directivo)
_INSIDER_BUY = re.compile(r"\b(buys?|bought|purchases?d?|acquires?|acquired)\b.{0,45}\b(shares|stock|rsus?|stock options)\b|cathie wood|\binsider\b", re.I)
# Titulares que hablan de resultados FUTUROS (fecha, previa) y no de unos resultados publicados
_EARNINGS_NOISE = re.compile(
    r"\bto (report|announce|release|host)\b|will (report|announce|release|consider)|schedul|board meeting|"
    r"ahead of|preview|earnings date|what to (expect|look for|watch)|expectations for|earnings to watch|\btomorrow\b", re.I)
# Conectores que indican que la compra la hace un tercero ("Klaviyo jumps as Salesforce moves to acquire Braze")
_THIRD_PARTY = re.compile(r"\b(as|after|amid|while|following)\b", re.I)
# Los titulares "sectoriales" suelen ser resúmenes de mercado que mencionan a muchas empresas a la vez:
# pesan menos para que no tapen el motivo concreto (ni conviertan en "sector" una subida sin noticia)
WEIGHT = {"sector": 0.6}
_RX = {k: re.compile(v, re.I) for k, v in PATTERNS.items()}


def key_headlines_first(headlines: list[dict], kind: str) -> list[dict]:
    """Reordena: primero los titulares que explican el catalizador detectado, luego el resto."""
    rxs = [_RX[k] for k in ("earnings_guidance", "earnings")] if kind == "earnings_guidance" else (
        [_RX[kind]] if kind in _RX else [])
    if kind in ("takeover", "acquisition"):  # "Salesforce buys Braze" explica la OPA de Braze
        rxs.append(_RX["acquisition"])
    hit = [h for h in headlines if any(rx.search(h["title"]) for rx in rxs)]
    return hit + [h for h in headlines if h not in hit]


def _deal_role(title: str, company: list[re.Pattern] | None) -> str | None:
    """Para un titular de compra/fusión decide el papel de NUESTRA empresa según dónde aparece su nombre:
    'Salesforce buys Braze' -> para Braze es 'takeover' (la compran); para Salesforce, 'acquisition'.
    Devuelve None si el titular no habla de una compra."""
    m = _RX["acquisition"].search(title)
    if not m:
        return None
    if not company:
        return "acquisition"
    hits = [h for rx in company for h in rx.finditer(title)]
    before = [h for h in hits if h.start() < m.start()]
    after = [h for h in hits if h.start() >= m.end()]
    if after and not before:
        return "takeover"
    if before and _THIRD_PARTY.search(title[max(h.end() for h in before):m.start()]):
        return "sector"  # sube por contagio de una operación entre otras empresas
    return "acquisition"


def classify(headlines: list[dict], earnings_ts: int | None, market_date: str | None,
             company: list[re.Pattern] | None = None, last_earnings: str | None = None) -> dict:
    """`company`: patrones con el nombre/ticker de la empresa (news.company_names), para saber si
    en una operación es la compradora o la comprada.
    `last_earnings`: fecha y hora ISO de los últimos resultados publicados (last_report). Si son de hace
    STALE_SESSIONS sesiones o más, los titulares de resultados son antiguos y no explican la subida."""
    scores = {k: 0.0 for k in PATTERNS}
    for i, h in enumerate(headlines):
        w = 1.5 if i < 3 else 1.0  # los titulares más recientes pesan más
        title = h["title"]
        deal_title = _BUY_NOISE.sub(" ", title)
        for k, rx in _RX.items():
            if k in ("earnings", "earnings_guidance") and _EARNINGS_NOISE.search(title):
                continue
            if k == "analyst" and _ANALYST_NOISE.search(title) and not _ANALYST_CHANGE.search(title):
                continue
            if k == "contract" and _CONTRACT_NOISE.search(title):
                continue
            if k == "fda" and _FDA_NOISE.search(title) and not re.search(r"\bfda\b|drug|trial|clinical", title, re.I):
                continue
            if k == "acquisition" and _GOODS_BUY.search(title):
                continue
            if k == "acquisition":
                if _INSIDER_BUY.search(deal_title):
                    continue
                role = _deal_role(deal_title, company)
                if role:
                    scores[role] += w * WEIGHT.get(role, 1.0)
                continue
            if rx.search(title):
                scores[k] += w * WEIGHT.get(k, 1.0)

    timing, _ = earnings_timing(earnings_ts, market_date)
    lag = sessions_since(last_earnings, market_date)
    if timing != "reported" and lag is not None and lag >= STALE_SESSIONS:
        # CRWD 30-nov: resultados del 23-nov; SGI 18-nov: del 9-nov. Rinden como "sin noticia" (auditoría 2-dic)
        scores["earnings"] = scores["earnings_guidance"] = 0
    elif timing is None and lag is not None and lag <= 1:
        timing = "reported"  # Yahoo ya movió la fecha al trimestre siguiente, pero el calendario los confirma
    if timing == "reported":
        # Resultados publicados antes del cierre de la sesión: casi seguro que son el motivo
        scores["earnings"] += 3
    elif timing == "upcoming":
        # Los resultados llegan DESPUÉS de la subida: los titulares de "beat" son de después del cierre
        # o previas. La subida del día no la explican los resultados.
        scores["earnings"] = scores["earnings_guidance"] = 0
    else:
        # Sin fecha cercana: los titulares de "earnings" suelen ser transcripciones antiguas, pesan poco
        scores["earnings"] *= 0.3
        scores["earnings_guidance"] *= 0.3

    if scores["takeover"] >= 1.5:
        # Una oferta de compra concreta manda sobre todo lo demás, también sobre unos resultados del
        # mismo día (RYTM 4-nov: "AstraZeneca made $10 billion offer for Rhythm" subió +28%)
        kind = "takeover"
    elif scores["earnings_guidance"] and scores["earnings"]:
        kind = "earnings_guidance"
    else:
        scores.pop("earnings_guidance")
        # "X to be acquired" también casa con el patrón de compradora: la OPA tiene prioridad
        if scores["takeover"]:
            scores["acquisition"] = 0
        kind = max(scores, key=scores.get)
        if scores[kind] < 1:
            kind = "none"
        if timing == "upcoming" and kind in ("none", "sector"):
            kind = "pre_earnings"

    return {"type": kind, **CATALYSTS[kind], "confidence": round(min(scores.get(kind, 0) / 5, 1), 2)}


STALE_SESSIONS = 3
EARNINGS_KINDS = ("earnings", "earnings_guidance")


def sessions_since(report_iso: str | None, market_date: str | None) -> int | None:
    """Sesiones entre la reacción del mercado a unos resultados y market_date (0 = ese mismo día).
    Publicados antes de la apertura (9:30) -> reacciona ese día; durante o tras la sesión -> el siguiente.
    No descuenta festivos (margen de ±1 sesión, suficiente para STALE_SESSIONS)."""
    if not report_iso or not market_date:
        return None
    t = datetime.fromisoformat(report_iso).astimezone(NY)
    react = t.date() if t.time() < time(9, 30) else t.date() + timedelta(days=1)
    md = date.fromisoformat(market_date)
    if react > md:
        return None
    return int(sum(1 for i in range((md - react).days) if (react + timedelta(days=i)).weekday() < 5))


def last_report(symbol: str, market_date: str) -> str | None:
    """Fecha y hora (ISO, Nueva York) de los últimos resultados publicados hasta el cierre de market_date.
    Yahoo mueve earnings_ts al trimestre siguiente en cuanto se publican; esto mira el calendario pasado."""
    import yfinance as yf  # solo hace falta aquí
    try:
        ed = yf.Ticker(symbol).get_earnings_dates(limit=8)
    except Exception as e:
        print(f"  [resultados {symbol}] {type(e).__name__}: {e}")
        return None
    if ed is None or not len(ed):
        return None
    close = datetime.combine(date.fromisoformat(market_date), time(16, 0), NY)
    past = [t.tz_convert(NY).to_pydatetime() for t in ed.index if t.tz_convert(NY).to_pydatetime() < close]
    return max(past).isoformat() if past else None


def classify_full(r: dict, company: list[re.Pattern] | None) -> dict:
    """Clasifica una candidata y, si sale "resultados" sin resultados en el calendario cercano, consulta
    cuándo fueron los últimos (se guarda en r["last_earnings"] para no repetir la consulta)."""
    c = classify(r["news"], r["earnings_ts"], r["market_date"], company, r.get("last_earnings"))
    if c["type"] in EARNINGS_KINDS and "last_earnings" not in r and \
            earnings_timing(r["earnings_ts"], r["market_date"])[0] != "reported":
        r["last_earnings"] = last_report(r["symbol"], r["market_date"])
        c = classify(r["news"], r["earnings_ts"], r["market_date"], company, r["last_earnings"])
    elif c["type"] not in (*EARNINGS_KINDS, "takeover") and "last_earnings" not in r:
        # Yahoo adelanta earnings_ts al trimestre siguiente nada más publicar: ORCL (15-dic) salió como
        # "contrato" con resultados del 14-dic tras el cierre. Solo cuenta si la sesión es la de reacción.
        if "reaction_report" not in r:
            rep = last_report(r["symbol"], r["market_date"])
            r["reaction_report"] = rep if sessions_since(rep, r["market_date"]) == 0 else None
        if r["reaction_report"]:
            c = classify(r["news"], r["earnings_ts"], r["market_date"], company, r["reaction_report"])
    return c


def earnings_timing(earnings_ts: int | None, market_date: str | None) -> tuple[str | None, str | None]:
    """Sitúa los resultados respecto al CIERRE de la sesión escaneada (16:00 Nueva York):
    'reported' = publicados en los 4 días anteriores al cierre (explican la subida);
    'upcoming' = se publican tras el cierre, en los próximos 5 días (la subida fue ANTES de conocerlos).
    Devuelve (situación, fecha y hora ISO en Nueva York)."""
    if not earnings_ts or not market_date:
        return None, None
    earn = datetime.fromtimestamp(earnings_ts, NY)
    close = datetime.combine(date.fromisoformat(market_date), time(16, 0), NY)
    if close - timedelta(days=4) <= earn < close:
        return "reported", earn.isoformat()
    if close <= earn <= close + timedelta(days=5):
        return "upcoming", earn.isoformat()
    return None, None
