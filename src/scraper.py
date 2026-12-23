import hashlib
import re
import time
from pathlib import Path
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup
from markdownify import markdownify as html_to_md

BASE_URL = "https://support.optisigns.com"
ARTICLES_API = f"{BASE_URL}/api/v2/help_center/en-us/articles.json"
SEARCH_API = f"{BASE_URL}/api/v2/help_center/articles/search.json"
OUTPUT_DIR = Path("data/articles")

HEADERS = {"User-Agent": "kb-sync-worker/1.0"}
REMOVE_TAGS = ["script", "style", "nav", "footer", "aside", "noscript", "svg", "form", "button"]


def make_slug(article_id: int, html_url: str, title: str) -> str:
    match = re.search(r"/articles/\d+-([^/?#]+)", html_url or "")
    raw_slug = match.group(1) if match else title
    slug = re.sub(r"[^a-z0-9]+", "-", raw_slug.lower()).strip("-")
    slug = slug[:80] if slug else "article"
    return f"{article_id}-{slug}"


def clean_html_to_markdown(html_body: str) -> str:
    soup = BeautifulSoup(html_body, "html.parser")

    for tag_name in REMOVE_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    for tag in soup.find_all(["p", "div", "span"]):
        if not tag.get_text(strip=True) and not tag.find(["img", "iframe", "video", "code", "pre"]):
            tag.decompose()

    md_text = html_to_md(str(soup), heading_style="ATX", bullets="-")
    lines = [line.rstrip() for line in md_text.splitlines()]
    md_text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", md_text).strip()


def compute_hash(title: str, markdown_body: str) -> str:
    payload = f"{title.strip()}\n{markdown_body.strip()}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def fetch_articles(target_count: int = 50, must_include_query: Optional[str] = "youtube") -> List[Dict]:
    collected: Dict[int, Dict] = {}

    if must_include_query:
        try:
            resp = requests.get(
                SEARCH_API,
                params={"query": must_include_query, "locale": "en-us", "per_page": 5},
                headers=HEADERS,
                timeout=20,
            )
            if resp.ok:
                for item in resp.json().get("results", []):
                    aid = item.get("id")
                    if aid and not item.get("draft") and item.get("body"):
                        collected[aid] = item
        except requests.RequestException as exc:
            print(f"[WARN] Search query '{must_include_query}' failed: {exc}")

    next_url: Optional[str] = f"{ARTICLES_API}?per_page=100&sort_by=updated_at&sort_order=desc"
    while next_url and len(collected) < target_count:
        resp = requests.get(next_url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("articles", []):
            if len(collected) >= target_count:
                break
            aid = item.get("id")
            if aid and aid not in collected and not item.get("draft") and item.get("body"):
                collected[aid] = item

        next_url = data.get("next_page")
        time.sleep(0.2)

    return list(collected.values())


def save_articles_to_markdown(articles: List[Dict], output_dir: Path = OUTPUT_DIR) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    records: List[Dict] = []

    for article in articles:
        article_id = article["id"]
        title = (article.get("title") or "Untitled").strip()
        html_url = (article.get("html_url") or "").strip()
        updated_at = (article.get("updated_at") or "").strip()

        markdown_body = clean_html_to_markdown(article["body"])
        if not markdown_body:
            continue

        content_hash = compute_hash(title, markdown_body)
        slug = make_slug(article_id, html_url, title)
        file_path = output_dir / f"{slug}.md"

        # keep Article URL near the top so the bot can cite it reliably
        content = (
            f"# {title}\n\n"
            f"Article URL: {html_url}\n"
            f"Article ID: {article_id}\n"
            f"Updated At: {updated_at}\n"
            f"Content Hash: {content_hash}\n\n"
            f"---\n\n"
            f"{markdown_body}\n"
        )
        file_path.write_text(content, encoding="utf-8")

        records.append(
            {
                "id": article_id,
                "slug": slug,
                "title": title,
                "url": html_url,
                "updated_at": updated_at,
                "content_hash": content_hash,
                "path": str(file_path),
            }
        )

    return records


def run_scrape(target_count: int = 50, output_dir: Path = OUTPUT_DIR) -> List[Dict]:
    articles = fetch_articles(target_count=target_count)
    records = save_articles_to_markdown(articles, output_dir=output_dir)
    print(f"Scraped and saved {len(records)} articles to {output_dir}")
    return records


if __name__ == "__main__":
    run_scrape(target_count=50)
