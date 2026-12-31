# Prisvakt – Bambu Lab P3C

**Adresse:** https://enurpriv.github.io/prisvakt/
**Kalender (abonner i Google Kalender):** https://enurpriv.github.io/prisvakt/prisvakt.ics

## Hva programmet gjør
Følger prisen på 3D-printeren **Bambu Lab P3C** (grunnpakken med 5 verktøy) i norske nettbutikker:
- Dagens pris, frakt og total for hver butikk i en tabell, og hvem som er billigst
- Kampanjer (førpris), lagerstatus og om butikken er nettbutikk eller fysisk butikk
- Graf over totalprisen siden starten
- **Varsel** når totalen hos en butikk er mer enn 10 % lavere enn første pris der:
  rød stripe i appen og en rød heldagshendelse i Google Kalender med lenke til butikken
- **Fliken «7 verktøy»:** pris for P3C med alle 7 verktøyplassene fylt, på to måter per butikk:
  A = grunnpakken + 2 løse «P3C PrintTool 0,4 mm / 1,75 mm», B = ferdig Multi-Colorist Combo. Viser billigste, graf og samme 10 %-varsel
- Gul «?» øverst til høyre med hjelp i seks faner, og signaturen «Et Enur-program» med versjon og når prisene sist ble hentet
- Ser etter P3C hos andre norske butikker og sier fra når den dukker opp (bare varer over 7 000 kr teller, så tilbehør blir borte)
- Bambu Labs EU-butikk oppgir euro; det regnes om med dagens kurs fra Norges Bank, og det legges til et anslag for
  norsk moms (25 %) og fortollingsgebyr (278 kr) som betales ved levering (`importavgift` i `butikker.json`)

## Slik virker det
1. GitHub kjører `hent_priser.py` mandag, onsdag og fredag kl. 22 norsk tid (se `.github/workflows/hent-priser.yml`).
2. Programmet leser butikksidene og lagrer resultatet i `data/priser.json` og `prisvakt.ics`.
3. Nettsiden `index.html` leser `data/priser.json` og tegner tabell og graf.

## Filer
| Fil | Hva den er |
| --- | --- |
| `index.html` | Nettsiden (kan legges på hjemskjermen som app) |
| `butikker.json` | Butikkene som overvåkes, frakt, type og sted |
| `hent_priser.py` | Henter priser, regner om valuta, lager varsler og kalender |
| `.github/workflows/hent-priser.yml` | Sier når GitHub skal kjøre |
| `data/priser.json`, `prisvakt.ics` | Lages automatisk, ikke rediger |

## Begrensninger
- Bambu Lab EU sender GitHubs servere (i USA) til den amerikanske butikken. Derfor brukes en manuelt registrert europris (`manuell_pris` i `butikker.json`) for den butikken.
- Elefun viser ikke lagerstatus på en måte som kan leses sikkert. Frakt hos Polyalkemi og Elefun vises først i kassen.
- Elkjøp, Proshop, Multicom og Dustin stenger for automatisk søk, så nye butikker der oppdages ikke automatisk.
- Multi-Colorist Combo hos Bambu EU er en manuelt registrert pris (1 299 €), av samme grunn som grunnpakken der.

## Status
**Versjon 1.2** (31. desember 2026: nye butikker teller bare når P3C koster over 7 000 kr, så tilbehør ikke gir falsk varsel. 1.1: moms og gebyr for Bambu EU). Versjonen og tidspunktet for siste prishenting står nederst på siden og i hjelpevinduet.
Deles ikke (ingen delekopi på Cloudflare). Bilde: Bambu Lab.

Del av Runes programsamling – se startsiden https://enurpriv.github.io
