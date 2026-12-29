"""Pruebas de regresión con casos REALES corregidos en las auditorías.

Ejecutar:  python -m unittest discover tests
Si cambias el clasificador o el filtro de titulares y algo de aquí falla, has roto un caso que ya funcionaba.
"""
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from scanner import extras
from scanner.catalysts import classify, classify_full, earnings_timing
from scanner.news import company_names, company_patterns, is_relevant

NY = ZoneInfo("America/New_York")


def ts(s: str) -> int:
    return int(datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=NY).timestamp())


def kind(symbol, name, titles, earnings=None, day="2026-10-20"):
    news = [{"title": t} for t in titles]
    return classify(news, ts(earnings) if earnings else None, day, company_names(symbol, name))["type"]


def cand(sym, close=0.9, change=10.0, score=50.0, reported=True):
    """Candidata del buscador en la sesión del 17-dic, con resultados del 16 tras el cierre (o en febrero)."""
    return {"symbol": sym, "close_strength": close, "change_pct": change, "score": score, "market_date": "2026-12-17",
            "earnings_ts": ts("2026-12-16 16:05" if reported else "2026-12-18 16:05")}


class Extras(unittest.TestCase):
    def pick(self, candidates, shortlist, top, types=None):
        seen = []

        def analyze(r):
            seen.append(r["symbol"])
            r["catalyst"] = {"type": (types or {}).get(r["symbol"], "earnings")}
        for r in shortlist:
            analyze(r)
        seen.clear()
        return [r["symbol"] for r in extras.select(candidates, shortlist, top, analyze)], seen

    def test_only_strong_earnings_outside_top(self):
        a, b, c, d, e = cand("TOP"), cand("OK"), cand("FLOJA", close=.79), cand("LOCA", change=25), cand("CONTR")
        got, seen = self.pick([a, b, c, d, e], [a, b, c, d, e], [a], {"CONTR": "contract"})
        self.assertEqual(got, ["OK"])
        self.assertEqual(seen, [])  # ya estaban analizadas: no se repiten noticias

    def test_beyond_shortlist_needs_recent_report(self):  # la 26.ª en adelante solo si acaba de presentar
        a = cand("TOP")
        rest = [cand("B", score=40), cand("C", score=60), cand("FUTURA", reported=False), cand("FLOJA", close=.5)]
        got, seen = self.pick([a, *rest], [a], [a])
        self.assertEqual(got, ["C", "B"])
        self.assertEqual(seen, ["B", "C"])


class Catalysts(unittest.TestCase):
    def test_target_of_acquisition_is_takeover(self):  # BRZE 20-oct
        self.assertEqual(kind("BRZE", "Braze, Inc.", [
            "Salesforce Agrees to Acquire Braze for $5.66 Billion: BRZE Stock Soars",
            "A tale of two interfaces: Salesforce buys Braze for $US5.66bn"]), "takeover")

    def test_acquirer_is_acquisition(self):  # INTU 15-oct
        self.assertEqual(kind("INTU", "Intuit Inc.", [
            "Intuit to Acquire Sequence to Expand Mid-Market Financial Offerings"]), "acquisition")

    def test_peer_of_deal_is_sector(self):  # KVYO 20-oct
        self.assertEqual(kind("KVYO", "Klaviyo, Inc.", [
            "Klaviyo shares jump 8% as Salesforce moves to acquire rival Braze for $5.7 billion"]), "sector")

    def test_buy_clickbait_is_not_a_deal(self):  # APLD/EFX
        self.assertNotIn(kind("EFX", "Equifax Inc.", [
            "Is It Too Late to Buy Equifax Inc (EFX) After 11.3% Rally?"]), ("acquisition", "takeover"))

    def test_earnings_date_announcement_is_not_results(self):  # HSAI 20-oct
        self.assertEqual(kind("HSAI", "Hesai Group", [
            "Hesai Group to Report Third Quarter 2026 Financial Results on November 10, 2026"],
            earnings="2026-11-10 07:30"), "none")

    def test_raises_outlook_with_word_in_between(self):  # CLF 19-oct
        self.assertEqual(kind("CLF", "Cleveland-Cliffs Inc.", [
            "Cleveland-Cliffs Reports Strong Q3 Results, Raises EBITDA Outlook"],
            earnings="2026-10-19 08:30", day="2026-10-19"), "earnings_guidance")

    def test_rise_before_results_is_pre_earnings(self):  # MEDP 21-oct (resultados tras el cierre)
        self.assertEqual(kind("MEDP", "Medpace Holdings, Inc.", [
            "Medpace Holdings earnings beat by $0.40, revenue topped estimates",
            "Medpace raises 2026 EPS guidance range"],
            earnings="2026-10-21 16:00", day="2026-10-21"), "pre_earnings")

    def test_group_move_is_sector(self):  # Z 15-oct
        self.assertEqual(kind("Z", "Zillow Group, Inc.", [
            "TeraWulf, Opendoor, and Zillow Stocks Surged Today",
            "Here's why Zillow Group, Better Home, and Opendoor stocks are rising today"]), "sector")

    def test_takeover_talks(self):  # CART 26-oct
        self.assertEqual(kind("CART", "Maplebear Inc.", [
            "CART Stock Jumps As DoorDash Acquisition Talks Reportedly Heat Up Toward Possible $17B Deal",
            "Maplebear Jumps 8% on DoorDash Takeover Talks"]), "takeover")

    def test_buyout_offer_beats_author_rating(self):  # LCII 28-oct
        self.assertEqual(kind("LCII", "LCI Industries", [
            "LCI Industries Pops On An Unlikely Buyout Offer (Upgrade) (NYSE:LCII)",
            "Roth MKM Maintains LCI Industries(LCII.US) With Buy Rating, Cuts Target Price to $112"]), "takeover")

    def test_takeover_offer_beats_same_day_earnings(self):  # RYTM 4-nov
        self.assertEqual(kind("RYTM", "Rhythm Pharmaceuticals, Inc.", [
            "AstraZeneca made $10 billion offer for obesity drugmaker Rhythm, sources say",
            "AstraZeneca Weighs Roughly $10 Billion Takeover of Rhythm Pharmaceuticals, Sending Shares Up 28%",
            "Rhythm Pharmaceuticals Q3 2026 Earnings Call Transcript"],
            earnings="2026-11-04 08:30", day="2026-11-04"), "takeover")

    def test_second_bidder_is_takeover(self):  # RYTM 6-nov
        self.assertEqual(kind("RYTM", "Rhythm Pharmaceuticals, Inc.", [
            "Rhythm Pharmaceuticals (RYTM) Shares Rise Amid Reports of Second Bidder Interest"]), "takeover")

    def test_maintained_rating_is_not_an_upgrade(self):
        self.assertNotEqual(kind("CORZ", "Core Scientific, Inc.", [
            "BTIG reiterates Buy rating on Core Scientific, $38 price target"]), "analyst")
        self.assertEqual(kind("TENB", "Tenable Holdings, Inc.", [
            "TENB Maintained by Baird -- Price Target Raised to $50.00"]), "analyst")

    def test_bank_call_is_analyst(self):  # WULF 15-oct
        self.assertEqual(kind("WULF", "TeraWulf Inc.", [
            "Morgan Stanley Call Sends TeraWulf Stock Surging"]), "analyst")

    def test_credit_agreement_is_capital(self):  # CRGY 16-oct
        self.assertEqual(kind("CRGY", "Crescent Energy Company", [
            "Crescent Energy Amends Credit Agreement to Back Devon Eagle Ford Deal"]), "capital")


    def test_options_volume_is_not_a_contract(self):  # MU 23-nov
        self.assertNotEqual(kind("MU", "Micron Technology, Inc.", [
            "Micron Technology Options Spot-On: On November 23rd, 1.42 Million Contracts Were Traded, With 4.01 Million Open Interest",
            "Micron (NASDAQ:MU) Stock Soars Nearly 20% as Nvidia's Comeback Sparks AI Memory Rally",
            "Why Is Micron (MU) Stock Soaring Today? Nvidia's CEO Return Lifts Chip Stocks"], day="2026-11-23"), "contract")

    def test_insider_buying_is_not_an_acquisition(self):  # HUBS 16-nov, SKHY 23-nov
        self.assertNotEqual(kind("HUBS", "HubSpot, Inc.", [
            "HubSpot co-founder Brian Halligan buys $5 million of stock days after returning as CEO",
            "HubSpot CEO Buys $5M of Stock, Will Pay HubSpot $450K"], day="2026-11-16"), "acquisition")

    def test_director_rsus_are_not_a_takeover(self):  # AMTM 24-nov
        self.assertNotIn(kind("AMTM", "Amentum Holdings, Inc.", [
            "Stephen A. Arnette Acquires 40,677 RSUs at Amentum Holdings (NYSE:AMTM)",
            "Amentum Stock Jumps 20% as First Buyback of Up to $500 Million Overshadows Revenue Miss"], day="2026-11-24"),
            ("takeover", "acquisition"))

    def test_upgrade_servers_is_not_analyst(self):  # DELL 23-nov
        self.assertNotEqual(kind("DELL", "Dell Technologies Inc.", [
            "Dell Technologies: Earnings Growth Extends Beyond AI as Enterprises Upgrade Servers and Storage"],
            day="2026-11-23"), "analyst")

    def test_top_year_pick_is_analyst(self):  # SHOP 11-dic
        self.assertEqual(kind("SHOP", "Shopify Inc.", [
            "Shopify Soars 10% on JPMorgan's Top 2027 Pick as Meta's Muse Tops EU App Charts"],
            day="2026-12-11"), "analyst")


    def test_audit_20dec_headlines(self):
        for sym, name, title, day, want in (
            ("PRM", "Perimeter Group Inc", "Perimeter Group stock rises on SmallCap 600 addition", "2026-12-14", "corporate"),
            ("BHF", "Brighthouse Financial, Inc.", "Brighthouse Financial (BHF) Restarts Sale Process as Shares Jump 9%", "2026-12-14", "takeover"),
            ("ORKA", "Oruka Therapeutics, Inc.", "Oruka Therapeutics (NASDAQ:ORKA) in Focus: Shares Gain 15% on Psoriasis Data, Above Offering Price", "2026-12-16", "fda"),
            ("TRMB", "Trimble Inc.", "Trimble Shares Rise After Agreement to Sell Transportation & Logistics Segment for $2.2 Billion", "2026-12-16", "corporate"),
        ):
            with self.subTest(sym):
                self.assertEqual(kind(sym, name, [title], day=day), want)

    def test_audit_22dec_headlines(self):
        for title in ("Why Is AST SpaceMobile (NASDAQ:ASTS) Stock Surging Today? AT&T, Verizon and T-Mobile Pick Satellite Partner",
                      "AST SpaceMobile Lands AT&T/T-Mobile/Verizon D2D Deal"):
            with self.subTest(title):
                self.assertEqual(kind("ASTS", "AST SpaceMobile, Inc.", [title], day="2026-12-21"), "contract")
        self.assertNotEqual(kind("RIVN", "Rivian Automotive, Inc.", [  # compara dos empresas, no es un analista
            "Rivian Will Outperform Lucid in 2027, and Its Homegrown AI Chip Is the Big Reason Why"], day="2026-12-21"), "analyst")

    def test_audit_29dec_headlines(self):
        for sym, name, title, day, want in (
            ("SA", "Seabridge Gold Inc.", "Seabridge Gold jumps 12% as British Columbia restores key mining approval", "2026-12-23", "corporate"),
            ("FLO", "Flowers Foods, Inc.", "Activist Investor Hestia Urges Board Changes at Flowers Foods", "2026-12-22", "corporate"),
            ("XIFR", "XPLR Infrastructure, LP", "XPLR Infrastructure agrees to $11 cash buyout", "2026-12-24", "takeover"),
            ("UUUU", "Energy Fuels Inc.", "Why Energy Fuels (UUUU) Stock Is Up Today: China Rare-Earth Export Ban Report", "2026-12-23", "sector"),
            ("AGLT", "Agility Robotics, Inc.", "AGLT Stock Jumps on $300M Digit 5 Robot Orders", "2026-12-24", "contract"),
            ("MLYS", "Mineralys Therapeutics, Inc.", "Mineralys Therapeutics wins FDA approval for blood pressure pill Lohypto", "2026-12-21", "fda"),
        ):
            with self.subTest(sym):
                self.assertEqual(kind(sym, name, [title, title], day=day), want)

    def test_reaction_session_is_earnings(self):  # ORCL 15-dic: resultados del 14 tras el cierre
        r = {"symbol": "ORCL", "news": [{"title": "Head In The Cloud, As Everything Else Contracts For Oracle (NYSE:ORCL)"}],
             "earnings_ts": None, "market_date": "2026-12-15", "reaction_report": "2026-12-14T16:00:00-05:00"}
        self.assertEqual(classify_full(r, company_names("ORCL", "Oracle Corporation"))["type"], "earnings")

    def test_old_results_are_not_todays_catalyst(self):  # CRWD 30-nov (resultados del 23-nov)
        news = [{"title": "CrowdStrike Q3 ARR Rises 27% as Cash Flow Hits Record"},
                {"title": "CrowdStrike's Quarter Was Strong. I'd Still Pass At $217"}]
        c = classify(news, None, "2026-11-30", company_names("CRWD", "CrowdStrike Holdings, Inc."), "2026-11-23T05:00:00-05:00")
        self.assertNotIn(c["type"], ("earnings", "earnings_guidance"))
        c = classify(news, None, "2026-11-24", company_names("CRWD", "CrowdStrike Holdings, Inc."), "2026-11-23T16:05:00-05:00")
        self.assertIn(c["type"], ("earnings", "earnings_guidance"))


class EarningsTiming(unittest.TestCase):
    def test_sessions_since(self):
        from scanner.catalysts import sessions_since
        self.assertEqual(sessions_since("2026-11-23T05:00:00-05:00", "2026-11-23"), 0)  # antes de abrir
        self.assertEqual(sessions_since("2026-11-20T16:05:00-05:00", "2026-11-23"), 0)  # viernes tras el cierre -> lunes
        self.assertEqual(sessions_since("2026-11-23T05:00:00-05:00", "2026-11-30"), 5)

    def test_timing(self):
        self.assertEqual(earnings_timing(ts("2026-10-20 08:30"), "2026-10-20")[0], "reported")   # antes de abrir
        self.assertEqual(earnings_timing(ts("2026-10-19 16:00"), "2026-10-20")[0], "reported")   # ayer tras el cierre
        self.assertEqual(earnings_timing(ts("2026-10-20 16:00"), "2026-10-20")[0], "upcoming")   # hoy tras el cierre
        self.assertEqual(earnings_timing(ts("2026-10-22 08:30"), "2026-10-21")[0], "upcoming")   # TTMI
        self.assertIsNone(earnings_timing(ts("2027-01-20 15:00"), "2026-10-22")[0])


class AllTimeHigh(unittest.TestCase):
    def test_buckets(self):
        from scanner.ath import classify as ath_classify
        self.assertEqual(ath_classify(-1.8, True), "new_ath")    # CART: nuevo máximo intradía
        self.assertEqual(ath_classify(-3.3, False), "near")      # CSX
        self.assertEqual(ath_classify(-25.7, False), "mid")      # SPOT
        self.assertEqual(ath_classify(-63.6, False), "rebound")  # POOL


class Quality(unittest.TestCase):
    """Nota de calidad con cuentas inventadas (no depende de Yahoo)."""
    BASE = dict(revenue=1000, gross_profit=600, operating_income=250, net_income=200, ebitda=300,
                total_assets=2000, current_assets=800, current_liabilities=400, long_term_debt=300,
                total_debt=400, cash=500, equity=1200, shares=100, ocf=260, fcf=220)

    def year(self, **kw):
        return {**self.BASE, **kw}

    def test_strong_company_is_A(self):
        from scanner.fundamentals import quality
        y0 = self.year(revenue=1200, gross_profit=750, net_income=260, ocf=320, total_assets=2100)
        y1 = self.year(long_term_debt=350, current_assets=700)
        q = quality([y0, y1], {})
        self.assertEqual(q["grade"], "A")
        self.assertGreaterEqual(q["piotroski"]["score"], 7)

    def test_loss_making_cash_burner_is_C(self):
        from scanner.fundamentals import quality
        y0 = self.year(revenue=900, gross_profit=200, operating_income=-150, net_income=-200, ebitda=-100,
                       ocf=-120, fcf=-180, total_debt=900, cash=100, shares=130)
        q = quality([y0, self.year()], {})
        self.assertEqual(q["grade"], "C")

    def test_bank_without_margins_still_graded_with_available_data(self):
        from scanner.fundamentals import quality
        y0 = self.year(gross_profit=None, operating_income=None, current_assets=None, current_liabilities=None)
        q = quality([y0, self.year(gross_profit=None, current_assets=None, current_liabilities=None)], {})
        self.assertIsNotNone(q["grade"])
        self.assertTrue(any(d["ok"] is None for d in q["details"]))  # criterios sin datos marcados como no evaluados

    def test_no_statements_no_grade(self):
        from scanner.fundamentals import quality
        self.assertIsNone(quality([], {})["grade"])


class Headlines(unittest.TestCase):
    def test_generic_names_drop_junk(self):
        pool = company_patterns("POOL", "Pool Corporation")
        self.assertFalse(is_relevant("NFL Survivor Pool Picks: Week 7 Targets and Avoids (2026)", pool))
        self.assertFalse(is_relevant("76-year-old Bethel volunteer works to rebuild town pool", pool))
        noble = company_patterns("NE", "Noble Corporation plc")
        self.assertFalse(is_relevant("Form 8K Barnes & Noble Education Inc For: 23 October", noble))
        kyiv = company_patterns("KYIV", "Kyivstar Group Ltd.")
        self.assertFalse(is_relevant("Zorya - Kryvbas, 2026: watch sports online in high quality on Kyivstar TV", kyiv))

    def test_distinctive_names_keep_news(self):
        self.assertTrue(is_relevant("MiniMed Completes Separation From Medtronic",
                                    company_patterns("MMED", "MiniMed Group, Inc.")))
        self.assertTrue(is_relevant("Why Biohaven Catapulted 25%", company_patterns("BHVN", "Biohaven Ltd.")))
        self.assertTrue(is_relevant("Blackstone Q3 Profit Falls as Higher Rates Slow Dealmaking",
                                    company_patterns("BX", "Blackstone Inc.")))

    def test_short_tickers_need_market_format(self):
        r = company_patterns("R", "Ryder System, Inc.")
        self.assertTrue(is_relevant("Shares of (NYSE:R) climb after earnings", r))
        self.assertFalse(is_relevant("R&D spending rises across the industry", r))


if __name__ == "__main__":
    unittest.main()
