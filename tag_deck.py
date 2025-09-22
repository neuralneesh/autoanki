import os
import csv
import zipfile
import shutil
import sqlite3
import time
from typing import Tuple

try:
    import zstandard as zstd
    HAVE_ZSTD = True
except Exception:
    HAVE_ZSTD = False

TEMP_DIR = "temp_folder"

def unzip_apkg(apkg_path: str, out_dir: str) -> None:
    if os.path.exists(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    with zipfile.ZipFile(apkg_path, "r") as zf:
        zf.extractall(out_dir)

def find_db(out_dir: str) -> Tuple[str, str]:
    """
    Returns (db_path, db_kind) where db_kind ∈ {"anki2","anki21","anki21b"}.
    """
    files = os.listdir(out_dir)
    for name in files:
        if name.endswith(".anki21b"):
            return os.path.join(out_dir, name), "anki21b"
    for name in files:
        if name.endswith(".anki21"):
            return os.path.join(out_dir, name), "anki21"
    for name in files:
        if name.endswith(".anki2"):
            return os.path.join(out_dir, name), "anki2"
    raise FileNotFoundError("No collection.anki21b/.anki21/.anki2 found in package")

def decompress_anki21b(path_in: str, path_out: str) -> None:
    if not HAVE_ZSTD:
        raise RuntimeError("collection.anki21b found but zstandard not installed. Run: pip install zstandard")
    with open(path_in, "rb") as f_in, open(path_out, "wb") as f_out:
        zstd.ZstdDecompressor().copy_stream(f_in, f_out)

def recompress_anki21(path_in: str, path_out: str) -> None:
    if not HAVE_ZSTD:
        raise RuntimeError("Need zstandard to recompress .anki21 → .anki21b. Run: pip install zstandard")
    with open(path_in, "rb") as f_in, open(path_out, "wb") as f_out:
        zstd.ZstdCompressor(level=3).copy_stream(f_in, f_out)

def rezip_apkg(out_apkg_path: str, from_dir: str) -> None:
    if os.path.exists(out_apkg_path):
        os.remove(out_apkg_path)
    with zipfile.ZipFile(out_apkg_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(from_dir):
            for fn in files:
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, from_dir)
                zf.write(full, rel)

def canonicalize_tags(existing: str, new_tag: str) -> str:
    """
    Anki stores tags as a single space-separated string with trailing space.
    Ensure uniqueness and keep the trailing space.
    """
    existing = (existing or "").strip()
    parts = [t for t in existing.split(" ") if t]
    if new_tag and new_tag not in parts:
        parts.append(new_tag)
    return (" ".join(parts) + " ").strip() + " " if parts else ""

def tag_deck(cards_csv: str, apkg_path: str) -> None:
    # 1) Unpack
    unzip_apkg(apkg_path, TEMP_DIR)

    # 2) Locate DB
    db_path, kind = find_db(TEMP_DIR)

    # If compressed, decompress and REMOVE the original .anki21b so we can't accidentally re-zip the stale DB
    original_was_b = (kind == "anki21b")
    if original_was_b:
        decompressed_path = os.path.join(TEMP_DIR, "collection.anki21")
        decompress_anki21b(db_path, decompressed_path)
        os.remove(db_path)                 # remove stale .anki21b
        db_path = decompressed_path        # work on collection.anki21
        kind = "anki21"

    # 3) Read learning_cards.csv (we'll use the 'tag' column directly)
    with open(cards_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # 4) Open SQLite and apply tags
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON;")

    # Speed up on temp copy
    cur.execute("PRAGMA journal_mode=OFF;")
    cur.execute("PRAGMA synchronous=OFF;")

    # Build set of db GUIDs for quick membership test
    cur.execute("SELECT guid FROM notes;")
    db_guids = {r[0] for r in cur.fetchall()}

    now = int(time.time())
    matched = skipped = missing = 0

    for r in rows:
        guid = (r.get("guid") or "").strip()
        tag  = (r.get("tag")  or "").strip()
        if not guid or not tag:
            skipped += 1
            continue
        if guid not in db_guids:
            missing += 1
            continue

        cur.execute("SELECT id, tags FROM notes WHERE guid = ?", (guid,))
        row = cur.fetchone()
        if not row:
            missing += 1
            continue
        nid, existing_tags = row
        new_tags = canonicalize_tags(existing_tags, tag)

        cur.execute("UPDATE notes SET tags = ?, mod = ?, usn = 0 WHERE id = ?",
                    (new_tags, now, nid))
        matched += 1

    conn.commit()

    # Optional: verify at least one updated note has the new tag
    # (Pick the first CSV row with a tag and check it)
    sample_guid = next(( (r.get("guid") or "").strip() for r in rows if (r.get("tag") or "").strip() ), None)
    if sample_guid:
        cur.execute("SELECT tags FROM notes WHERE guid = ?", (sample_guid,))
        check = cur.fetchone()
        print("Sample updated note tags:", check[0] if check else "<not found>")

    conn.close()

    # 5) If original was compressed, recompress UPDATED .anki21 back to .anki21b and remove .anki21
    if original_was_b:
        recompressed = os.path.join(TEMP_DIR, "collection.anki21b")
        recompress_anki21(db_path, recompressed)
        os.remove(db_path)  # remove .anki21 so only .anki21b remains in package
        final_db_for_zip = recompressed
    else:
        final_db_for_zip = db_path  # .anki21 or .anki2 stays as-is

    # 6) Re-zip package (whatever is in TEMP_DIR)
    out_apkg = apkg_path.replace(".apkg", "_tagged.apkg")
    rezip_apkg(out_apkg, TEMP_DIR)

    # 7) Cleanup
    shutil.rmtree(TEMP_DIR, ignore_errors=True)

    print(f"✅ Finished tagging. Matched: {matched}, Skipped (no tag/guid): {skipped}, Missing (guid not in DB): {missing}")
    print(f"📦 Tagged deck saved to: {out_apkg}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) != 3:
        print("Usage: python tag_deck.py learning_cards.csv anki_deck.apkg")
        sys.exit(1)
    tag_deck(sys.argv[1], sys.argv[2])
