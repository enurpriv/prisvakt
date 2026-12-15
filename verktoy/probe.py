import re, urllib.request
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
t = urllib.request.urlopen(urllib.request.Request("https://www.elefun.no/vare-76408/3d-print-printere-bambu-lab-p3c-ams-combo", headers={"User-Agent": UA}), timeout=30).read().decode("utf-8","replace")
print("LEN", len(t))
for pat in [r'14[ . ]?490', r'"price"', r'itemprop="price', r'(?i)lager', r'(?i)veil|førpris|før ']:
    for m in list(re.finditer(pat, t))[:4]:
        print(pat, "~", re.sub(r'\s+',' ', t[max(0,m.start()-160):m.end()+160]))
