"""Guard public downloads, social images and internal links."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from builder import checks


class AssetInventoryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.assets = self.root / "assets"
        self.assets.mkdir()
        self.pdf = self.assets / "paper file.PDF"
        self.pdf.touch()

    def test_legacy_exceptions_must_be_still_published_and_unlinked(self):
        with patch.object(checks, "PUBLISHED_UNLINKED_PDFS", frozenset()):
            self.assertTrue(checks.check_pdf_inventory(self.assets, set()))
            self.assertFalse(checks.check_pdf_inventory(self.assets, {self.pdf}))
        with patch.object(checks, "PUBLISHED_UNLINKED_PDFS", {self.pdf.name}):
            self.assertFalse(checks.check_pdf_inventory(self.assets, set()))
            self.assertTrue(checks.check_pdf_inventory(self.assets, {self.pdf}))
            self.pdf.unlink()
            self.assertTrue(checks.check_pdf_inventory(self.assets, set()))

    def test_nested_links_images_and_fragments(self):
        index = self.root / "index.html"
        index.touch()
        post = self.root / "blogs" / "post.html"
        post.parent.mkdir()
        pages = {
            index: checks.Document('<h1 id="home">Home</h1>'),
            post: checks.Document(
                '<a href="../assets/paper%20file.PDF?download=1#page=2">Paper</a>'
                '<a href="/index.html#home">Home</a>'
                '<meta property="og:image" content="https://example.org/assets/missing.jpg">'
                '<a href="../index.html#missing">Broken fragment</a>'
            ),
        }
        linked = set()
        problems = checks.check_links(self.root, pages, "https://example.org", linked)
        self.assertEqual(linked, {index, self.pdf})
        self.assertEqual(len(problems), 2)
        self.assertIn("missing.jpg", problems[0])
        self.assertIn("missing fragment", problems[1])
