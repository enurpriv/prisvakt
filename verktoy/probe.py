"""Midlertidig test 4: Bambu EU."""
import re, urllib.request, urllib.error
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
class Ingen(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
def hent(url, ekstra=None):
    h = {"User-Agent": UA, "Accept": "*/*"}; h.update(ekstra or {})
    try:
        with urllib.request.build_opener(Ingen).open(urllib.request.Request(url, headers=h), timeout=30) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")
k, hd, t = hent("https://us.store.bambulab.com/products/p3c")
print("API-verter:", sorted(set(re.findall(r'https?://[a-z0-9.-]*api[a-z0-9.-]*\.[a-z]+[^"\\ ]{0,60}', t)))[:30])
print("api-stier:", sorted(set(re.findall(r'["\'](/api/[^"\'\\ ]{3,80})', t)))[:30])
for url, ek in [("https://eu.store.bambulab.com/products/p3c", None),
                ("https://eu.store.bambulab.com/no/products/p3c", {"RSC": "1"}),
                ("https://eu.store.bambulab.com/de/products/p3c", None),
                ("https://eu.store.bambulab.com/no/products/p3c", {"User-Agent": "Googlebot/2.1 (+http://www.google.com/bot.html)"}),
                ("https://eu.store.bambulab.com/sitemap.xml", None)]:
    k, hd, t = hent(url, ek)
    pr = re.findall(r'"price"\s*:\s*"?([\d.,]+)', t)[:6]; cur = re.findall(r'"priceCurrency"\s*:\s*"(\w+)"', t)[:3]
    print("==", url, ek, k, hd.get("Location") or hd.get("location"), len(t), pr, cur)
