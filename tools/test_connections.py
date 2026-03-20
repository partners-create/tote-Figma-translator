"""
test_connections.py

Valideert of alle API-sleutels correct zijn ingesteld voordat je de pipeline draait.
Geeft duidelijke ✓/✗ feedback per verbinding.

Gebruik:
    python tools/test_connections.py
"""

import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

FIGMA_TOKEN = os.getenv("FIGMA_ACCESS_TOKEN")
FIGMA_FILE_KEY = os.getenv("FIGMA_FILE_KEY")
DEEPL_API_KEY = os.getenv("DEEPL_API_KEY")
DROPBOX_TOKEN = os.getenv("DROPBOX_ACCESS_TOKEN")

DEEPL_URL = "https://api-free.deepl.com/v2/translate"

OK = "✓"
FAIL = "✗"


def check_figma_token():
    if not FIGMA_TOKEN:
        print(f"  {FAIL} FIGMA_ACCESS_TOKEN ontbreekt in .env")
        return False
    try:
        resp = requests.get(
            "https://api.figma.com/v1/me",
            headers={"X-Figma-Token": FIGMA_TOKEN},
            timeout=10,
        )
        if resp.status_code == 200:
            name = resp.json().get("email", "onbekend")
            print(f"  {OK} Figma token geldig — account: {name}")
            return True
        elif resp.status_code == 403:
            print(f"  {FAIL} Figma token ongeldig of verlopen (403)")
        else:
            print(f"  {FAIL} Figma API fout: HTTP {resp.status_code}")
    except requests.RequestException as e:
        print(f"  {FAIL} Verbinding mislukt: {e}")
    return False


def check_figma_file():
    if not FIGMA_FILE_KEY:
        print(f"  {FAIL} FIGMA_FILE_KEY ontbreekt in .env")
        return False
    if not FIGMA_TOKEN:
        print(f"  {FAIL} Sla dit over — FIGMA_ACCESS_TOKEN ontbreekt")
        return False
    try:
        resp = requests.get(
            f"https://api.figma.com/v1/files/{FIGMA_FILE_KEY}",
            headers={"X-Figma-Token": FIGMA_TOKEN},
            params={"depth": 1},
            timeout=15,
        )
        if resp.status_code == 200:
            name = resp.json().get("name", "onbekend")
            pages = [p["name"] for p in resp.json()["document"]["children"]]
            print(f"  {OK} Figma file bereikbaar — '{name}'")
            print(f"     Pagina's: {', '.join(pages)}")
            return True
        elif resp.status_code == 404:
            print(f"  {FAIL} File niet gevonden. Controleer FIGMA_FILE_KEY.")
        else:
            print(f"  {FAIL} Figma API fout: HTTP {resp.status_code}")
    except requests.RequestException as e:
        print(f"  {FAIL} Verbinding mislukt: {e}")
    return False


def check_deepl():
    if not DEEPL_API_KEY:
        print(f"  {FAIL} DEEPL_API_KEY ontbreekt in .env")
        return False
    try:
        resp = requests.post(
            DEEPL_URL,
            headers={"Authorization": f"DeepL-Auth-Key {DEEPL_API_KEY}"},
            json={"text": ["Hello"], "target_lang": "DE"},
            timeout=10,
        )
        if resp.status_code == 200:
            result = resp.json()["translations"][0]["text"]
            print(f"  {OK} DeepL API werkt — 'Hello' → '{result}'")
            # Toon ook verbruik
            usage_resp = requests.get(
                "https://api-free.deepl.com/v2/usage",
                headers={"Authorization": f"DeepL-Auth-Key {DEEPL_API_KEY}"},
                timeout=10,
            )
            if usage_resp.status_code == 200:
                u = usage_resp.json()
                used = u.get("character_count", 0)
                limit = u.get("character_limit", 0)
                print(f"     Gebruik: {used:,} / {limit:,} karakters ({100*used/limit:.1f}%)")
            return True
        elif resp.status_code == 403:
            print(f"  {FAIL} DeepL API key ongeldig (403)")
        elif resp.status_code == 456:
            print(f"  {FAIL} DeepL quotum overschreden (456) — maandlimiet bereikt")
        else:
            print(f"  {FAIL} DeepL API fout: HTTP {resp.status_code} — {resp.text[:100]}")
    except requests.RequestException as e:
        print(f"  {FAIL} Verbinding mislukt: {e}")

    print(f"     Hint: gebruik je DeepL Pro? Pas DEEPL_URL aan naar api.deepl.com in translate_texts.py")
    return False


def check_dropbox():
    if not DROPBOX_TOKEN:
        print(f"  {FAIL} DROPBOX_ACCESS_TOKEN ontbreekt in .env")
        return False
    try:
        resp = requests.post(
            "https://api.dropboxapi.com/2/users/get_current_account",
            headers={
                "Authorization": f"Bearer {DROPBOX_TOKEN}",
                "Content-Type": "application/json",
            },
            data="null",
            timeout=10,
        )
        if resp.status_code == 200:
            data = resp.json()
            email = data.get("email", "onbekend")
            name = data.get("name", {}).get("display_name", "onbekend")
            print(f"  {OK} Dropbox token geldig — account: {name} ({email})")
            return True
        elif resp.status_code == 401:
            print(f"  {FAIL} Dropbox token ongeldig of verlopen (401)")
            print(f"     Genereer een nieuw token via: https://www.dropbox.com/developers/apps")
        else:
            print(f"  {FAIL} Dropbox API fout: HTTP {resp.status_code} — {resp.text[:100]}")
    except requests.RequestException as e:
        print(f"  {FAIL} Verbinding mislukt: {e}")
    return False


def main():
    print("=" * 50)
    print("Creative Translator — Verbindingstest")
    print("=" * 50)

    all_ok = True

    print("\n[1] Figma Access Token")
    if not check_figma_token():
        all_ok = False

    print("\n[2] Figma File Key")
    if not check_figma_file():
        all_ok = False

    print("\n[3] DeepL API")
    if not check_deepl():
        all_ok = False

    print("\n[4] Dropbox")
    if not check_dropbox():
        all_ok = False

    print("\n" + "=" * 50)
    if all_ok:
        print(f"{OK} Alles werkt. Je kunt de pipeline starten.")
        print("\nVolgende stap:")
        print("  python tools/extract_figma_texts.py --file-key $FIGMA_FILE_KEY --page Feb-Week7")
    else:
        print(f"{FAIL} Een of meer verbindingen mislukten. Los dit op voor je verdergaat.")
        sys.exit(1)


if __name__ == "__main__":
    main()
