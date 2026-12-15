"""Midlertidig test 2: produktsider."""
import re, urllib.request, html, json, http.client, urllib.error
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
H = {"User-Agent": UA, "Accept-Language": "nb-NO,nb;q=0.9,en;q=0.5", "Accept": "text/html,application/xhtml+xml"}
class Ingen(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
def hent(url, folg=True, ekstra=None):
    h = dict(H); h.update(ekstra or {})
    op = urllib.request.build_opener() if folg else urllib.request.build_opener(Ingen)
    try:
        with op.open(urllib.request.Request(url, headers=h), timeout=30) as r:
            return r.status, r.url, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, dict(e.headers), e.read().decode("utf-8", "replace")
def vis(navn, url, **kw):
    try: kode, endelig, hd, t = hent(url, **kw)
    except Exception as e: print(f"== {navn}: FEIL {e}"); return
    print(f"== {navn}: {kode} {len(t)} -> {endelig}  Location={hd.get('Location') or hd.get('location')}")
    for ld in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', t, re.S):
        print("   LD:", re.sub(r'\s+', ' ', ld)[:900])
    for m in re.findall(r'<meta[^>]+(?:price|availability)[^>]*>', t, re.I)[:6]: print("   META:", m[:200])
    for ord_ in ["førpris", "Førpris", "Tilbud", "tilbud", "Kampanje", "lager", "Lager", "Frakt", "frakt", "€", "EUR", "kr"]:
        m = re.search(r'.{0,100}' + re.escape(ord_) + r'.{0,100}', re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))))
        if m: print(f"   [{ord_}]", m.group(0)[:200])
    return t
vis("polyalkemi", "https://polyalkemi.no/bambu-lab/pf006-p-plus-sa018-eu/bambu-lab-p3c-ams-combo")
vis("3djake", "https://www.3djake.no/bambu-lab/p3c-combo")
for u in ["https://www.elefun.no/sok?q=bambu+p3c", "https://www.elefun.no/search?query=bambu+p3c", "https://www.elefun.no/catalogsearch/result/?q=bambu+p3c", "https://www.elefun.no/"]:
    try:
        k, e, hd, t = hent(u)
        print("== elefun", u, k, len(t), sorted(set(x for x in re.findall(r'href="([^"]+)"', t) if re.search('p3c|bambu', x, re.I)))[:15])
    except Exception as ex: print("== elefun", u, "FEIL", ex)
vis("bambu_eu_no_noredirect", "https://eu.store.bambulab.com/no/products/p3c", folg=False)
t = vis("bambu_eu_de_cookie", "https://eu.store.bambulab.com/no/products/p3c", ekstra={"Cookie": "bbl_region=EU; region=EU; country=NO; store_country=NO"})
k, e, hd, t = hent("https://eu.store.bambulab.com/no/products/p3c", folg=False)
print("   set-cookie:", hd.get("Set-Cookie"))
print("   body start:", t[:500])
try:
    k, e, hd, t = hent("https://www.elkjop.no/search?q=bambu%20p3c")
    print("== elkjop", k, sorted(set(x for x in re.findall(r'href="([^"]+)"', t) if re.search('p3c', x, re.I))))
except Exception as ex: print("== elkjop FEIL", ex)
