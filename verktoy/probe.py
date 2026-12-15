"""Midlertidig test 3."""
import re, urllib.request, html, urllib.error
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
def rundt(t, mønster, n=4, b=150):
    for m in list(re.finditer(mønster, t))[:n]:
        print("     ~", re.sub(r'\s+', ' ', t[max(0, m.start()-b):m.end()+b]))
k, u, hd, t = hent("https://polyalkemi.no/bambu-lab/pf006-p-plus-sa018-eu/bambu-lab-p3c-ams-combo")
print("== polyalkemi", k)
rundt(t, r'14[ . ]?490', 6)
rundt(t, r'(?i)lagerstatus|på lager|ikke på lager|bestillingsvare', 3)
k, u, hd, t = hent("https://www.elefun.no/produsent-672/bambu-lab")
print("== elefun produsent", k, sorted(set(x for x in re.findall(r'href="([^"]+)"', t) if re.search('p3c', x, re.I))))
for side in ["https://www.elefun.no/filter-1592/3d-print-bambu-lab-deler"]:
    k, u, hd, t = hent(side); print("== elefun filter", k, sorted(set(x for x in re.findall(r'href="([^"]+)"', t) if re.search('p3c', x, re.I))))
k, u, hd, t = hent("https://us.store.bambulab.com/products/p3c")
print("== bambu us side")
rundt(t, r'eu\.store\.bambulab\.com', 3, 200)
rundt(t, r'(?i)document\.cookie|setCookie|"cookie', 4, 200)
for url, ek in [("https://eu.store.bambulab.com/no/products/p3c?country=NO", None),
                ("https://eu.store.bambulab.com/no/products/p3c", {"Cookie": "bbl_skip_redirect=1; skipRedirect=true; noRedirect=1"}),
                ("https://eu.store.bambulab.com/api/products/p3c", None),
                ("https://eu.store.bambulab.com/no/products/p3c.json", None)]:
    k, u2, hd, t = hent(url, folg=False, ekstra=ek)
    print("== eu", url, ek, k, hd.get("Location") or hd.get("location"), len(t), t[:150].replace("\n"," "))
