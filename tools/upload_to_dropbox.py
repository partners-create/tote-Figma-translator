"""
upload_to_dropbox.py

Upload alle geëxporteerde frames naar Dropbox met gestructureerde naamgeving.
Verwacht de output van export_figma_frames.py in .tmp/exports/{LANG}/.

Gebruik:
    python tools/upload_to_dropbox.py --batch 12

Output:
    Dropbox: /Creatives/Batch-12/{LANG}/{bestandsnaam}
"""

import argparse
import os
import sys
from pathlib import Path

import dropbox
from dropbox.exceptions import ApiError, AuthError
from dotenv import load_dotenv

load_dotenv()

DROPBOX_TOKEN = os.getenv("DROPBOX_ACCESS_TOKEN")
DROPBOX_BASE = os.getenv("DROPBOX_BASE_PATH", "/Creatives")


def upload_file(dbx: dropbox.Dropbox, local_path: Path, dropbox_path: str):
    """Upload een bestand naar Dropbox, overschrijf als het al bestaat."""
    with local_path.open("rb") as f:
        dbx.files_upload(
            f.read(),
            dropbox_path,
            mode=dropbox.files.WriteMode("overwrite"),
        )


def main():
    parser = argparse.ArgumentParser(description="Upload Figma exports naar Dropbox")
    parser.add_argument("--batch", required=True, help="Batchnummer (bijv: 12)")
    parser.add_argument(
        "--source-dir",
        default=".tmp/exports",
        help="Lokale exportmap (default: .tmp/exports)",
    )
    parser.add_argument(
        "--languages",
        nargs="+",
        default=["DE", "FR", "NL", "ES"],
        help="Talen om te uploaden (subdirectories in source-dir)",
    )
    args = parser.parse_args()

    if not DROPBOX_TOKEN:
        print("FOUT: DROPBOX_ACCESS_TOKEN ontbreekt in .env", file=sys.stderr)
        sys.exit(1)

    try:
        dbx = dropbox.Dropbox(DROPBOX_TOKEN)
        dbx.users_get_current_account()
    except AuthError:
        print("FOUT: Ongeldige Dropbox access token.", file=sys.stderr)
        sys.exit(1)

    batch_label = f"Batch-{args.batch.zfill(2)}"
    source_base = Path(args.source_dir)
    total_uploaded = 0
    failed = []

    for lang in args.languages:
        lang_dir = source_base / lang
        if not lang_dir.exists():
            print(f"Map niet gevonden: {lang_dir}, overgeslagen.")
            continue

        files = list(lang_dir.iterdir())
        if not files:
            print(f"Geen bestanden in {lang_dir}, overgeslagen.")
            continue

        print(f"\nUploaden {len(files)} bestanden voor {lang}...")

        for local_file in sorted(files):
            if not local_file.is_file():
                continue

            dropbox_path = f"{DROPBOX_BASE}/{batch_label}/{lang}/{local_file.name}"

            try:
                upload_file(dbx, local_file, dropbox_path)
                print(f"  Geüpload: {dropbox_path}")
                total_uploaded += 1
            except ApiError as e:
                print(f"  FOUT bij {local_file.name}: {e}")
                failed.append(str(local_file))

    print(f"\nKlaar. {total_uploaded} bestanden geüpload naar Dropbox.")
    if failed:
        print(f"Mislukt ({len(failed)}):")
        for f in failed:
            print(f"  {f}")


if __name__ == "__main__":
    main()
