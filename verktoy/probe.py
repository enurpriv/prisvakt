import re, urllib.request, html
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
def hent(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "nb-NO"}), timeout=30)
    return r.url, r.read().decode("utf-8", "replace")
SOK = {
 "3djake": ["https://www.3djake.no/search?keyword=p3c%20printtool", "https://www.3djake.no/search?keyword=multi-colorist", "https://www.3djake.no/search?keyword=bambu%20p3c"],
 "polyalkemi": ["https://polyalkemi.no/search?q=printtool", "https://polyalkemi.no/search?q=multi-colorist", "https://polyalkemi.no/search?q=p3c"],
 "csmegastore": ["https://www.csmegastore.no/l/0/s?sq=p3c+printtool", "https://www.csmegastore.no/l/0/s?sq=multi-colorist"],
 "komplett": ["https://www.komplett.no/search?q=printtool"],
 "elefun": ["https://www.elefun.no/produsent-672/bambu-lab"],
}
for butikk, urls in SOK.items():
    for u in urls:
        try:
            e, t = hent(u)
            lenker = sorted(set(l for l in re.findall(r'href="([^"]+)"', t) if re.search(r'(?i)p3c|printtool|print-tool|colorist', l)))
            print(f"== {butikk} {u} -> {len(t)}"); [print("    ", l) for l in lenker[:25]]
        except Exception as ex: print(f"== {butikk} {u} FEIL {ex}")
e, t = hent("https://www.elefun.no/")
print("ELEFUN FORMS:", re.findall(r'<form[^>]*>', t)[:4], [i for i in re.findall(r'<input[^>]*>', t) if re.search('(?i)search|sok|søk', i)][:3])
