"""
extract_figma_texts.py

Haalt alle TEXT-nodes op uit een Figma file via de REST API.
Slaat teksten over die zich in logo-lagen bevinden.

Gebruik:
    python tools/extract_figma_texts.py --file-key <KEY> --page <PAGE_NAME>
    python tools/extract_figma_texts.py --file-key <KEY> --all-pages

Output:
    .tmp/texts.json
"""

import argparse
import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

FIGMA_TOKEN = os.getenv("FIGMA_ACCESS_TOKEN")
BASE_URL = "https://api.figma.com/v1"


def get_file(file_key: str) -> dict:
    resp = requests.get(
        f"{BASE_URL}/files/{file_key}",
        headers={"X-Figma-Token": FIGMA_TOKEN},
    )
    resp.raise_for_status()
    return resp.json()


def find_page(document: dict, page_name: str) -> dict:
    for child in document.get("children", []):
        if child["name"] == page_name:
            return child
    names = [c["name"] for c in document.get("children", [])]
    raise ValueError(f"Pagina '{page_name}' niet gevonden. Beschikbare pagina's: {names}")


def is_logo_ancestor(ancestors: list[str]) -> bool:
    """Geeft True als een van de voorouder-laagnamen 'logo' bevat."""
    return any("logo" in name.lower() for name in ancestors)


def collect_text_nodes(node: dict, ancestors: list[str], frame_name: str, results: list):
    """Doorloopt recursief alle nodes en verzamelt TEXT-nodes."""
    current_ancestors = ancestors + [node.get("name", "")]

    if node.get("type") == "TEXT":
        if is_logo_ancestor(ancestors):
            return
        text = node.get("characters", "").strip()
        if text:
            results.append({
                "node_id": node["id"],
                "original_text": text,
                "layer_path": " > ".join(current_ancestors),
                "frame_name": frame_name,
            })
        return

    # Bepaal frame_name op het hoogste niveau
    if node.get("type") == "FRAME" and not frame_name:
        frame_name = node.get("name", "")

    for child in node.get("children", []):
        collect_text_nodes(child, current_ancestors, frame_name, results)


def main():
    parser = argparse.ArgumentParser(description="Extraheer tekst uit Figma file")
    parser.add_argument("--file-key", required=True, help="Figma file key uit de URL")
    page_group = parser.add_mutually_exclusive_group(required=True)
    page_group.add_argument("--page", help="Naam van één Figma-pagina")
    page_group.add_argument("--all-pages", action="store_true", help="Extraheer tekst uit alle pagina's")
    args = parser.parse_args()

    if not FIGMA_TOKEN:
        print("FOUT: FIGMA_ACCESS_TOKEN ontbreekt in .env", file=sys.stderr)
        sys.exit(1)

    print(f"Ophalen Figma file: {args.file_key}")
    data = get_file(args.file_key)

    document = data.get("document", {})

    if args.all_pages:
        pages = document.get("children", [])
        print(f"{len(pages)} pagina's gevonden: {[p['name'] for p in pages]}")
    else:
        pages = [find_page(document, args.page)]
        print(f"Pagina gevonden: '{args.page}' ({len(pages[0].get('children', []))} frames)")

    results = []
    for page in pages:
        for frame in page.get("children", []):
            frame_name = frame.get("name", "")
            collect_text_nodes(frame, [], frame_name, results)

    print(f"Gevonden: {len(results)} tekstelementen (over {len(pages)} pagina's)")

    output_path = Path(".tmp/texts.json")
    output_path.parent.mkdir(exist_ok=True)
    output_path.write_text(json.dumps(results, indent=2, ensure_ascii=False))

    print(f"Opgeslagen: {output_path}")


if __name__ == "__main__":
    main()
