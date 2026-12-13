"""Small regressions for authoring and the generated site, independent of live content."""

import base64
from contextlib import redirect_stdout
import hashlib
from html import unescape
from io import StringIO
from pathlib import Path
import re
import tempfile
import unittest

from builder import checks, config, data, markdown, site
from builder.render import link_attrs, md_links, resolve_url
from builder.validation import DataError, local_target, slug_value, url_value


class ContentTests(unittest.TestCase):
    def test_local_paths_and_urls(self):
        for value in ("../post", "/post", "a/b", "x#y", "%2e%2e"):
            with self.subTest(value=value), self.assertRaises(DataError):
                slug_value(value, "slug")
        for value in ("../private", "%2e%2e/private", r"..\private"):
            with self.subTest(value=value), self.assertRaises(DataError):
                local_target(Path.cwd(), value)
        for value in ("javascript:alert(1)", "//example.org", "https://user:password@example.org"):
            with self.subTest(value=value), self.assertRaises(DataError):
                url_value(value, "link")
        self.assertEqual(resolve_url("file.pdf", "../"), "../file.pdf")
        self.assertIn("noopener", link_attrs("file.pdf#page=2"))
        self.assertIn("&lt;name&gt;", md_links("[<name>](https://example.org)"))

    def test_shared_materials_and_overrides(self):
        lesson = {"title": "Title", "description": "Description"}
        course = {
            "default_link_url": "notes.pdf", "default_link_label": "Notes",
            "modules": [lesson, dict(lesson, page=7), dict(lesson, link_url="slides.pdf", link_label="Slides")],
        }
        modules = data._course_modules(course, "course")
        self.assertEqual(
            [(m["link_url"], m["link_label"]) for m in modules],
            [("notes.pdf", "Notes"), ("notes.pdf#page=7", "Notes"), ("slides.pdf", "Slides")],
        )
        for fields in ({"page": 0}, {"page": True}, {"page": 2, "link_url": "file.pdf"}):
            with self.subTest(fields=fields), self.assertRaises(DataError):
                data._course_modules({**course, "modules": [{**lesson, **fields}]}, "course")
        with self.assertRaises(DataError):
            data._course_modules({**course, "default_link_url": "notes.pdf#page=3"}, "course")

    def test_markdown_preserves_math_code_and_diagrams(self):
        source = "## Math $x^2$\n\n$x<y$\n\n```tex\n$x$\n```\n\n```mermaid\ngraph LR\nA --> B\n```"
        body, toc = markdown.to_html(source)
        self.assertIn("x^2", toc[0]["title"])
        self.assertIn("x&lt;y", body)
        self.assertIn('<code class="language-tex">$x$', body)
        self.assertIn('<pre class="mermaid">', body)
        self.assertEqual(markdown.to_html("A short note.")[1], [])
        for source in ("<script>alert(1)</script>", '<img src="x" onerror="bad()">'):
            with self.assertRaises(DataError):
                markdown.to_html(source)

    def test_invalid_post_reports_its_source(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "demo.md"
            path.write_text("---\ntitle: Demo\ndate: 2026-02-30\nsummary: Note\n---\nBody", encoding="utf-8")
            with self.assertRaisesRegex(DataError, "demo.md: blog date"):
                markdown.load_post(path)


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content = data.load_all()
        cls.dist = Path(cls.enterClassContext(tempfile.TemporaryDirectory())) / "dist"
        with redirect_stdout(StringIO()):
            site.build_site(cls.content, output_dir=cls.dist)

    def test_build_and_static_links(self):
        with redirect_stdout(StringIO()):
            checks.check_site(self.content, output_dir=self.dist)
        self.assertEqual((self.dist / "CV.pdf").read_bytes(), config.CV_PDF.read_bytes())
        icon = (self.dist / "favicon.svg").read_bytes()
        self.assertEqual((self.dist / "assets/favicon.svg").read_bytes(), icon)
        version = hashlib.sha256(icon).hexdigest()[:12]
        for page in site.page_registry(self.content):
            html = (self.dist / page.path).read_text(encoding="utf-8")
            self.assertIn(f'href="{page.root}favicon.svg?v={version}"', html)
            script = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
            digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            policy = unescape(html.split("<script>", 1)[0])
            self.assertIn(f"'sha256-{digest}'", policy)

    def test_swapped_headings_fail_even_if_both_titles_are_present(self):
        home = checks.Document(
            '<article id="paper-a"><h4 class="paper-title">Second</h4></article>'
            '<article id="paper-b"><h4 class="paper-title">First</h4></article>'
        )
        papers = [{"id": "a", "title": "First"}, {"id": "b", "title": "Second"}]
        self.assertEqual(len(checks.check_paper_headings(home, papers)), 2)

    def test_rebuild_removes_obsolete_files(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            output = Path(folder) / "dist"
            output.mkdir()
            obsolete = output / "obsolete.html"
            obsolete.touch()
            site.build_site(self.content, output_dir=output)
            self.assertFalse(obsolete.exists())
