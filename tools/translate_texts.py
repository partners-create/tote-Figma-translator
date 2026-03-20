"""
translate_texts.py

Vertaalt teksten uit .tmp/texts.json via de Claude API naar alle doeltalen.
Gebruikt merkcontext (TØTE brand brief) als systeem-prompt voor native marketing copy.
Stuurt teksten in batches van max 25 per API-call.
Dedupliceert identieke strings voor verzending om API-gebruik te minimaliseren.

Gebruik:
    python tools/translate_texts.py --languages de fr nl es

Output:
    .tmp/translations.json
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
MODEL = "claude-sonnet-4-6"
BATCH_SIZE = 25

# Taalcodes → volledige namen voor de vertaalprompt
LANG_NAMES = {
    "nl": "Dutch",
    "de": "German",
    "fr": "French",
    "es": "Spanish",
    "it": "Italian",
    "pl": "Polish",
    "pt": "Portuguese",
    "sv": "Swedish",
    "da": "Danish",
    "fi": "Finnish",
    "nb": "Norwegian",
}

# Productnamen en merkzinnen die bewust onvertaald blijven in alle talen
NEVER_TRANSLATE_TERMS = {
    "tøte", "the tøte bag", "the siv bag", "the zipper bag",
    "designed to simplify", "one bag. one choice. always right.",
    "siv | black", "siv | beige", "siv | brown", "siv | navy",
    "alta", "the alta bag",
    "alva", "the alva bag", "fin carry", "fin move", "wide-strap tøte bag",
}

BRAND_SYSTEM_PROMPT = """You are a translator for TØTE, a premium bag brand. \
Your primary task is to translate faithfully — meaning and structure of the original \
must be preserved as closely as possible. Only adapt wording when a literal translation \
would sound unnatural or lose its marketing punch in the target language. \
Never invent new sentences or ideas that aren't in the original.

ABOUT TØTE:
Premium unisex crossbody tote bags for everyday use. Philosophy: one bag is enough. \
Minimal, functional, intentional.

TONE:
Confident. Calm. Direct. Never hype-driven. Match the rhythm and brevity of the original.

TRANSLATION APPROACH:
1. Translate as closely as possible to the original — same structure, same meaning.
2. If the literal translation sounds robotic or unnatural, adjust the phrasing minimally \
   so it reads naturally in the target language — without changing the meaning.
3. Never replace the original idea with a different one, even if it sounds "better".
Exception for German (DE): see the dedicated GERMAN section below — structural rules differ.

EXAMPLES (right vs wrong):
- "Spacious by Design" → NL: "Ruim by design" ✓ / "Ruim. Bewust." ✗ (changed meaning)
- "One Bag for all" → NL: "Één tas voor alles" ✓ / "Één tas. Alles geregeld." ✗ (added idea)
- "Comfortable Crossbody Carry" → NL: "Comfortabel crossbody draaggemak" ✓
- "Thoughtful Compartment Design" → NL: "Doordacht vakkendesign" ✓ / "Elk vak. Doordacht." ✗

NEVER TRANSLATE (keep exactly as written, in every language):
TØTE | The TØTE Bag | The SIV Bag | The Zipper Bag | The ALTA Bag | The ALVA Bag | \
FIN Carry | FIN Move | Wide-Strap TØTE Bag | Designed To Simplify | One bag. One choice. Always right.

PER LANGUAGE — only adjust tone minimally where needed:
- Dutch (NL): direct, minimal. Natural Dutch marketing phrasing.
- German (DE): see GERMAN section below.
- French (FR): elegant, natural flow. Don't over-formalize.
- Spanish (ES): warm but controlled. No exclamation marks.
- Italian (IT): natural, refined. Not stiff.
- Danish (DA): clean, minimal. Scandinavian directness.
- Swedish (SV): calm, modern. Keep it concise.
- Portuguese (PT): natural, warm. Not stiff or overly formal.

GERMAN (DE) — These rules override the general TRANSLATION APPROACH for German only:
STRUCTURAL FREEDOM: You do not need to follow the English sentence structure. \
German grammar and natural German expression come first. \
If the English structure produces awkward German, rewrite the sentence completely. \
The result must sound like a native German copywriter wrote it — not like a translation.

Address form: always "du" (never "Sie").

Grammar — TØTE and all bag names are feminine (like "Tasche"). Articles change by case:
- Nominative (subject): die TØTE — "Die TØTE bietet Platz für alles."
- Accusative (direction/fitting into): die TØTE — "In die TØTE passt alles rein." \
  (passt rein = direction → accusative)
- Dative (static location, after in/mit/bei/von): der TØTE — "In der TØTE ist alles verstaut." \
  (ist = static → dative)
Feminine pronouns: sie (she/it), ihr (her/its — dative).

NEVER use "tragen / mittragen / halten" for a bag HOLDING CONTENTS — unnatural in German advertising.
USE INSTEAD: "bietet Platz für" / "fasst alles" / "nimmt alles auf" / \
"mit Platz für" / "für alles, was du brauchst"
Exception: "tragen" and compounds (Tragekomfort, Trageweise, Tragegewicht) ARE allowed \
when describing the user's experience of wearing or carrying the bag — NOT the bag holding items.
Example: "Comfortable Crossbody Carry" → "Bequemer Crossbody-Tragekomfort" ✓ / \
"Bequemes Tragen am Crossbody" ✗ (English-style preposition construction)
AVOID English-style prepositional constructions like "Tragen am Crossbody" — \
USE German compound nouns: "Crossbody-Tragekomfort", "Umhänge-Komfort"

Key verb and word adaptations:
- "carries / holds everything" → "bietet Platz für alles"
- "lightweight" → "leicht" (NOT "leichtgewichtig")
- "minimal" → "schlicht" (NOT "minimal")
- "made to move with you" → "begleitet dich durch den Tag"
- "does it all" → "für alles"
- "store everything" → "In der [bag] kann man alles verstauen"
- "works hard" → "überzeugt durch Funktion"
- "durable" → "beständig" (NOT "langlebig")
- "secure / secured" → "mit Reißverschluss verschließbar" (NOT "gesichert")
- "spacious" → "geräumig"
- "adjustable" → always add the noun: "verstellbarer Gurt" (NOT just "verstellbar")
- "everyday" → "im Alltag" or rephrase (NOT "alltäglich" — sounds boring)
- "companion" → avoid "Begleiter" in headlines; find a concrete word

Grammar patterns to AVOID:
- Passive participles: NOT "gesichert mit" / "gemacht mit" → \
  USE "mit X verschließbar" / "aus X gefertigt"
- Dangling "und mit einer/einem X" — write a separate sentence instead
- "ohne zu [infinitive]" — replace with a positive description
- Multiple superlatives in one line — pick one strong claim
- Redundant intensifiers: NOT "Dein neuer liebster Alltagsbegleiter" → \
  "Dein neuer Alltagsbegleiter"

Preferred German vocabulary: "schlichte Silhouette", "minimalistisches Design", \
"begleitet dich durch den Tag", "überzeugt durch Funktion", "beständig", "geräumig"

Final check for every German line: would a native German copywriter actually write this? \
If no — rewrite.

ALWAYS TRANSLATE EVERY ITEM — even single words, even short labels. \
If a word is genuinely used unchanged in the target language (e.g. "weekend" in Dutch), \
you may keep it — but only if native speakers would actually use that word. \
Never leave an item untranslated just because it is short or seems obvious.

OUTPUT RULE:
Return ONLY the translation. No explanations. No alternatives. \
Preserve original line breaks (\\n). Keep ALL-CAPS if the original is ALL-CAPS."""


def parse_numbered_list(raw: str, expected: int) -> list[str] | None:
    """Parseer een genummerde lijst (1. ...\n2. ...) naar een Python-lijst."""
    import re
    lines = raw.strip().splitlines()
    results = []
    for line in lines:
        # Match "1. tekst", "1) tekst", of gewoon een lege regel overslaan
        m = re.match(r'^\d+[.)]\s*(.*)', line)
        if m:
            results.append(m.group(1))
    if len(results) == expected:
        return results
    return None


def translate_batch(
    client: anthropic.Anthropic,
    texts: list[str],
    target_lang: str,
    context: dict | None = None,
) -> tuple[list[str], list[dict]]:
    """
    Stuurt een batch teksten naar Claude en geeft (vertalingen, review_flags) terug.
    review_flags: lijst van dicts met 'index', 'original', 'reason'.
    """
    import re as _re
    lang_name = LANG_NAMES.get(target_lang.lower(), target_lang.upper())
    n = len(texts)

    numbered_input = "\n".join(f"{i+1}. {t}" for i, t in enumerate(texts))

    context_block = ""
    if context:
        context_block = (
            f"BATCH CONTEXT:\n"
            f"Ad angle: {context.get('ad_angle', '')}\n"
            f"Persona: {context.get('persona', '')}\n"
            f"Benefit: {context.get('benefit', '')}\n"
            f"Funnel position: {context.get('funnel_position', '')}\n"
            f"Tone: {context.get('tone', '')}\n"
            f"Intent: {context.get('intent', '')}\n\n"
        )

    prompt = (
        f"{context_block}"
        f"Translate the following {n} English marketing text(s) to {lang_name}.\n"
        f"Return ONLY a numbered list with exactly {n} items in the same order.\n"
        f"Format: '1. translation' on each line.\n"
        f"If a translation required heavy adaptation or may need human review, "
        f"append ' | REVIEW: brief reason' after the translation on that line only.\n"
        f"No other explanations, no extra text.\n\n"
        f"{numbered_input}"
    )

    for attempt in range(2):
        try:
            message = client.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=BRAND_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = message.content[0].text.strip()

            translations = []
            review_flags = []
            for line in raw.splitlines():
                m = _re.match(r'^\d+[.)]\s*(.*)', line)
                if not m:
                    continue
                parts = m.group(1).split(' | REVIEW: ', 1)
                translation = parts[0].strip()
                reason = parts[1].strip() if len(parts) > 1 else None
                translations.append(translation)
                if reason:
                    idx = len(translations) - 1
                    review_flags.append({
                        'index': idx,
                        'original': texts[idx] if idx < len(texts) else '',
                        'reason': reason,
                    })

            if len(translations) == n:
                return translations, review_flags

            print(f"  WAARSCHUWING: parse mislukt (poging {attempt + 1}), {len(raw)} tekens ontvangen. Retry...")
            if attempt == 0:
                time.sleep(2)

        except anthropic.RateLimitError:
            print("  Rate limit bereikt, wacht 30 seconden...")
            time.sleep(30)
            return translate_batch(client, texts, target_lang, context)

        except anthropic.APIError as e:
            print(f"  API fout: {e}")
            if attempt == 0:
                time.sleep(5)

    # Fallback: gebruik originele teksten
    print(f"  FOUT: kon batch niet vertalen naar {target_lang.upper()}, gebruik originelen als fallback.")
    return texts, []


def translate_single(client: anthropic.Anthropic, text: str, target_lang: str) -> str | None:
    """Hervertaalt één tekst met een expliciete instructie om te vertalen (retry voor LET OP items)."""
    lang_name = LANG_NAMES.get(target_lang.lower(), target_lang.upper())

    prompt = (
        f"Translate this English marketing text to {lang_name}.\n"
        f"YOU MUST provide a translation — do not return the original English text unchanged.\n"
        f"Exception: keep brand/product names as-is (TØTE, SIV, ALTA, The TØTE Bag, etc.).\n"
        f"Return ONLY the translated text. No explanations.\n\n"
        f"{text}"
    )

    try:
        message = client.messages.create(
            model=MODEL,
            max_tokens=256,
            system=BRAND_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        result = message.content[0].text.strip()
        return result if result else None
    except anthropic.APIError as e:
        print(f"  Retry fout: {e}")
        return None


def is_layer_path(text: str) -> bool:
    """Detecteert Figma layer/frame-paden op basis van het aantal slashes (≥3 = pad, geen copy)."""
    return text.count('/') >= 3


def analyze_context(client: anthropic.Anthropic, texts: list[str]) -> dict | None:
    """
    Analyseert de advertentiecopy en geeft merkcontext terug als dict.
    Geeft None terug bij fouten — niet-blokkerend.
    """
    copy_texts = [t for t in texts if not is_layer_path(t)]
    if not copy_texts:
        return None

    text_list = "\n".join(f"{i+1}. {t}" for i, t in enumerate(copy_texts[:40]))

    prompt = (
        "Analyze the following English marketing copy from a single ad creative for TØTE bags.\n\n"
        "Return a JSON object with exactly these keys:\n"
        '{\n'
        '  "ad_angle": "what claim or message this ad leads with (1 sentence)",\n'
        '  "persona": "who this ad speaks to (1 sentence)",\n'
        '  "benefit": "the product benefit or use case being highlighted (1 sentence)",\n'
        '  "funnel_position": "TOF / MOF / BOF",\n'
        '  "tone": "2-3 words describing the emotional tone",\n'
        '  "intent": "the core message in 2-3 sentences — what should the reader feel or do"\n'
        "}\n\n"
        "Return ONLY valid JSON. No markdown, no code fences, no explanations.\n\n"
        f"AD COPY:\n{text_list}"
    )

    try:
        message = client.messages.create(
            model=MODEL,
            max_tokens=512,
            system=BRAND_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = message.content[0].text.strip()
        # Strip optionele markdown code fences
        if raw.startswith("```"):
            parts = raw.split("```")
            raw = parts[1] if len(parts) > 1 else raw
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())
    except Exception as e:
        print(f"  Context-analyse mislukt (niet-blokkerend): {e}")
        return None


def translate_all(nodes: list[dict], languages: list[str]) -> dict:
    """
    Vertaalt alle teksten naar alle doeltalen.
    Voert eerst één context-analyse uit voor betere vertalingen.
    Dedupliceert identieke strings voor verzending.
    Layer paths (Figma-namen met ≥3 slashes) worden overgeslagen — altijd origineel gehouden.
    Geeft een dict terug: {node_id: {en: "...", de: "...", ...}}
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    translations = {
        node["node_id"]: {"en": node["original_text"]}
        for node in nodes
    }

    all_texts = [node["original_text"] for node in nodes]
    node_ids = [node["node_id"] for node in nodes]

    # Dedupliceer — behoud volgorde, verwijder duplicaten
    unique_texts = list(dict.fromkeys(all_texts))
    total_count = len(all_texts)
    unique_count = len(unique_texts)

    if unique_count < total_count:
        print(f"Deduplicatie: {unique_count} unieke teksten (van {total_count} totaal — {total_count - unique_count} duplicaten overgeslagen)")
    else:
        print(f"Geladen: {total_count} teksten (geen duplicaten)")

    # Splits: layer paths worden nooit vertaald, overige teksten wel
    translatable = [(i, t) for i, t in enumerate(unique_texts) if not is_layer_path(t)]
    translatable_texts = [t for _, t in translatable]
    translatable_indices = [i for i, _ in translatable]
    skipped_count = unique_count - len(translatable)
    if skipped_count:
        print(f"Layer paths overgeslagen (nooit vertalen): {skipped_count} item(s)")

    # ── Context-analyse (eenmalig, gedeeld door alle talen) ──
    ad_context = None
    if translatable_texts:
        print("Advertentiecontext analyseren...")
        ad_context = analyze_context(client, translatable_texts)
        if ad_context:
            print(f"Context: {ad_context.get('funnel_position', '?')} · {ad_context.get('tone', '?')}")
            intent_preview = ad_context.get('intent', '')[:100]
            print(f"Intent: {intent_preview}")

    all_review_warnings: list[dict] = []

    for lang in languages:
        lang_name = LANG_NAMES.get(lang.lower(), lang.upper())
        print(f"Vertalen naar {lang.upper()} ({lang_name})...")

        # Start met originelen — layer paths worden nooit overschreven
        unique_translated: list[str] = list(unique_texts)
        lang_reviews: list[dict] = []

        for batch_start in range(0, len(translatable_texts), BATCH_SIZE):
            batch = translatable_texts[batch_start: batch_start + BATCH_SIZE]
            batch_num = batch_start // BATCH_SIZE + 1
            total_batches = (len(translatable_texts) + BATCH_SIZE - 1) // BATCH_SIZE
            print(f"  Batch {batch_num}/{total_batches} ({len(batch)} teksten)...")

            translated, review_flags = translate_batch(client, batch, lang, ad_context)

            # Print REVIEW flags direct naar stdout
            for flag in review_flags:
                orig_preview = flag['original'][:50]
                print(f"  ⚠ REVIEW [{lang.upper()}]: \"{orig_preview}\" — {flag['reason']}")
                lang_reviews.append({**flag, 'lang': lang.upper()})

            for j, text in enumerate(translated):
                global_idx = translatable_indices[batch_start + j]
                original = unique_texts[global_idx]
                text_str = str(text).strip()
                if not text_str:
                    print(f"  WAARSCHUWING: lege vertaling voor '{original[:40]}', gebruik origineel als fallback")
                else:
                    unique_translated[global_idx] = text_str

        # Retry items die identiek zijn aan het origineel (mogelijk overgeslagen door Claude)
        retry_count = 0
        for idx in translatable_indices:
            original = unique_texts[idx]
            translated_text = unique_translated[idx]
            if translated_text.lower() == original.lower() and len(original) > 4:
                if original.lower() in NEVER_TRANSLATE_TERMS:
                    print(f"  OK (merknaam): '{original[:50]}'")
                else:
                    print(f"  LET OP (onvertaald?): '{original[:50]}' — retry...")
                    retry_result = translate_single(client, original, lang)
                    retry_count += 1
                    if retry_result and retry_result.lower() != original.lower():
                        print(f"  ✓ Hervertaald: '{original[:40]}' → '{retry_result[:40]}'")
                        unique_translated[idx] = retry_result
                    else:
                        print(f"  ○ Bewust ongewijzigd (taalkundig correct): '{original[:40]}'")

        # Flag teksten die na alle retries nog steeds gelijk zijn aan het origineel
        for idx in translatable_indices:
            original = unique_texts[idx]
            final = unique_translated[idx]
            if final.lower() == original.lower() and len(original) > 4 \
                    and original.lower() not in NEVER_TRANSLATE_TERMS:
                print(f"  ⚠ NIET VERTAALD [{lang.upper()}]: '{original[:50]}'")
                lang_reviews.append({
                    'lang': lang.upper(),
                    'original': original,
                    'reason': 'mogelijk niet vertaald — zelfde als origineel Engels',
                })

        # Bouw mapping: originele tekst → vertaling
        translation_map = dict(zip(unique_texts, unique_translated))

        # Map terug naar alle node_ids (ook duplicaten)
        for node_id, original_text in zip(node_ids, all_texts):
            translations[node_id][lang] = translation_map[original_text]

        all_review_warnings.extend(lang_reviews)
        review_suffix = f", {len(lang_reviews)} REVIEW-items" if lang_reviews else ""
        suffix = f", {retry_count} hervertaald na retry" if retry_count else ""
        print(f"  {len(translatable)} teksten vertaald naar {lang.upper()}{suffix}{review_suffix}")

    # Samenvattende lijst van alle warnings
    if all_review_warnings:
        print(f"\n── REVIEW SAMENVATTING ({len(all_review_warnings)} items) ──")
        for w in all_review_warnings:
            print(f"  ⚠ [{w['lang']}] \"{w['original'][:50]}\" — {w['reason']}")

    return translations


def main():
    parser = argparse.ArgumentParser(description="Vertaal Figma teksten via Claude (merkgerichte marketing copy)")
    parser.add_argument(
        "--languages",
        nargs="+",
        default=["de", "fr", "nl", "es"],
        help="Doeltalen (bijv: de fr nl es)",
    )
    parser.add_argument(
        "--input",
        default=".tmp/texts.json",
        help="Pad naar texts.json (default: .tmp/texts.json)",
    )
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Sla al vertaalde teksten over (vergelijk op Engelse bronwaarde).",
    )
    args = parser.parse_args()

    if not ANTHROPIC_API_KEY:
        print("FOUT: ANTHROPIC_API_KEY ontbreekt in .env", file=sys.stderr)
        print("Voeg je Anthropic API key toe: https://console.anthropic.com", file=sys.stderr)
        sys.exit(1)

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"FOUT: {input_path} niet gevonden. Voer eerst extract_figma_texts.py uit.", file=sys.stderr)
        sys.exit(1)

    nodes = json.loads(input_path.read_text())
    print(f"Geladen: {len(nodes)} tekstelementen uit {input_path}")
    print(f"Model: {MODEL} | Batch-grootte: {BATCH_SIZE}")

    existing_translations = {}
    if args.incremental:
        existing_path = Path(".tmp/translations.json")
        if existing_path.exists():
            existing_translations = json.loads(existing_path.read_text())
            already_translated = {
                langs["en"]
                for langs in existing_translations.values()
                if langs.get("en")
            }
            before = len(nodes)
            nodes = [n for n in nodes if n["original_text"] not in already_translated]
            print(f"Incrementeel: {before - len(nodes)} teksten overgeslagen (al vertaald), {len(nodes)} nieuw te vertalen.")
        else:
            print("Geen bestaand translations.json gevonden — volledige vertaling.")

    new_translations = translate_all(nodes, args.languages)
    merged = {**existing_translations, **new_translations}

    output_path = Path(".tmp/translations.json")
    output_path.write_text(json.dumps(merged, indent=2, ensure_ascii=False))

    print(f"\nKlaar. Opgeslagen: {output_path}")
    print(f"Vertaald naar: {', '.join(l.upper() for l in args.languages)}")


if __name__ == "__main__":
    main()
