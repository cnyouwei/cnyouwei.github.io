"""Offline browser smoke tests for dist/. Use --live-dependencies for CDN and layout checks."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
GUIDE = "blogs/2026-02-09-latex_style_guide.html"
WIDTHS = (320, 375, 760, 761, 880, 881, 1024, 1440)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


class BrowserTest(unittest.TestCase):
    external_hosts = set()

    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        if not (DIST / "index.html").is_file():
            raise RuntimeError("Run python build.py before browser checks")
        server = cls.enterClassContext(ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(QuietHandler, directory=str(DIST))
        ))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.shutdown)
        cls.origin = f"http://127.0.0.1:{server.server_port}"
        cls.browser = cls.enterClassContext(sync_playwright()).chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def route(self, route):
        # Local tests simulate lost connectivity. Never send analytics, even in live mode.
        url = route.request.url
        if url.startswith(self.origin + "/") or urlsplit(url).hostname in self.external_hosts:
            route.continue_()
        else:
            route.abort()

    def page(self, width=375, **options):
        page = self.browser.new_page(viewport={"width": width, "height": 900},
                                     color_scheme="light", reduced_motion="reduce", **options)
        errors = []
        self.addCleanup(self.assertEqual, errors, [], "Uncaught browser or policy errors")
        self.addCleanup(page.close)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script("""document.addEventListener('securitypolicyviolation', event => {
            throw new Error(event.effectiveDirective + ' blocked ' + event.blockedURI);
        });""")
        page.route("**/*", self.route)
        return page

    def visit(self, page, name="index.html"):
        response = page.goto(f"{self.origin}/{name}", timeout=45_000)
        self.assertEqual(response.status, 200, name)
        page.get_by_role("heading", level=1).wait_for()

    def assert_layout(self, page):
        self.assertTrue(page.get_by_role("heading", level=1).is_visible())
        overflow = page.evaluate("""() => Math.max(document.body.scrollWidth,
            document.documentElement.scrollWidth) - document.documentElement.clientWidth""")
        self.assertLessEqual(overflow, 2, f"Horizontal overflow on {page.url}")


class OfflineSmoke(BrowserTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        papers = json.loads((ROOT / "data" / "papers.json").read_text(encoding="utf-8"))
        cls.paper_count = len(papers["papers"])

    def test_sticky_header_switches_theme_in_one_frame(self):
        for width, touch in ((1120, False), (390, True)):
            with self.subTest(width=width):
                page = self.page(width, is_mobile=touch, has_touch=touch)
                page.emulate_media(reduced_motion="no-preference")
                self.visit(page)
                before, first, final = page.locator(".site-header").evaluate("""async header => {
                    window.scrollTo({top: 1000, behavior: 'instant'});
                    const brand = header.querySelector('.brand');
                    const read = () => [brand.getBoundingClientRect().top, getComputedStyle(brand).color,
                        getComputedStyle(header).backgroundColor];
                    const before = read();
                    header.querySelector('.theme-toggle').click();
                    const first = read();
                    await Promise.allSettled(document.getAnimations().map(a => a.finished));
                    return [before, first, read()];
                }""")
                self.assertEqual(before[0], first[0])
                self.assertNotEqual(before[1], first[1])
                self.assertNotEqual(before[2], first[2])
                self.assertEqual(first, final)

    def test_menu_keyboard_order(self):
        for width in (375, 760):
            with self.subTest(width=width):
                page = self.page(width)
                self.visit(page)
                self.assert_layout(page)
                for _ in range(4):
                    page.keyboard.press("Tab")
                    if page.locator(".menu-toggle:focus").count():
                        break
                self.assertTrue(page.locator(".menu-toggle:focus").is_visible())
                page.keyboard.press("Enter")
                page.keyboard.press("Tab")
                first = page.locator(".site-nav .nav-link").first
                self.assertTrue(first.is_visible())
                self.assertTrue(first.evaluate("link => link === document.activeElement"))
                page.keyboard.press("Escape")
                self.assertFalse(first.is_visible())
                self.assertTrue(page.locator(".menu-toggle:focus").is_visible())
                page.set_viewport_size({"width": 761, "height": 900})
                self.assertTrue(first.is_visible())
                self.assertFalse(page.locator(".menu-toggle").is_visible())

    def test_no_script_home(self):
        page = self.page(320, java_script_enabled=False)
        self.visit(page)
        self.assert_layout(page)
        self.assertTrue(page.locator(".site-nav .nav-link").first.is_visible())
        self.assertFalse(page.locator("[data-research-controls]").is_visible())
        self.assertEqual(page.locator("article.paper:visible").count(), self.paper_count)

    def test_topic_filter_print_and_clear(self):
        page = self.page()
        self.visit(page)
        papers = page.locator("article.paper:visible")
        original = papers.evaluate_all("papers => papers.map(p => p.id)")
        target = papers.filter(has=page.locator(".paper-abstract")).first
        title = target.locator(".paper-title").inner_text()
        target.locator("summary").click()
        order, search = page.locator("#sortOrder"), page.locator("#paperSearch")
        order.select_option("topic")
        group = page.locator(".topic-groups .paper-group").first.element_handle()
        search.fill(title)
        self.assertTrue(group.evaluate("group => group.isConnected"), "Filtering rebuilt the groups")
        self.assertEqual(papers.count(), 1)
        self.assertTrue(papers.locator(".paper-abstract[open]").is_visible())
        self.assertEqual(page.locator(".topic-groups .paper-group:visible").count(), 1)

        page.emulate_media(media="print")
        page.wait_for_function("() => document.querySelector('#sortOrder').value === 'chronological'")
        self.assertEqual(papers.count(), self.paper_count)
        self.assertEqual(page.locator(".paper-abstract:not([open])").count(), 0)
        page.emulate_media(media="screen")
        page.wait_for_function("() => document.querySelector('#sortOrder').value === 'topic'")
        self.assertEqual(search.input_value(), title)
        self.assertEqual(papers.count(), 1)
        self.assertTrue(papers.locator(".paper-abstract[open]").is_visible())

        search.fill("no-paper-matches-this-query")
        self.assertTrue(page.locator(".papers-empty").is_visible())
        self.assertEqual(papers.count(), 0)
        page.locator("#clearFilters").click()
        self.assertEqual(papers.evaluate_all("papers => papers.map(p => p.id)"), original)

    def test_read_and_copy_without_highlighting(self):
        page = self.page(320)
        page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: { writeText: async text => { window.copied = text; } }
        });""")
        with page.expect_request("**/highlight.min.js"):
            self.visit(page, GUIDE)
        self.assert_layout(page)
        self.assertFalse(page.locator(".post-toc").evaluate("toc => toc.open"))
        button = page.get_by_role("button", name="Copy code to clipboard").first
        code = button.locator("..").locator("code")
        self.assertTrue(code.is_visible())
        expected = code.inner_text()
        self.assertTrue(expected.strip())
        button.click()
        self.assertEqual(page.evaluate("window.copied"), expected)

    def test_short_post_without_contents(self):
        page = self.page()
        # Simulate a post without subheadings before the deferred blog script runs.
        page.add_init_script("""document.addEventListener('readystatechange', () => {
            if (document.readyState === 'interactive') {
                document.querySelector('.post-toc').remove();
                document.querySelector('.post-body').textContent = 'A short note.';
            }
        });""")
        self.visit(page, GUIDE)
        self.assertEqual(page.locator(".post-toc").count(), 0)
        self.assertEqual(page.locator(".post-body").inner_text(), "A short note.")
        self.assert_layout(page)


class LiveRendering(BrowserTest):
    external_hosts = {"cdn.jsdelivr.net", "fonts.googleapis.com", "fonts.gstatic.com"}

    def check_renderers(self, page, name):
        if name == GUIDE:
            page.locator('pre code.language-latex span[class^="hljs-"]').first.wait_for()
        page.locator(".paper-abstract").evaluate_all("items => items.forEach(el => el.open = true)")
        page.wait_for_function(r"""() => {
            const post = document.querySelector('.post-body');
            if (post?.querySelector('.arithmatex') && !post.dataset.mathTypeset) return false;
            return Array.from(document.querySelectorAll('.paper-abstract-body')).every(
                el => !/[$\\]/.test(el.textContent) || el.dataset.mathTypeset);
        }""", timeout=45_000)
        if page.locator("[data-math-typeset]").count():
            self.assertGreater(page.locator("mjx-container").count(), 0)
            self.assertEqual(page.locator("mjx-merror, [data-mjx-error]").count(), 0)

    def test_renderers_and_responsive_layout(self):
        # The builder already verifies the sitemap. Exercise every output, including 404.
        pages = sorted(p.relative_to(DIST).as_posix() for p in DIST.rglob("*.html"))
        self.assertIn(GUIDE, pages)
        for name in pages:
            with self.subTest(page=name):
                page = self.page(1440)
                self.visit(page, name)
                self.check_renderers(page, name)
                for theme in ("light", "dark"):
                    page.emulate_media(color_scheme=theme)
                    page.wait_for_function("theme => document.documentElement.dataset.theme === theme", arg=theme)
                    page.wait_for_function("""() => Array.from(document.querySelectorAll('pre.mermaid'))
                        .every(el => el.getAttribute('aria-busy') === 'false' && el.querySelector('svg'))
                    """, timeout=45_000)
                    for width in WIDTHS:
                        with self.subTest(theme=theme, width=width):
                            page.set_viewport_size({"width": width, "height": 900})
                            page.evaluate("""async () => {
                                await document.fonts.ready;
                                await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
                            }""")
                            self.assert_layout(page)
                            # A scrolling chart or a clipped label can pass the page width check.
                            clipped = page.locator("pre.mermaid").evaluate_all("""charts => charts.some(chart => {
                                if (chart.scrollWidth > chart.clientWidth + 1) return true;
                                return Array.from(chart.querySelectorAll('.node foreignObject')).some(box => {
                                    const range = document.createRange();
                                    range.selectNodeContents(box.firstElementChild);
                                    const text = range.getBoundingClientRect(), bounds = box.getBoundingClientRect();
                                    return text.left < bounds.left - 1 || text.right > bounds.right + 1
                                        || text.top < bounds.top - 1 || text.bottom > bounds.bottom + 1;
                                });
                            })""")
                            self.assertFalse(clipped, "Mermaid diagram or label is clipped")
                            toc = page.locator(".post-toc")
                            if toc.count():
                                self.assertEqual(toc.evaluate("toc => toc.open"), width > 880)
                page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-dependencies", action="store_true")
    args, remaining = parser.parse_known_args()
    suite = LiveRendering if args.live_dependencies else OfflineSmoke
    unittest.main(defaultTest=suite.__name__, argv=[__file__, *remaining], verbosity=2)
