# doc-pulse-mini

Minimal support-bot knowledge pipeline built on the Google Gemini API (`google-genai`). It scrapes 50 help articles into clean Markdown, embeds them into a Gemini File Search Store with delta detection, and syncs daily via Docker and GitHub Actions.

## Architecture & Flow

- `src/scraper.py`: Pulls 50 published articles via the Zendesk Help Center API (`support.optisigns.com`), strips nav/script/empty tags, converts HTML to ATX Markdown (preserving headings, code blocks, and relative links), and writes `<id>-<slug>.md` with `Article URL:` metadata at the top and a SHA-256 content hash.
- `src/uploader.py`: Programmatically creates/reuses the Gemini File Search Store (`optibot-kb`) and uploads Markdown files via API (`mime_type="text/markdown"`), logging file and estimated chunk counts.
- `src/ask.py`: Queries the store using `gemini-3.5-flash-lite` and the required OptiBot system prompt (max 5 bullets, cited URLs).
- `main.py`: Re-scrapes, diffs SHA-256 hashes against `.state/manifest.json`, uploads only new/changed articles, and logs `Added / Updated / Skipped` counts.

## Setup & Run Locally

```bash
git clone [https://github.com/TaiPT83/doc-pulse-mini.git](https://github.com/TaiPT83/doc-pulse-mini.git)
cd doc-pulse-mini

python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.sample .env
```

Set `GEMINI_API_KEY` in `.env` (keep `GEMINI_MODEL=gemini-3.5-flash-lite`).

```bash
python src/scraper.py                              # Scrape 50 articles to data/articles/
python src/uploader.py                             # Initial API upload (~50 files, ~91 chunks)
python src/ask.py "How do I add a YouTube video?"  # Query the assistant
python main.py                                     # Run delta sync
python -m unittest discover -s tests -v            # Run unit tests
```

## Chunking Strategy & Tradeoffs

- **Chunking:** Uses Gemini `white_space_config` with `max_tokens_per_chunk=500` and `max_overlap_tokens=50`. This keeps step-by-step guides intact while keeping the `Article URL:` header retrievable. Estimated chunks are logged using `round(words * 1.3)` with a stride of 450 tokens.
- **UI & state notes:** Google AI Studio's Playground Tools menu did not expose an option to attach an API-created File Search Store, so `src/ask.py` validates answers directly against `fileSearchStores/optibotkb-sqqdc9slyrxx` via the API. State files (`.state/manifest.json`, `.state/store.json`) are committed back by CI so stateless runs skip unchanged articles.
- **Deferred (8-hour scope):** Updated articles upload a new revision without deleting the prior version from the store.

## Docker (Single Run, Exit 0)

```bash
docker build -t doc-pulse-mini .
docker run --rm -e GEMINI_API_KEY=your_gemini_api_key_here doc-pulse-mini
```

To reuse local sync state across runs on PowerShell:

```powershell
docker run --rm --env-file .env -v "${PWD}\.state:/app/.state" doc-pulse-mini
```

Latest verified local Docker run: `Added: 0 | Updated: 0 | Skipped: 50`, exit code `0`.

## Daily Job & Logs

- **Schedule:** GitHub Actions (`.github/workflows/daily-sync.yml`) runs the Docker container daily at `02:00 UTC` (`09:00 UTC+7`) and supports manual `workflow_dispatch`.
- **Logs & artifacts:** [Daily KB Sync Workflow Logs](https://github.com/TaiPT83/doc-pulse-mini/actions/runs/51514907242) — each run uploads a `sync-run-<run_number>` artifact containing `last_run.log`, `.state/manifest.json`, and `.state/store.json`.
- **Verified run:** Manual Run `#1` succeeded in `38s` (artifact `sync-run-1`).

## Sample Answer Screenshot

![OptiBot answering "How do I add a YouTube video?"](docs/screenshot.png)