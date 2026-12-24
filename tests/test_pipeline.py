import tempfile
import unittest
from pathlib import Path

from main import load_manifest, save_manifest
from src.scraper import clean_html_to_markdown, compute_hash, make_slug
from src.uploader import estimate_chunks


class PipelineTests(unittest.TestCase):
    def test_make_slug_from_url_and_title(self):
        url = "https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns"
        self.assertEqual(
            make_slug(360051014713, url, "Ignored Title"),
            "360051014713-how-to-use-youtube-with-optisigns",
        )
        self.assertEqual(
            make_slug(42, "", "Hello, World! #1"),
            "42-hello-world-1",
        )

    def test_make_slug_fallback_and_length_cap(self):
        self.assertEqual(make_slug(7, "https://example.com/no-match", "!!!"), "7-article")
        long_url = f"https://support.optisigns.com/hc/en-us/articles/9-{'a' * 100}"
        self.assertEqual(make_slug(9, long_url, "Long"), f"9-{'a' * 80}")

    def test_clean_html_to_markdown_strips_noise_and_keeps_content(self):
        html = """
        <nav>Menu</nav>
        <script>alert(1)</script>
        <div>   </div>
        <h2>Setup Guide</h2>
        <ul><li>Step 1</li><li>Step 2</li></ul>
        <pre><code>echo hi</code></pre>
        <footer>Copyright</footer>
        """
        md = clean_html_to_markdown(html)
        self.assertIn("## Setup Guide", md)
        self.assertIn("- Step 1", md)
        self.assertIn("echo hi", md)
        self.assertNotIn("Menu", md)
        self.assertNotIn("alert(1)", md)
        self.assertNotIn("Copyright", md)

    def test_compute_hash_ignores_outer_whitespace(self):
        h1 = compute_hash("Title", "Body content")
        h2 = compute_hash("  Title  ", "\nBody content\n")
        h3 = compute_hash("Title", "Body content v2")
        self.assertEqual(len(h1), 64)
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1, h3)

    def test_estimate_chunks_boundaries(self):
        self.assertEqual(estimate_chunks(""), 1)
        self.assertEqual(estimate_chunks("short text"), 1)
        self.assertEqual(estimate_chunks(" ".join(["word"] * 500)), 2)
        self.assertEqual(estimate_chunks(" ".join(["word"] * 800)), 3)

    def test_manifest_round_trip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest_path = Path(tmpdir) / "manifest.json"
            self.assertEqual(load_manifest(manifest_path), {})

            sample = {"123": {"slug": "123-demo", "content_hash": "abc"}}
            save_manifest(manifest_path, sample)
            self.assertEqual(load_manifest(manifest_path), sample)


if __name__ == "__main__":
    unittest.main()
