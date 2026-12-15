"""Midlertidig test: hvilke butikker svarer, og hvilke P3C-lenker finnes."""
import re, sys, urllib.request, html, json
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SOK = {
 "polyalkemi": "https://polyalkemi.no/search?q=bambu+p3c",
 "elefun": "https://www.elefun.no/search?q=bambu+p3c",
 "3djake": "https://www.3djake.no/search?keyword=bambu%20p3c",
 "bambu_eu": "https://eu.store.bambulab.com/no/products/p3c",
 "komplett": "https://www.komplett.no/search?q=bambu%20p3c",
 "elkjop": "https://www.elkjop.no/search?q=bambu%20p3c",
 "power": "https://www.power.no/search/?q=bambu%20p3c",
 "kjell": "https://www.kjell.com/no/sok?query=bambu%20p3c",
 "proshop": "https://www.proshop.no/?s=bambu+p3c",
 "netonnet": "https://www.netonnet.no/search?query=bambu%20p3c",
 "multicom": "https://www.multicom.no/search?q=bambu+p3c",
 "dustin": "https://www.dustinhome.no/search/bambu%20p3c",
 "prisjakt": "https://www.prisjakt.no/search?search=bambu%20p3c",
}
for navn, url in SOK.items():
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "nb-NO,nb;q=0.9", "Accept": "text/html,application/xhtml+xml"})
        with urllib.request.urlopen(req, timeout=30) as r:
            t = r.read().decode("utf-8", "replace"); kode = r.status; endelig = r.url
    except Exception as e:
        print(f"== {navn}: FEIL {e}"); continue
    lenker = sorted(set(m for m in re.findall(r'href="([^"]+)"', t) if re.search(r'p3c', m, re.I)))
    ld = re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', t, re.S)
    priser = re.findall(r'"price"\s*:\s*"?([\d.,]+)', t)[:8]
    print(f"== {navn}: {kode} {len(t)} tegn -> {endelig}")
    print("   lenker:", lenker[:12])
    print("   ld+json:", len(ld), " price-felt:", priser)
    for m in re.finditer(r'.{0,80}P3C.{0,120}', t, re.I):
        s = re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', m.group(0))))
        if re.search(r'\d', s): print("   tekst:", s[:200]); break
