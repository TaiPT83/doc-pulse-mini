import json
import os
import time
from pathlib import Path
from typing import Dict

from dotenv import load_dotenv
from google import genai

from src.scraper import OUTPUT_DIR, run_scrape
from src.uploader import (
    CHUNK_OVERLAP_TOKENS,
    CHUNK_SIZE_TOKENS,
    estimate_chunks,
    get_or_create_store,
)

TARGET_COUNT = int(os.getenv("TARGET_COUNT", "50"))


def get_manifest_file() -> Path:
    return Path(os.getenv("STATE_DIR", ".state")) / "manifest.json"


def load_manifest(manifest_file: Path) -> Dict[str, Dict]:
    if not manifest_file.exists():
        return {}
    return json.loads(manifest_file.read_text(encoding="utf-8"))


def save_manifest(manifest_file: Path, manifest: Dict[str, Dict]) -> None:
    manifest_file.parent.mkdir(parents=True, exist_ok=True)
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def upload_markdown_file(client: genai.Client, store_name: str, file_path: Path) -> None:
    operation = client.file_search_stores.upload_to_file_search_store(
        file=str(file_path),
        file_search_store_name=store_name,
        config={
            "display_name": file_path.stem,
            "mime_type": "text/markdown",
            "chunking_config": {
                "white_space_config": {
                    "max_tokens_per_chunk": CHUNK_SIZE_TOKENS,
                    "max_overlap_tokens": CHUNK_OVERLAP_TOKENS,
                }
            },
        },
    )
    while not operation.done:
        time.sleep(2)
        operation = client.operations.get(operation)
    if getattr(operation, "error", None):
        raise RuntimeError(f"Upload failed for {file_path.name}: {operation.error}")


def sync() -> None:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in environment or .env.")

    target_count = int(os.getenv("TARGET_COUNT", str(TARGET_COUNT)))
    manifest_file = get_manifest_file()
    manifest = load_manifest(manifest_file)

    records = run_scrape(target_count=target_count, output_dir=OUTPUT_DIR)
    client = genai.Client(api_key=api_key)
    store_name = get_or_create_store(client)

    added = 0
    updated = 0
    skipped = 0
    total_chunks = 0

    for record in records:
        article_id = str(record["id"])
        prev = manifest.get(article_id)

        if prev and prev.get("content_hash") == record["content_hash"]:
            skipped += 1
            continue

        file_path = Path(record["path"])
        est_chunks = estimate_chunks(file_path.read_text(encoding="utf-8"))
        upload_markdown_file(client, store_name, file_path)

        if prev:
            updated += 1
            action = "UPDATED"
        else:
            added += 1
            action = "ADDED"

        total_chunks += est_chunks
        manifest[article_id] = {
            "slug": record["slug"],
            "url": record["url"],
            "updated_at": record["updated_at"],
            "content_hash": record["content_hash"],
        }
        save_manifest(manifest_file, manifest)
        print(f"[{action}] {file_path.name} (~{est_chunks} chunks)")
        time.sleep(0.5)

    save_manifest(manifest_file, manifest)
    print(
        f"Sync complete | Store: {store_name} | "
        f"Added: {added} | Updated: {updated} | Skipped: {skipped} | "
        f"Files embedded: {added + updated} | Estimated chunks embedded: {total_chunks}"
    )


if __name__ == "__main__":
    sync()
