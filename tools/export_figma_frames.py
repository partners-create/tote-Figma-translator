"""
export_figma_frames.py

Exporteert alle frames van opgegeven Figma-pagina's als PNG via de REST API.
Downloadt de bestanden naar .tmp/exports/{LANG}/.

Gebruik:
    python tools/export_figma_frames.py \
        --file-key <KEY> \
        --pages DE FR NL ES \
        --scale 2 \
        --format png

Output:
    .tmp/exports/{LANG}/{frame-naam}.png
"""

import argparse
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

FIGMA_TOKEN = os.getenv("FIGMA_ACCESS_TOKEN")
BASE_URL = "https://api.figma.com/v1"
RATE_LIMIT_WAIT = 35  # seconden bij 429


def get_page_frames(file_key: str, page_name: str) -> list[dict]:
    """Haalt alle frames op van een specifieke pagina."""
    resp = requests.get(
        f"{BASE_URL}/files/{file_key}",
        headers={"X-Figma-Token": FIGMA_TOKEN},
        params={"depth": 2},
    )
    resp.raise_for_status()
    data = resp.json()

    for page in data["document"]["children"]:
        if page["name"] == page_name:
            return [
                {"id": frame["id"], "name": frame["name"]}
                for frame in page.get("children", [])
                if frame.get("type") == "FRAME"
            ]

    available = [p["name"] for p in data["document"]["children"]]
    raise ValueError(f"Pagina '{page_name}' niet gevonden. Beschikbare pagina's: {available}")


def get_image_urls(file_key: str, node_ids: list[str], scale: float, fmt: str) -> dict:
    """
    Vraagt export-URL's op voor een lijst van node IDs.
    Geeft {node_id: url} terug.
    """
    resp = requests.get(
        f"{BASE_URL}/images/{file_key}",
        headers={"X-Figma-Token": FIGMA_TOKEN},
        params={
            "ids": ",".join(node_ids),
            "scale": scale,
            "format": fmt,
        },
    )

    if resp.status_code == 429:
        print(f"Rate limit bereikt, wacht {RATE_LIMIT_WAIT} seconden...")
        time.sleep(RATE_LIMIT_WAIT)
        return get_image_urls(file_key, node_ids, scale, fmt)

    resp.raise_for_status()
    return resp.json().get("images", {})


def download_image(url: str, dest_path: Path):
    """Download een afbeelding en sla op."""
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_bytes(resp.content)


def sanitize_filename(name: str) -> str:
    """Verwijdert karakters die niet in bestandsnamen mogen."""
    return "".join(c if c.isalnum() or c in "-_." else "-" for c in name)


def main():
    parser = argparse.ArgumentParser(description="Exporteer Figma frames als afbeeldingen")
    parser.add_argument("--file-key", required=True, help="Figma file key")
    parser.add_argument(
        "--pages",
        nargs="+",
        default=["DE", "FR", "NL", "ES"],
        help="Figma-pagina's om te exporteren",
    )
    parser.add_argument("--scale", type=float, default=2.0, help="Exportschaal (default: 2)")
    parser.add_argument("--format", default="png", choices=["png", "jpg", "svg", "pdf"])
    parser.add_argument("--output-dir", default=".tmp/exports", help="Output directory")
    args = parser.parse_args()

    if not FIGMA_TOKEN:
        print("FOUT: FIGMA_ACCESS_TOKEN ontbreekt in .env", file=sys.stderr)
        sys.exit(1)

    output_base = Path(args.output_dir)
    total_downloaded = 0

    for page_name in args.pages:
        print(f"\nVerwerken pagina: {page_name}")

        frames = get_page_frames(args.file_key, page_name)
        if not frames:
            print(f"  Geen frames gevonden op pagina '{page_name}', overgeslagen.")
            continue

        print(f"  {len(frames)} frames gevonden")

        node_ids = [f["id"] for f in frames]
        image_urls = get_image_urls(args.file_key, node_ids, args.scale, args.format)

        output_dir = output_base / page_name
        output_dir.mkdir(parents=True, exist_ok=True)

        for frame in frames:
            url = image_urls.get(frame["id"])
            if not url:
                print(f"  WAARSCHUWING: geen URL voor frame '{frame['name']}', overgeslagen")
                continue

            filename = sanitize_filename(frame["name"]) + f".{args.format}"
            dest = output_dir / filename

            download_image(url, dest)
            print(f"  Gedownload: {dest}")
            total_downloaded += 1

    print(f"\nKlaar. {total_downloaded} bestanden gedownload naar {output_base}")


if __name__ == "__main__":
    main()
