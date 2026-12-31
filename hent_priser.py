"""Prisvakt for Bambu Lab P3C.

Kjøres automatisk av GitHub mandag, onsdag og fredag ved første mulighet etter
kl. 22 norsk tid (se .github/workflows/hent-priser.yml). For hver butikk i butikker.json:
  1. leser prisen, førprisen (kampanje) og lagerstatus fra butikkens nettside
  2. regner euro om til kroner med dagens kurs fra Norges Bank
  3. lagrer alt i data/priser.json (nettsiden leser denne filen)
  4. lager et varsel hvis totalprisen er mer enn 10 % lavere enn første pris i butikken
  5. skriver varslene til prisvakt.ics, som Google Kalender abonnerer på
Den ser også etter P3C hos andre norske butikker og sier fra hvis den dukker opp."""
import datetime, html, json, pathlib, re, sys, urllib.error, urllib.request
from zoneinfo import ZoneInfo

MAPPE = pathlib.Path(__file__).parent
DATAFIL = MAPPE / "data" / "priser.json"
KALENDER = MAPPE / "prisvakt.ics"
OSLO = ZoneInfo("Europe/Oslo")
GRENSE = 10  # varsle når prisen er mer enn så mange prosent under første pris
NETTLESER = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


# ---------- Hjelpere ----------

def hent_side(url):
    """Henter en nettside. Gir (adresse vi havnet på, tekst)."""
    req = urllib.request.Request(url, headers={
        "User-Agent": NETTLESER, "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "nb-NO,nb;q=0.9,en;q=0.5"})
    with urllib.request.urlopen(req, timeout=40) as svar:
        return svar.url, svar.read().decode("utf-8", "replace")


def tall(tekst):
    """«14 490,-», «13253», «1 149,50» eller «1149.00» blir til et vanlig tall."""
    t = re.sub(r"[^\d,.]", "", str(tekst).replace(",-", "")).strip(",.")
    desimaler = ""
    m = re.search(r"[.,](\d{1,2})$", t)
    if m:                                   # øre/cent på slutten
        desimaler, t = m.group(1), t[:m.start()]
    t = re.sub(r"[.,]", "", t)
    return float(t + "." + desimaler) if desimaler else (float(t) if t else None)


def ren_tekst(side):
    """Fjerner HTML-koder slik at vi kan lete i den synlige teksten."""
    side = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", side, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", side)))


def euro_kurs():
    """Dagens kurs for 1 euro i kroner fra Norges Bank."""
    url = ("https://data.norges-bank.no/api/data/EXR/B.EUR.NOK.SP"
           "?lastNObservations=1&format=sdmx-json")
    with urllib.request.urlopen(url, timeout=30) as svar:
        d = json.load(svar)
    serie = next(iter(d["data"]["dataSets"][0]["series"].values()))
    verdi = next(iter(serie["observations"].values()))[0]
    dato = d["data"]["structure"]["dimensions"]["observation"][0]["values"][-1]["id"]
    return float(verdi), dato


# ---------- Én leser per butikk (hver butikk viser prisen på sin måte) ----------

def les_3djake(side):
    tekst = ren_tekst(side)
    pris = tall(re.search(r'product:price:amount" content="([\d.]+)', side).group(1))
    m = re.search(r"kr ([\d\s\u00a0]+) kr ([\d\s\u00a0]+) -(\d+)\s?%", tekst)
    forpris = tall(m.group(2)) if m else None
    lager = re.search(r"(På lager fra og med \d+\. \w+|På lager|Ikke på lager|Midlertidig utsolgt|Forhåndsbestill\w*)", tekst)
    return pris, forpris, lager.group(1).strip() if lager else None


def les_polyalkemi(side):
    pris = tall(re.search(r'data-priceincvat="([^"]+)"', side).group(1))
    m = re.search(r'data-priceretail="([^"]*\d[^"]*)"', side)
    forpris = tall(m.group(1)) if m else None
    if "Send meg mail når varen er på lager" in side:
        lager = "Ikke på lager"
    else:
        m = re.search(r"(\d+\s*(?:stk\.?\s*)?på lager|På lager|Bestillingsvare)", ren_tekst(side))
        lager = m.group(1) if m else None
    return pris, forpris, lager


def les_elefun(side):
    pris = tall(re.search(r'prod_price_current">\s*<span>kr </span>\s*([\d.\s]+,-)', side).group(1))
    forpris = None
    m = re.search(r'prod_price_previous" style="([^"]*)".*?prod_price_previousprice">([^<]+)<', side, re.S)
    if m and "hidden" not in m.group(1):
        forpris = tall(m.group(2))
    return pris, forpris, None        # Elefun viser ikke lagerstatus på en måte vi kan lese sikkert


def les_bambu_eu(side):
    priser = [tall(p) for p in re.findall(r'"price"\s*:\s*"?([\d.,]+)', side)]
    pris = min(p for p in priser if p) if priser else None
    return pris, None, None


LESERE = {"3djake": les_3djake, "polyalkemi": les_polyalkemi,
          "elefun": les_elefun, "bambu_eu": les_bambu_eu}


def importavgift(b, beløp):
    """Anslag for norsk merverdiavgift og fortollingsgebyr ved kjøp fra utlandet over 3 000 kr.
    Betales ved levering i Norge. beløp = varepris + frakt i kroner. Gir 0 for norske butikker."""
    imp = b.get("importavgift")
    if not imp:
        return 0
    return round(beløp * imp["mva"] + imp["gebyr"])


def sjekk_butikk(b, kurs):
    """Leser én butikk. Gir en rad med pris, frakt, total osv."""
    rad = {"pris": None, "forpris": None, "lager": None, "kilde": "nettsiden", "feil": None}
    try:
        endelig, side = hent_side(b["url"])
        if "bambulab.com" in b["url"] and "eu.store" not in endelig:
            raise ValueError("butikken sendte oss til en annen lands nettbutikk")
        pris, forpris, lager = LESERE[b["id"]](side)
        if not pris:
            raise ValueError("fant ingen pris på siden")
        rad.update(pris=pris, forpris=forpris, lager=lager)
    except Exception as e:                       # siden kunne ikke leses
        rad["feil"] = f"Kunne ikke lese siden ({e})"
        if b.get("manuell_pris"):
            rad.update(pris=b["manuell_pris"], kilde="manuelt registrert pris")
    if rad["pris"] is None:
        return rad
    faktor = kurs if b.get("valuta") == "EUR" else 1
    rad["valuta"] = b.get("valuta", "NOK")
    rad["pris_original"] = rad["pris"]
    rad["pris"] = round(rad["pris"] * faktor)
    if rad["forpris"]:
        rad["forpris"] = round(rad["forpris"] * faktor)
    rad["kampanje"] = bool(rad["forpris"] and rad["forpris"] > rad["pris"])
    rad["frakt"] = b.get("frakt")
    rad["avgift"] = importavgift(b, rad["pris"] + (rad["frakt"] or 0))
    rad["total"] = rad["pris"] + (rad["frakt"] or 0) + rad["avgift"]
    return rad


VERKTØY_LENKE = r"(?i)p3c[^\"]*printtool[^\"]*0-?(?:dot-)?4"   # «P3C PrintTool 0,4 mm», ikke 2,85 mm


def sjekk_sju(b, rad, kurs):
    """Pris for P3C med 7 verktøy hos én butikk, på to måter:
    A: grunnpakken + 2 løse «P3C PrintTool 0,4 mm / 1,75 mm»
    B: en ferdig pakke med 7 verktøy (Multi-Colorist Combo)."""
    faktor = kurs if b.get("valuta") == "EUR" else 1
    frakt = b.get("frakt") or 0
    sju = {"verktoy_pris": None, "verktoy_lager": None, "verktoy_url": b.get("verktoy_url"),
           "verktoy_status": "Selges ikke her ennå", "vei_a": None,
           "pakke_navn": b.get("pakke7_navn"), "pakke_pris": None, "pakke_kilde": None, "vei_b": None}
    if b.get("verktoy_url"):
        try:
            _, side = hent_side(b["verktoy_url"])
            pris, _, lager = LESERE[b["id"]](side)
            if not pris:
                raise ValueError("fant ingen pris")
            sju.update(verktoy_pris=round(pris * faktor), verktoy_lager=lager, verktoy_status="I salg")
        except Exception as e:
            sju["verktoy_status"] = f"Kunne ikke lese verktøy-siden ({e})"
    elif b.get("verktoy_sok"):
        try:
            _, side = hent_side(b["verktoy_sok"])
            lenker = [l for l in re.findall(r'href="([^"]+)"', side)
                      if re.search(VERKTØY_LENKE, l) and not re.search(r"(?i)2-?(dot-)?85|base|fan", l)]
            if lenker:
                sju["verktoy_status"] = "Har dukket opp"
        except Exception:
            pass
    if b.get("pakke7_manuell_pris"):
        sju.update(pakke_pris=round(b["pakke7_manuell_pris"] * faktor), pakke_original=b["pakke7_manuell_pris"],
                   pakke_kilde="manuelt registrert pris")
    if rad.get("pris") is not None and sju["verktoy_pris"]:
        varer = rad["pris"] + 2 * sju["verktoy_pris"] + frakt
        sju["avgift_a"] = importavgift(b, varer)
        sju["vei_a"] = varer + sju["avgift_a"]
    if sju["pakke_pris"]:
        sju["avgift_b"] = importavgift(b, sju["pakke_pris"] + frakt)
        sju["vei_b"] = sju["pakke_pris"] + frakt + sju["avgift_b"]
    veier = [v for v in (sju["vei_a"], sju["vei_b"]) if v]
    sju["beste"] = min(veier) if veier else None
    sju["beste_vei"] = None if not veier else ("A" if sju["beste"] == sju["vei_a"] else "B")
    return sju


def legg_avgift_på_gamle_priser(b, lagret):
    """Engangsretting (31.12.2026): priser lagret før moms og gebyr ble regnet med for en
    utenlandsk butikk, får anslaget lagt til, så grafen og 10 %-varselet sammenligner likt med likt."""
    if not b.get("importavgift"):
        return
    for p in lagret.get("historikk", []):
        if "avgift" not in p:
            p["avgift"] = importavgift(b, p["pris"] + (p.get("frakt") or 0))
            p["total"] = p["pris"] + (p.get("frakt") or 0) + p["avgift"]
    for p in lagret.get("historikk7", []):
        if "avgift" not in p:   # her lå bare totalen (varer + frakt)
            p["total"] += importavgift(b, p["total"])
            p["avgift"] = True


def lagre_punkt(hist, punkt):
    """Legger til dagens punkt i historikken (erstatter hvis samme dato)."""
    if hist and hist[-1]["dato"] == punkt["dato"]:
        hist[-1] = punkt
    else:
        hist.append(punkt)


def kanskje_varsle(data, butikk_id, navn, url, dato, total, forste, variant=None):
    """Nytt varsel når prisen er mer enn 10 % under første pris, og ikke allerede varslet til denne prisen."""
    fall = round((forste - total) / forste * 100, 1)
    tidligere = [v for v in data["varsler"] if v["butikk_id"] == butikk_id]
    if fall > GRENSE and (not tidligere or tidligere[-1]["total"] != total):
        data["varsler"].append({
            "id": f"{butikk_id}-{dato}", "butikk_id": butikk_id, "butikk": navn, "variant": variant,
            "dato": dato, "kalenderdato": (datetime.date.fromisoformat(dato) + datetime.timedelta(days=1)).isoformat(),
            "total": total, "forste": forste, "fall": round(fall), "url": url})
    return fall


MINSTE_FUNNPRIS = 7000   # Runes regel 31.12: et funn teller bare over 7 000 kr (tilbehør koster mindre)


def pris_etter(tekst):
    """Første pris som står etter et funn, f.eks. «742,00», «14 490,-» eller "price": 14490."""
    m = re.search(r'"price"\s*:\s*"?(\d+(?:\.\d+)?)'
                  r'|(?<![\d.,])(\d{1,3}(?:[ .\u00a0]\d{3})*|\d+)(?:,\d{2}|,-)(?![\d])', tekst)
    if not m:
        return None
    return float(m.group(1)) if m.group(1) else tall(m.group(0))


def let_etter_nye(kandidater, kjente):
    """Ser etter P3C i søket hos andre norske butikker. Bare varer over 7 000 kr teller."""
    funn = {}
    for navn, url in kandidater.items():
        if navn in kjente:
            continue
        try:
            _, side = hent_side(url)
            # en produktlenke eller et produktnavn med «p3c» i, men ikke selve søkelenken og ikke tilbehør
            # (f.eks. «dyse for Bambu Lab H3C og P3C»)
            tilbehor = r"(?i)search|sok|[?&]s?q=|query=|for-|hotend|dyse|nozzle|plate|vifte|fan|sock|reservedel|tool|filament|kabel|deler"
            steder = [m.start() for m in re.finditer(r'href="([^"]+)"', side)
                      if "p3c" in m.group(1).lower() and not re.search(tilbehor, m.group(1))]
            steder += [m.start() for m in re.finditer(r'"name"\s*:\s*"([^"]*P3C[^"]*)"', side)
                       if not re.search(tilbehor, m.group(1))]
            # prisen som står like etter hvert treff (før neste treff)
            steder.sort()
            priser = []
            for i, start in enumerate(steder):
                slutt = min(steder[i + 1] if i + 1 < len(steder) else len(side), start + 3000)
                pris = pris_etter(ren_tekst(side[start:slutt]) if "<" in side[start:slutt] else side[start:slutt])
                if pris:
                    priser.append(pris)
            store = [p for p in priser if p >= MINSTE_FUNNPRIS]
            if store:
                funn[navn] = {"status": "funnet", "sok": url, "pris": round(min(store))}
            else:
                funn[navn] = {"status": "ikke funnet", "sok": url}
                if priser:
                    funn[navn]["merknad"] = f"bare tilbehør (høyeste pris {round(max(priser))} kr)"
        except Exception as e:
            funn[navn] = {"status": f"kunne ikke sjekke ({e})", "sok": url}
    return funn


# ---------- Kalender ----------

def lag_ics(varsler):
    linjer = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//enur//prisvakt//NO",
              "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:Prisvakt",
              "X-WR-TIMEZONE:Europe/Oslo", "COLOR:red", "REFRESH-INTERVAL;VALUE=DURATION:PT6H"]
    def rens(t):
        return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    for v in varsler:
        dag = datetime.date.fromisoformat(v["kalenderdato"])
        tittel = f"🔻 P3C{' med 7 verktøy' if v.get('variant') else ''} {v['fall']} % billigere hos {v['butikk']}: {v['total']:,} kr".replace(",", " ")
        beskrivelse = (f"{v['butikk']}: {v['total']:,} kr (første pris {v['forste']:,} kr).\n"
                       f"Butikk: {v['url']}").replace(",", " ")
        linjer += ["BEGIN:VEVENT", f"UID:{v['id']}@prisvakt.enur",
                   f"DTSTAMP:{datetime.datetime.now(datetime.timezone.utc):%Y%m%dT%H%M%SZ}",
                   f"DTSTART;VALUE=DATE:{dag:%Y%m%d}",
                   f"DTEND;VALUE=DATE:{dag + datetime.timedelta(days=1):%Y%m%d}",
                   f"SUMMARY:{rens(tittel)}", f"DESCRIPTION:{rens(beskrivelse)}",
                   f"URL:{v['url']}", "COLOR:red", "TRANSP:TRANSPARENT", "END:VEVENT"]
    linjer.append("END:VCALENDAR")
    # kalenderfiler skal ha linjer på høyst 75 tegn og CRLF som linjeskift
    ut = []
    for l in linjer:
        b = l.encode()
        while len(b) > 74:
            kutt = 74
            while (b[kutt] & 0xC0) == 0x80:
                kutt -= 1
            ut.append(b[:kutt].decode()); b = b" " + b[kutt:]
        ut.append(b.decode())
    return "\r\n".join(ut) + "\r\n"


# ---------- Hovedprogram ----------

KJØREDAGER = (0, 2, 4)  # mandag, onsdag, fredag


def siste_kjøretid(nå):
    """Siste mandag/onsdag/fredag kl. 22 norsk tid som har vært (eller er nå)."""
    dag = nå.date()
    while True:
        tid = datetime.datetime.combine(dag, datetime.time(22), OSLO)
        if dag.weekday() in KJØREDAGER and tid <= nå:
            return tid
        dag -= datetime.timedelta(days=1)


def main():
    nå = datetime.datetime.now(OSLO)
    data = json.loads(DATAFIL.read_text(encoding="utf-8")) if DATAFIL.exists() else \
        {"butikker": {}, "varsler": []}
    dato = nå.date().isoformat()
    if "--planlagt" in sys.argv:
        # GitHub starter jobben flere ganger og kan være timer forsinket. Vi henter
        # ved første mulighet etter kl. 22 – men bare én gang per kjørekveld.
        kveld = siste_kjøretid(nå)
        sist = data.get("oppdatert")
        if sist and datetime.datetime.fromisoformat(sist) >= kveld:
            print(f"Klokka er {nå:%H:%M} i Oslo. Prisene for {kveld:%d.%m} er hentet – hopper over.")
            return
        dato = kveld.date().isoformat()  # en forsinket kjøring hører til kvelden den skulle gått
    oppsett = json.loads((MAPPE / "butikker.json").read_text(encoding="utf-8"))
    kurs, kursdato = euro_kurs()
    data.update(oppdatert=nå.isoformat(timespec="minutes"),
                euro={"kurs": round(kurs, 4), "dato": kursdato})

    for b in oppsett["butikker"]:
        rad = sjekk_butikk(b, kurs)
        lagret = data["butikker"].setdefault(b["id"], {"historikk": []})
        lagret.update({k: b.get(k) for k in ("navn", "url", "type", "sted", "valuta", "frakt_tekst")})
        lagret["siste"] = dict(rad, dato=dato)
        print(f"{b['navn']}: {rad.get('total')} kr  {rad.get('lager') or ''} {rad.get('feil') or ''}")
        if rad["pris"] is None:
            continue
        legg_avgift_på_gamle_priser(b, lagret)
        lagre_punkt(lagret["historikk"], {"dato": dato, "pris": rad["pris"], "frakt": rad["frakt"],
                                          "avgift": rad["avgift"], "total": rad["total"], "kampanje": rad["kampanje"]})
        lagret["forste"] = lagret["historikk"][0]
        fall = kanskje_varsle(data, b["id"], b["navn"], b["url"], dato, rad["total"], lagret["forste"]["total"])
        lagret["endring_prosent"] = -fall
        lagret["varsel_aktivt"] = fall > GRENSE

        # Fliken «7 verktøy»
        sju = sjekk_sju(b, rad, kurs)
        print(f"   7 verktøy: A={sju['vei_a']} B={sju['vei_b']} ({sju['verktoy_status']})")
        h7 = lagret.setdefault("historikk7", [])
        if sju["beste"]:
            lagre_punkt(h7, {"dato": dato, "total": sju["beste"], "vei": sju["beste_vei"], "avgift": True})
            fall7 = kanskje_varsle(data, b["id"] + "-7", b["navn"], b.get("verktoy_url") or b["url"],
                                   dato, sju["beste"], h7[0]["total"], variant="7 verktøy")
            sju.update(forste=h7[0], endring_prosent=-fall7, varsel_aktivt=fall7 > GRENSE)
        lagret["sju"] = sju

    data["nye_butikker"] = let_etter_nye(oppsett.get("lete_etter_nye", {}),
                                         {b["navn"] for b in oppsett["butikker"]})
    DATAFIL.parent.mkdir(exist_ok=True)
    DATAFIL.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    KALENDER.write_bytes(lag_ics(data["varsler"]).encode("utf-8"))


if __name__ == "__main__":
    main()
