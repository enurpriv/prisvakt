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
NETTSIDE = "https://enurpriv.github.io/prisvakt/"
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
    rad["total"] = rad["pris"] + (rad["frakt"] or 0)
    return rad


def let_etter_nye(kandidater, kjente):
    """Ser etter P3C i søket hos andre norske butikker."""
    funn = {}
    for navn, url in kandidater.items():
        if navn in kjente:
            continue
        try:
            _, side = hent_side(url)
            # en produktlenke med «p3c» i, men ikke selve søkelenken og ikke tilbehør
            # (f.eks. «dyse for Bambu Lab H3C og P3C»)
            tilbehor = r"(?i)search|sok|[?&]s?q=|query=|for-|hotend|dyse|nozzle|plate|vifte|fan|sock|reservedel|tool|filament|kabel|deler"
            lenker = [l for l in re.findall(r'href="([^"]+)"', side)
                      if "p3c" in l.lower() and not re.search(tilbehor, l)]
            navn_treff = [n for n in re.findall(r'"name"\s*:\s*"([^"]*P3C[^"]*)"', side)
                          if not re.search(tilbehor, n)]
            treff = lenker or navn_treff
            funn[navn] = {"status": "funnet" if treff else "ikke funnet", "sok": url}
        except Exception as e:
            funn[navn] = {"status": f"kunne ikke sjekke ({e})", "sok": url}
    return funn


# ---------- Kalender ----------

def lag_ics(varsler):
    linjer = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//enurpriv//prisvakt//NO",
              "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:Prisvakt",
              "X-WR-TIMEZONE:Europe/Oslo", "COLOR:red", "REFRESH-INTERVAL;VALUE=DURATION:PT6H"]
    def rens(t):
        return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    for v in varsler:
        dag = datetime.date.fromisoformat(v["kalenderdato"])
        tittel = f"🔻 P3C {v['fall']} % billigere hos {v['butikk']}: {v['total']:,} kr".replace(",", " ")
        beskrivelse = (f"{v['butikk']}: {v['total']:,} kr (første pris {v['forste']:,} kr).\n"
                       f"Butikk: {v['url']}\nPrisvakt: {NETTSIDE}").replace(",", " ")
        linjer += ["BEGIN:VEVENT", f"UID:{v['id']}@prisvakt.enurpriv",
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
        hist = lagret["historikk"]
        punkt = {"dato": dato, "pris": rad["pris"], "frakt": rad["frakt"], "total": rad["total"],
                 "kampanje": rad["kampanje"]}
        if hist and hist[-1]["dato"] == dato:
            hist[-1] = punkt
        else:
            hist.append(punkt)
        forste = hist[0]["total"]
        lagret["forste"] = hist[0]
        fall = round((forste - rad["total"]) / forste * 100, 1)
        lagret["endring_prosent"] = -fall
        lagret["varsel_aktivt"] = fall > GRENSE
        # Nytt varsel når prisen er under grensen og ikke allerede varslet til denne prisen
        tidligere = [v for v in data["varsler"] if v["butikk_id"] == b["id"]]
        if fall > GRENSE and (not tidligere or tidligere[-1]["total"] != rad["total"]):
            data["varsler"].append({
                "id": f"{b['id']}-{dato}", "butikk_id": b["id"], "butikk": b["navn"],
                "dato": dato, "kalenderdato": (datetime.date.fromisoformat(dato) + datetime.timedelta(days=1)).isoformat(),
                "total": rad["total"], "forste": forste, "fall": round(fall), "url": b["url"]})

    data["nye_butikker"] = let_etter_nye(oppsett.get("lete_etter_nye", {}),
                                         {b["navn"] for b in oppsett["butikker"]})
    DATAFIL.parent.mkdir(exist_ok=True)
    DATAFIL.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    KALENDER.write_bytes(lag_ics(data["varsler"]).encode("utf-8"))


if __name__ == "__main__":
    main()
