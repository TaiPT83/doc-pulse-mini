import json
import math
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai

ARTICLES_DIR = Path("data/articles")
STATE_DIR = Path(".state")
STORE_FILE = STATE_DIR / "store.json"

STORE_DISPLAY_NAME = "optibot-kb"
CHUNK_SIZE_TOKENS = 500
CHUNK_OVERLAP_TOKENS = 50


def estimate_chunks(text: str, max_tokens: int = CHUNK_SIZE_TOKENS, overlap_tokens: int = CHUNK_OVERLAP_TOKENS) -> int:
    approx_tokens = max(1, round(len(text.split()) * 1.3))
    if approx_tokens <= max_tokens:
        return 1
    stride = max(1, max_tokens - overlap_tokens)
    return 1 + math.ceil((approx_tokens - max_tokens) / stride)


def get_or_create_store(client: genai.Client, display_name: str = STORE_DISPLAY_NAME) -> str:
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    if STORE_FILE.exists():
        saved = json.loads(STORE_FILE.read_text(encoding="utf-8"))
        saved_name = saved.get("store_name")
        if saved_name:
            try:
                client.file_search_stores.get(name=saved_name)
                print(f"Reusing existing store: {saved_name}")
                return saved_name
            except Exception:
                print("[INFO] Saved store not found remotely; creating or searching again.")

    for store in client.file_search_stores.list():
        if getattr(store, "display_name", None) == display_name:
            STORE_FILE.write_text(
                json.dumps({"store_name": store.name, "display_name": display_name}, indent=2),
                encoding="utf-8",
            )
            print(f"Found existing store: {store.name}")
            return store.name

    store = client.file_search_stores.create(config={"display_name": display_name})
    STORE_FILE.write_text(
        json.dumps({"store_name": store.name, "display_name": display_name}, indent=2),
        encoding="utf-8",
    )
    print(f"Created new store: {store.name}")
    return store.name


def upload_all_articles(articles_dir: Path = ARTICLES_DIR) -> None:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in .env or environment variables.")

    md_files = sorted(articles_dir.glob("*.md"))
    if not md_files:
        raise FileNotFoundError(f"No .md files found in {articles_dir}. Run src/scraper.py first.")

    client = genai.Client(api_key=api_key)
    store_name = get_or_create_store(client)

    uploaded_count = 0
    total_chunks = 0

    for idx, file_path in enumerate(md_files, start=1):
        text = file_path.read_text(encoding="utf-8")
        est_chunks = estimate_chunks(text)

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

        uploaded_count += 1
        total_chunks += est_chunks
        print(f"[{idx}/{len(md_files)}] Uploaded {file_path.name} (~{est_chunks} chunks)")
        time.sleep(0.5)

    print(
        f"\nUpload complete | Store: {store_name} | "
        f"Files embedded: {uploaded_count} | "
        f"Estimated chunks embedded: {total_chunks}"
    )


if __name__ == "__main__":
    upload_all_articles()
