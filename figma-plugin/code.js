// Creative Translator — Figma Plugin
// Vertaalt en dupliceert batch-frames op dezelfde pagina.
// Exporteert vertaalde child-frames en upload direct naar Dropbox.

figma.showUI(__html__, { width: 400, height: 480 });


// ─── HULPFUNCTIES ────────────────────────────────────────────────────────────

// Normaliseer tekst voor lookup: regeleindes, non-breaking spaces, witruimte
function normalizeText(t) {
  return t ? t.replace(/\r\n/g, '\n').replace(/\u00A0/g, ' ').trim() : '';
}


// Bouw een lookup op basis van ALLE taalvarianten: {"originele tekst": {de: "...", fr: "..."}}
// Gekloonde nodes krijgen nieuwe IDs, dus we matchen op tekstinhoud.
// Door alle talen te indexeren werkt matching ook als het bronframe al vertaalde tekst bevat.
function buildTextLookup(translations) {
  const lookup = {};
  for (const langs of Object.values(translations)) {
    for (const text of Object.values(langs)) {
      const t = normalizeText(text);
      if (t && !lookup[t]) lookup[t] = langs;
    }
  }
  return lookup;
}


// Controleer of een node een logo-voorouder heeft
function hasLogoAncestor(node) {
  let current = node.parent;
  while (current && current.type !== 'PAGE') {
    if (current.name && current.name.toLowerCase().includes('logo')) {
      return true;
    }
    current = current.parent;
  }
  return false;
}


// Vind alle TEXT-nodes in een subtree
function findTextNodes(node, results = []) {
  if (node.type === 'TEXT') {
    if (!hasLogoAncestor(node)) {
      results.push(node);
    }
    return results;
  }
  if ('children' in node) {
    for (const child of node.children) {
      findTextNodes(child, results);
    }
  }
  return results;
}


// Zoek achtergrond-shapes die visueel achter een tekstnode liggen (lagere z-index, overlappend).
// Geeft { bgNode, padding: { left, top, right, bottom } } terug.
// Aanroepen VÓÓR de tekstwijziging zodat de originele bounds worden vastgelegd.
function findSiblingBackgrounds(textNode) {
  const parent = textNode.parent;
  if (!parent || !('children' in parent)) return [];

  // FRAME is excluded: it's a complex container that may hold images or other content.
  // We only resize simple shape nodes that are clearly decorative backgrounds.
  const BG_TYPES = new Set(['RECTANGLE', 'ELLIPSE', 'VECTOR', 'POLYGON', 'STAR']);
  const textIndex = parent.children.indexOf(textNode);
  if (textIndex <= 0) return [];

  const tx = textNode.x;
  const ty = textNode.y;
  const tr = tx + textNode.width;
  const tb = ty + textNode.height;
  const results = [];

  for (let i = 0; i < textIndex; i++) {
    const sibling = parent.children[i];
    if (!BG_TYPES.has(sibling.type)) continue;

    // Skip nodes that contain an image fill — resizing would stretch the image.
    if (sibling.fills && sibling.fills !== figma.mixed &&
        sibling.fills.some(f => f.type === 'IMAGE')) continue;

    const bx = sibling.x;
    const by = sibling.y;
    const br = bx + sibling.width;
    const bb = by + sibling.height;

    // Sla over als er geen overlap is
    if (bx >= tr || br <= tx || by >= tb || bb <= ty) continue;

    results.push({
      bgNode: sibling,
      padding: { left: tx - bx, top: ty - by, right: br - tr, bottom: bb - tb },
    });
  }

  return results;
}


// Update tekst in een gedupliceerd frame op basis van tekstinhoud
async function updateTexts(frame, textLookup, lang) {
  // Sla de creatieve frame-grenzen op VÓÓR aanpassingen (auto-layout kan de frame later verschuiven)
  const frameAbsX = frame.absoluteTransform[0][2];
  const creativeWidth = frame.width;

  const textNodes = findTextNodes(frame);

  for (const node of textNodes) {
    // Normaliseer regeleindes en whitespace voor een betrouwbare lookup
    const originalText = normalizeText(node.characters);
    const langData = textLookup[originalText];
    if (!langData) {
      figma.ui.postMessage({
        type: 'progress',
        message: `SKIP (niet in translations.json): "${originalText.slice(0, 60)}"`,
      });
      continue;
    }

    const translatedText = langData[lang] || langData['en'];
    if (!translatedText || translatedText === originalText) continue;

    // Leg achtergronden en absolute x-positie vast VÓÓR de tekstwijziging
    const backgrounds = findSiblingBackgrounds(node);
    const textAbsX = node.absoluteTransform[0][2];

    // ── 1. Fonts laden (aparte catch zodat fouten zichtbaar zijn in de log) ──
    let fontsOk = true;
    try {
      const uniqueFonts = new Set();
      if (node.fontName !== figma.mixed) {
        uniqueFonts.add(JSON.stringify(node.fontName));
      } else {
        for (let i = 0; i < node.characters.length; i++) {
          const font = node.getRangeFontName(i, i + 1);
          if (font !== figma.mixed) {
            uniqueFonts.add(JSON.stringify(font));
          }
        }
      }
      for (const fontJson of uniqueFonts) {
        await figma.loadFontAsync(JSON.parse(fontJson));
      }
    } catch (fontErr) {
      figma.ui.postMessage({
        type: 'progress',
        message: `SKIP (font niet beschikbaar): "${originalText.slice(0, 50)}"`,
      });
      fontsOk = false;
    }
    if (!fontsOk) continue;

    // ── 2. Tekst bijwerken + overflow-begrenzing + achtergrond ──
    try {
      // Resize-mode op basis van context:
      // - Label met achtergrondshape → WIDTH_AND_HEIGHT (tekst én pill groeien mee)
      // - Alles anders (headline, body, review) → HEIGHT (vaste breedte, wraps omlaag)
      node.textAutoResize = backgrounds.length > 0 ? 'WIDTH_AND_HEIGHT' : 'HEIGHT';
      node.characters = translatedText;

      // Begrenzing: tekst mag niet buiten de creatieve frame lopen
      const textRelX = textAbsX - frameAbsX;       // originele x-positie binnen de creative
      const rightOverflow = textRelX + node.width - creativeWidth;
      if (rightOverflow > 0) {
        // Verschuif naar links als er ruimte is (groeit richting de open kant)
        const shiftAmount = Math.min(rightOverflow, textRelX);
        if (shiftAmount > 0) node.x -= shiftAmount;
        // Als er nog steeds overflow is, begrenzen op beschikbare breedte
        const remainingOverflow = rightOverflow - shiftAmount;
        if (remainingOverflow > 0) {
          node.textAutoResize = 'HEIGHT';
          node.resizeWithoutConstraints(Math.max(node.width - remainingOverflow, 20), node.height);
        }
      }

      // Herstel achtergrond-shapes met behoud van originele padding rondom de tekst
      for (const { bgNode, padding } of backgrounds) {
        const newBgW = node.width  + padding.left + padding.right;
        const newBgH = node.height + padding.top  + padding.bottom;
        if (newBgW > 0 && newBgH > 0) {
          bgNode.resizeWithoutConstraints(newBgW, newBgH);
          bgNode.x = node.x - padding.left;
          bgNode.y = node.y - padding.top;
        }
      }
    } catch (err) {
      figma.ui.postMessage({
        type: 'progress',
        message: `SKIP (fout): "${originalText.slice(0, 50)}" — ${err.message}`,
      });
    }
  }
}


// Hernoem batch frame: B2/Static → B2/Static-DE (strip bestaande taalsuffix eerst)
function renameBatchFrame(frame, lang) {
  const cleaned = frame.name.replace(/-(?:DE|FR|NL|ES|EN|IT|PL|ES|PT|SV|DA|FI|NB)$/i, '');
  frame.name = `${cleaned}-${lang.toUpperCase()}`;
}


// Parseer batchnummers uit invoer: "B2, B15, b67" → ["b2", "b15", "b67"]
function parseBatchFilter(input) {
  if (!input || !input.trim()) return [];
  return input.split(',').map(s => s.trim().toLowerCase()).filter(Boolean);
}


// Filter frames op batchnummers (matcht op het begin van de frame-naam)
function filterByBatch(frames, batchFilter) {
  if (batchFilter.length === 0) return frames;
  return frames.filter(f =>
    batchFilter.some(b => f.name.toLowerCase().startsWith(b))
  );
}


// Haal alle batch-frames op van een pagina (ook uit geneste Figma Sections)
// Ondersteunt: FRAME, COMPONENT, COMPONENT_SET op elk nestingsniveau binnen Sections
function getPageFrames(pageNode) {
  const frames = [];
  const FRAME_TYPES = new Set(['FRAME', 'COMPONENT', 'COMPONENT_SET']);
  function collect(node) {
    for (const child of node.children) {
      if (FRAME_TYPES.has(child.type)) {
        frames.push(child);
      } else if (child.type === 'SECTION') {
        collect(child);
      }
    }
  }
  collect(pageNode);
  return frames;
}


// Extraheer batchnummer uit frame-naam: "B67/Static-DE" → "B67"
function extractBatchNum(frameName) {
  const match = frameName.match(/^(B\d+)/i);
  return match ? match[1].toUpperCase() : null;
}


// Extraheer versie en formaat uit child frame naam: "V1-4x5" → {version: "v1", format: "4x5"}
function extractVersionFormat(childName) {
  const lower = childName.toLowerCase();
  const versionMatch = lower.match(/\bv(\d+)\b/i);
  const formatMatch = lower.match(/\b(\d+x\d+)\b/i);
  return {
    version: versionMatch ? versionMatch[0] : null,
    format: formatMatch ? formatMatch[1] : null,
  };
}


// ─── HOOFD-HANDLERS ──────────────────────────────────────────────────────────

figma.ui.onmessage = async (msg) => {

  // ── clientStorage: opslaan ─────────────────────────────────────────────────
  if (msg.type === 'save-storage') {
    await figma.clientStorage.setAsync(msg.key, msg.value);
    if (msg.timestamp) {
      await figma.clientStorage.setAsync(msg.key + '_timestamp', msg.timestamp);
    }
    return;
  }

  // ── clientStorage: laden bij opstarten ────────────────────────────────────
  if (msg.type === 'load-storage') {
    const translations = await figma.clientStorage.getAsync('translations');
    const timestamp = await figma.clientStorage.getAsync('translations_timestamp');
    const dropboxToken = await figma.clientStorage.getAsync('dropboxToken');
    const dropboxRoot = await figma.clientStorage.getAsync('dropboxRoot');
    const anthropicKey = await figma.clientStorage.getAsync('anthropicKey');
    const translationCache = await figma.clientStorage.getAsync('translationCache');
    figma.ui.postMessage({
      type: 'storage-loaded',
      translations: translations || null,
      timestamp: timestamp || null,
      dropboxToken: dropboxToken || null,
      dropboxRoot: dropboxRoot || null,
      anthropicKey: anthropicKey || null,
      translationCache: translationCache || null,
    });
    return;
  }

  // ── get-texts: verzamel alle unieke teksten uit de bronframes ──────────────
  if (msg.type === 'get-texts') {
    try {
      const currentPage = figma.currentPage;

      // Automatische selectie-detectie: als er frames geselecteerd zijn → gebruik die.
      // Anders verwerk de hele huidige pagina.
      const FRAME_TYPES = new Set(['FRAME', 'COMPONENT', 'COMPONENT_SET']);
      const selection = currentPage.selection;
      let sourceFrames;
      let usingSelection = false;

      if (selection.length > 0) {
        const selFrames = [];
        function collectFromSelection(node) {
          if (FRAME_TYPES.has(node.type)) {
            selFrames.push(node);
          } else if (node.type === 'SECTION' && 'children' in node) {
            for (const child of node.children) collectFromSelection(child);
          }
        }
        for (const node of selection) collectFromSelection(node);
        sourceFrames = selFrames;
        usingSelection = true;
      } else {
        sourceFrames = getPageFrames(currentPage);
      }

      if (sourceFrames.length === 0) {
        figma.ui.postMessage({ type: 'error', message: 'Geen frames gevonden. Selecteer frames of navigeer naar een pagina met batches.' });
        return;
      }
      const textSet = new Set();
      for (const frame of sourceFrames) {
        for (const node of findTextNodes(frame)) {
          const text = node.characters.trim();
          if (text) textSet.add(text);
        }
      }
      const nodeIds = sourceFrames.map(f => f.id);
      figma.ui.postMessage({
        type: 'texts-ready',
        texts: Array.from(textSet),
        nodeIds,
        usingSelection,
        sourcePage: currentPage.name,
      });
    } catch (err) {
      figma.ui.postMessage({ type: 'error', message: err.message });
    }
    return;
  }

  // ── TAB 1: Vertalen & Dupliceren ──────────────────────────────────────────
  if (msg.type === 'translate') {
    const { translations, sourcePage, languages, nodeIds } = msg;

    try {
      const textLookup = buildTextLookup(translations);

      const sourcePageNode = figma.root.children.find(p => p.name === sourcePage);
      if (!sourcePageNode) {
        figma.ui.postMessage({ type: 'error', message: `Pagina '${sourcePage}' niet gevonden.` });
        return;
      }

      // Als nodeIds meegegeven zijn (selectie-modus): zoek frames op via ID.
      // Fallback naar volledige paginascan als een ID niet meer bestaat.
      let sourceFrames;
      if (nodeIds && nodeIds.length > 0) {
        sourceFrames = nodeIds.map(id => figma.getNodeById(id)).filter(Boolean);
      } else {
        sourceFrames = getPageFrames(sourcePageNode);
      }

      if (sourceFrames.length === 0) {
        figma.ui.postMessage({ type: 'error', message: 'Geen frames gevonden op de bronpagina.' });
        return;
      }

      figma.ui.postMessage({
        type: 'progress',
        message: `${sourceFrames.length} batch-frame(s) gevonden. Start verwerking...`,
      });

      let totalProcessed = 0;

      // Lees absolute posities van alle bronframes vóór het klonen
      // (frame.x/y zijn relatief t.o.v. hun parent Section, niet de pagina)
      const absBoxes = sourceFrames.map(f => f.absoluteBoundingBox);
      const groupLeft   = Math.min(...absBoxes.map(b => b.x));
      const groupTop    = Math.min(...absBoxes.map(b => b.y));
      const groupRight  = Math.max(...absBoxes.map(b => b.x + b.width));
      const groupBottom = Math.max(...absBoxes.map(b => b.y + b.height));
      const groupWidth  = groupRight - groupLeft;
      const groupHeight = groupBottom - groupTop;
      const GAP = 200;

      const sectionLabel = '';

      for (let langIndex = 0; langIndex < languages.length; langIndex++) {
        const lang = languages[langIndex];
        const langUpper = lang.toUpperCase();

        figma.ui.postMessage({
          type: 'progress',
          message: `[${langUpper}] Sectie aanmaken...`,
        });

        // Maak een Section aan voor deze taalgroep
        const section = figma.createSection();
        section.name = `${sectionLabel}${langUpper}`;
        sourcePageNode.appendChild(section);
        section.x = groupLeft + (groupWidth + GAP) * (langIndex + 1);
        section.y = groupTop;
        section.resizeWithoutConstraints(groupWidth, groupHeight);

        for (let fi = 0; fi < sourceFrames.length; fi++) {
          const frame = sourceFrames[fi];
          const absBox = absBoxes[fi];

          // Kloon het batch-frame en voeg toe aan de sectie
          const cloned = frame.clone();
          section.appendChild(cloned);

          // Positie relatief aan de sectie (absoluut min groepsoorsprong)
          cloned.x = absBox.x - groupLeft;
          cloned.y = absBox.y - groupTop;

          // Hernoem: B2/Static → B2/Static-DE
          renameBatchFrame(cloned, lang);

          // Update alle teksten in het gekloonde frame op basis van inhoud
          await updateTexts(cloned, textLookup, lang);

          totalProcessed++;

          figma.ui.postMessage({
            type: 'progress',
            message: `[${langUpper}] ${cloned.name} klaar.`,
          });
        }
      }

      figma.ui.postMessage({
        type: 'done',
        message: `Klaar! ${sourceFrames.length} batch(es) × ${languages.length} talen = ${totalProcessed} frames aangemaakt.`,
      });

    } catch (err) {
      figma.ui.postMessage({ type: 'error', message: err.message });
    }
    return;
  }


  // ── TAB 2: Exporteren naar Dropbox ────────────────────────────────────────
  if (msg.type === 'export') {
    const { languages } = msg;

    try {
      const currentPage = figma.currentPage;

      // Zoek alle vertaalde batch-frames op de huidige pagina
      // Een vertaald frame eindigt op -DE, -FR, etc.
      const langSuffixes = languages.map(l => `-${l.toUpperCase()}`);

      const translatedFrames = getPageFrames(currentPage).filter(n =>
        langSuffixes.some(suffix => n.name.toUpperCase().endsWith(suffix))
      );

      if (translatedFrames.length === 0) {
        figma.ui.postMessage({
          type: 'error',
          message: 'Geen vertaalde frames gevonden op deze pagina. Voer eerst stap 1 uit.',
        });
        return;
      }

      // Tel het totaal aantal te exporteren child-frames zodat de UI weet wanneer alles klaar is.
      const totalChildFrames = translatedFrames.reduce(
        (sum, f) => sum + f.children.filter(n => n.type === 'FRAME').length, 0
      );

      figma.ui.postMessage({
        type: 'export-start',
        total: totalChildFrames,
        message: `${translatedFrames.length} vertaalde frame(s) gevonden. Exporteren...`,
      });

      for (const batchFrame of translatedFrames) {
        // Bepaal batchnummer en taal uit de frame-naam
        // Bijv. "B67/Static-DE" → batchNum="B67", lang="DE"
        const batchNum = extractBatchNum(batchFrame.name);
        const langMatch = batchFrame.name.match(/-([A-Z]{2})$/i);
        const lang = langMatch ? langMatch[1].toUpperCase() : null;

        if (!batchNum || !lang) {
          figma.ui.postMessage({
            type: 'progress',
            message: `WAARSCHUWING: kan batchnummer of taal niet bepalen voor '${batchFrame.name}', overgeslagen.`,
          });
          continue;
        }

        // Haal FRAME child-frames op (V1-4x5, V1-9x16, etc.)
        const childFrames = batchFrame.children.filter(n => n.type === 'FRAME');

        if (childFrames.length === 0) {
          figma.ui.postMessage({
            type: 'progress',
            message: `WAARSCHUWING: geen child-frames in '${batchFrame.name}', overgeslagen.`,
          });
          continue;
        }

        for (const child of childFrames) {
          try {
            const bytes = await child.exportAsync({
              format: 'PNG',
              constraint: { type: 'SCALE', value: 2 },
            });

            const { version, format } = extractVersionFormat(child.name);

            figma.ui.postMessage({
              type: 'upload',
              bytes: Array.from(bytes),
              childFrameName: child.name,
              batchNum,
              lang,
              version,
              format,
            });

          } catch (err) {
            figma.ui.postMessage({
              type: 'progress',
              message: `FOUT bij export van '${child.name}': ${err.message}`,
            });
          }
        }
      }

      figma.ui.postMessage({
        type: 'export-done',
        message: 'Alle frames geëxporteerd en verzonden naar Dropbox.',
      });

    } catch (err) {
      figma.ui.postMessage({ type: 'error', message: err.message });
    }
    return;
  }

};
