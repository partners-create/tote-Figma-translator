# Workflow: Vertaal een Figma Batch

## Doel
Dupliceer geselecteerde batches uit een wekelijkse Figma-pagina en vertaal de tekstelementen naar DE, FR, NL, ES (en eventueel andere talen). Exporteer de resultaten en upload ze direct naar Dropbox met de juiste bestandsnaamgeving.

## Begrippen
| Term | Definitie |
|------|-----------|
| **Batch** | 1 top-level Figma frame, benoemd als `B2/Static`, `B15/Static`, etc. |
| **Versie** | Child-frame binnen een batch: `V1-4x5`, `V1-9x16`, `V2-4x5`, etc. |
| **Pagina** | Wekelijkse Figma-pagina: `[maand 3 letters]-Week[nr]`, bijv. `Feb-Week7` |

## Vereiste inputs
- `FIGMA_FILE_KEY`: uit de Figma URL → `figma.com/file/{FILE_KEY}/...`
- `FIGMA_PAGE_NAME`: naam van de wekelijkse pagina, bijv. `Feb-Week7`
- Batchnummers die je wilt vertalen (bijv. `B2, B15`)
- Doeltalen (bijv. `DE FR NL ES`)

---

## Stap 1 — Extraheer tekst uit Figma
```bash
python tools/extract_figma_texts.py \
  --file-key $FIGMA_FILE_KEY \
  --page Feb-Week7
```
**Output:** `.tmp/texts.json`

**Wat dit doet:**
- Haalt alle TEXT-nodes op via de Figma REST API, recursief door alle batch-frames en hun child-frames
- Slaat nodes over in lagen met "logo" in de naam (case-insensitive)
- Output bevat: `node_id`, `original_text`, `layer_path`, `frame_name`

**Controleer:** Open `.tmp/texts.json` en bevestig dat de zichtbare teksten aanwezig zijn en logo-tekst ontbreekt.

---

## Stap 2 — Vertaal naar doeltalen
```bash
python tools/translate_texts.py \
  --input .tmp/texts.json \
  --languages de fr nl es
```
**Output:** `.tmp/translations.json`

**Wat dit doet:**
- Dedupliceert identieke strings vóór verzending (bespaart API-gebruik)
- Stuurt unieke teksten in batches van max 50 naar DeepL
- Gebruikt marketingcontext zodat korte termen correct worden vertaald
- Bewaart `{node_id: {en: "...", de: "...", ...}}` per vertaling
- Fallback: als DeepL een lege vertaling teruggeeft, wordt het origineel gebruikt

**Controleer:** Bekijk een sample van `.tmp/translations.json`. Let op korte marketingteksten (CTAs, slogans) — die zijn het meest gevoelig voor contextverlies.

**Limieten:**
- DeepL Free: max 500.000 karakters/maand — houd dit in de gaten bij grote batches
- Bij rate limit (429): script wacht 30 seconden en herprobeert automatisch

---

## Stap 3 — Plugin: vertaal & dupliceer frames in Figma

Dit is de handmatige stap. De Figma REST API is read-only; aanpassingen vereisen de plugin.

1. Open de Figma batch-file
2. Navigeer naar de wekelijkse pagina (bijv. `Feb-Week7`)
3. Open **Plugins → Creative Translator**
4. **Tab 1: Vertalen**
   - Selecteer de bronpagina (`Feb-Week7`)
   - Voer batchnummers in: bijv. `B2, B15` — leeg = alle batches op de pagina
   - Controleer de talen: `DE FR NL ES` (uitbreidbaar met bijv. `IT PL`)
   - Klik **Vernieuwen** om een nieuwe `translations.json` in te laden (of gebruik de eerder opgeslagen versie)
   - Klik **Vertalen & Dupliceren**

**Wat de plugin doet:**
- Filtert de opgegeven batch-frames op de bronpagina
- Kloont elk batch-frame per taal
- Plaatst de kloon **rechts naast** het origineel op dezelfde pagina (origineel blijft ongewijzigd)
- Hernoemt: `B2/Static` → `B2/Static-DE`, `B2/Static-FR`, etc.
- Vervangt teksten op basis van tekstinhoud (niet node_id — gekloonde frames krijgen nieuwe IDs)
- Laadt fonts automatisch voor wijziging; past `textAutoResize: HEIGHT` toe

**Controleer:** Bekijk visueel minstens één frame per taal. Let op:
- Alle child-frames (`V1-4x5`, `V1-9x16`, `V2-4x5`, ...) hebben vertaalde teksten
- Duits is gemiddeld 30% langer — check of tekst niet afkapt of de safe zone overschrijdt
- Logo-teksten zijn niet vertaald

---

## Stap 4 — Exporteer en upload naar Dropbox

Na visuele review, zonder de plugin te sluiten:

1. Ga naar **Tab 2: Exporteren** in de plugin
2. Voer dezelfde batchnummers in (of laat leeg voor alle vertaalde frames)
3. Controleer de talen
4. Klik **Exporteren naar Dropbox**

**Wat de plugin doet:**
- Zoekt de vertaalde batch-frames op de huidige pagina (`B2/Static-DE`, etc.)
- Exporteert elk child-frame als PNG (2× schaal)
- Zoekt in Dropbox "Static Designer Space" de map die begint met het batchnummer (bijv. `B2`)
- Leest de bestaande EN-bestandsnamen uit die map
- Koppelt child-frame aan EN-bestand via versienummer + formaat (bijv. `V1` én `4x5`)
- Construeert vertaalde bestandsnaam door taalcode na "Static-" te plaatsen:
  - `B67-Static-V1-Laying Flat-SIV-4x5.png` → `B67-Static-DE-V1-Laying Flat-SIV-4x5.png`
- Maakt taalsubmap aan als die nog niet bestaat: `{batch-map}/DE/`
- Uploadt het bestand

**Dropbox structuur:**
```
Static Designer Space/
  B67-Static-[naam door designer]/
    B67-Static-V1-[naam]-4x5.png    ← EN (door designer)
    B67-Static-V1-[naam]-9x16.png
    DE/
      B67-Static-DE-V1-[naam]-4x5.png   ← door plugin
      B67-Static-DE-V1-[naam]-9x16.png
    FR/
      B67-Static-FR-V1-[naam]-4x5.png
```

**Controleer:** Open Dropbox en verifieer de taal-submappen en bestandsnamen.

---

## Bekende beperkingen en quirks

- **Tekstexpansie:** Duits is gemiddeld 30% langer dan Engels. Controleer altijd visueel of tekst niet afgekapt wordt of de safe zone overschrijdt.
- **Figma Rate Limits:** De Figma REST API (extract-stap) is gelimiteerd op 30 calls/minuut.
- **DeepL Free tier:** Max 500.000 karakters/maand. Deduplicatie spaart credits.
- **Dropbox token:** Access tokens verlopen. Genereer een nieuw token via [dropbox.com/developers/apps](https://www.dropbox.com/developers/apps) als de upload faalt met een 401.
- **Dropbox list_folder:** Geeft max 2000 items terug. Bij meer dan 2000 batch-mappen in "Static Designer Space" moet paginering worden toegevoegd.
- **Geen EN-match gevonden:** Als de plugin geen overeenkomend EN-bestand vindt voor een child-frame, gebruikt hij een eigen bestandsnaam als fallback en logt een waarschuwing.
- **Logo-detectie:** Lagen met "logo" in de naam worden overgeslagen. Controleer of de logo-laag in Figma correct is benoemd.
