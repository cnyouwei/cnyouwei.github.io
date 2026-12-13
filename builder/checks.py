"""Post-build sanity checks: did every piece of data make it into the output?

Cheap, dependency-free verification run at the end of every build, so a broken
template or a renamed asset fails the build instead of shipping.
"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

from .config import DIST_DIR, PUBLISHED_UNLINKED_PDFS
from .data import SiteData
from .site import page_registry
from .validation import DataError, local_target, url_value


class Document(HTMLParser):
    """Collect actual HTML attributes instead of interpreting HTML with regexes."""

    def __init__(self, source: str) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.paper_titles: dict[str, list[str]] = {}
        self._card: list[str] | None = None
        self._in_paper_title = False
        self.duplicate_ids: set[str] = set()
        self.urls: list[str] = []
        self.problems: list[str] = []
        self.h1_count = 0
        self.canonicals: list[str] = []
        self.meta: dict[str, str] = {}
        self.title = ""
        self._in_title = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs) -> None:
        attributes = dict(attrs)
        element_id = attributes.get("id")
        if element_id:
            if element_id in self.ids:
                self.duplicate_ids.add(element_id)
            self.ids.add(element_id)
            if tag == "article" and element_id.startswith("paper-"):
                self._card = self.paper_titles.setdefault(element_id[6:], [])
        if (
            self._card is not None
            and tag == "h4"
            and "paper-title" in (attributes.get("class") or "").split()
        ):
            self._card.append("")
            self._in_paper_title = True
        for name, value in attrs:
            if name in ("href", "src") and value is not None:
                self.urls.append(value)
            if name.startswith("on") or name == "srcdoc":
                self.problems.append(f"unsafe inline HTML attribute: {name}")
        if tag == "h1":
            self.h1_count += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "link" and "canonical" in (attributes.get("rel") or "").split():
            self.canonicals.append(attributes.get("href") or "")
        elif tag == "meta":
            key = attributes.get("name") or attributes.get("property")
            if key:
                self.meta[key] = attributes.get("content") or ""
            if key in {"og:image", "twitter:image"} and attributes.get("content"):
                self.urls.append(attributes["content"])

    def handle_endtag(self, tag) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "h4":
            self._in_paper_title = False
        elif tag == "article":
            self._card = None
            self._in_paper_title = False

    def handle_data(self, value) -> None:
        if self._in_title:
            self.title += value
        elif self._in_paper_title and self._card is not None:
            self._card[-1] += value


def check_links(
    root: Path, documents: dict[Path, Document], site_url: str = "", found: set[Path] | None = None
) -> list[str]:
    root = root.resolve()
    problems = []
    origin = urlsplit(site_url)
    for page, document in documents.items():
        prefix = str(page.relative_to(root))
        for detail in document.problems:
            problems.append(f"{prefix}: {detail}")
        for element_id in sorted(document.duplicate_ids):
            problems.append(f"{prefix}: duplicate id '{element_id}'")
        for url in document.urls:
            try:
                parsed = url_value(url, prefix)
                if parsed.scheme and not (parsed.scheme == origin.scheme and parsed.netloc == origin.netloc):
                    continue
                if not parsed.path:
                    target = page.resolve()
                else:
                    target = local_target(root, parsed.path, relative_to=page.parent)
                if target.is_dir():
                    target = target / "index.html"
                if not target.is_file():
                    raise DataError(f"broken local link {url}")
                if found is not None:
                    found.add(target)
                fragment = unquote(parsed.fragment).split(":~:text=", 1)[0]
                if fragment and target.suffix.lower() == ".html":
                    destination = documents.get(target)
                    if destination is None:
                        destination = Document(target.read_text(encoding="utf-8"))
                    if fragment not in destination.ids:
                        raise DataError(f"missing fragment '{fragment}' in {url}")
            except DataError as exc:
                problems.append(f"{prefix}: {exc}")
    return problems


def check_pdf_inventory(assets: Path, linked: set[Path]) -> list[str]:
    """Public PDFs have a page link or an explicit legacy-URL exception.

    Other assets may be loaded by CSS or scripts; page links alone cannot
    establish that an image, font, or runtime dependency is unused.
    """
    problems = []
    published = {
        path.relative_to(assets).as_posix(): path.resolve()
        for path in assets.rglob("*")
        if path.is_file() and path.suffix.lower() == ".pdf"
    }
    for name, path in sorted(published.items()):
        if path not in linked and name not in PUBLISHED_UNLINKED_PDFS:
            problems.append(
                f"assets/{name}: PDF is not linked from any page; link it or "
                "list an intentional legacy URL in PUBLISHED_UNLINKED_PDFS"
            )
    for name in sorted(PUBLISHED_UNLINKED_PDFS):
        if name not in published:
            problems.append(f"PUBLISHED_UNLINKED_PDFS: assets/{name} is not a published PDF")
        elif published[name] in linked:
            problems.append(f"PUBLISHED_UNLINKED_PDFS: assets/{name} is linked; remove it from the list")
    return problems


def check_paper_headings(home: Document, papers: list[dict]) -> list[str]:
    """A title elsewhere on the page cannot substitute for its own card heading."""
    titles = {paper["id"]: paper["title"] for paper in papers}
    problems = [
        f"unexpected paper card on home page: {key}"
        for key in sorted(home.paper_titles.keys() - titles.keys())
    ]
    for key, title in titles.items():
        if home.paper_titles.get(key) != [title]:
            problems.append(f"missing or incorrect paper heading: {key}")
    return problems


class CheckError(Exception):
    pass


def _fail(problems: list[str]) -> None:
    if problems:
        bullet_list = "\n".join(f"  - {p}" for p in problems)
        raise CheckError(f"Build verification failed:\n{bullet_list}")


def check_site(data: SiteData, *, output_dir: Path = DIST_DIR) -> None:
    documents = {
        page.resolve(): Document(page.read_text(encoding="utf-8"))
        for page in output_dir.rglob("*.html")
    }
    pages = page_registry(data)
    site_url = data.profile["site"]["base_url"]
    linked: set[Path] = set()
    problems = check_links(output_dir, documents, site_url, linked)
    problems.extend(check_pdf_inventory(output_dir / "assets", linked))

    home = documents.get(local_target(output_dir, "index.html"))
    if home is not None:
        problems.extend(check_paper_headings(home, data.papers))

    for page in pages:
        document = documents.get(local_target(output_dir, page.path))
        if document is None:
            problems.append(f"page missing: {page.path}")
            continue
        if document.h1_count != 1:
            problems.append(f"{page.path}: expected one h1, found {document.h1_count}")
        if document.title.strip() != page.title:
            problems.append(f"{page.path}: missing or incorrect page title")
        expected_url = page.url(site_url)
        if document.canonicals != [expected_url]:
            problems.append(f"{page.path}: expected one canonical URL {expected_url}")
        for key, value in (("description", page.description), ("og:title", page.title), ("og:description", page.description), ("og:url", expected_url)):
            if document.meta.get(key) != value:
                problems.append(f"{page.path}: missing or incorrect {key} metadata")
        if not page.indexed and document.meta.get("robots") != "noindex":
            problems.append(f"{page.path}: non-indexed page missing noindex metadata")
    sitemap_path = output_dir / "sitemap.xml"
    if not sitemap_path.is_file():
        problems.append("sitemap.xml missing")
    else:
        actual = [node.text for node in ElementTree.parse(sitemap_path).findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        expected = [page.url(site_url) for page in pages if page.indexed]
        if actual != expected:
            problems.append("sitemap.xml does not match indexed page registry")
    robots = output_dir / "robots.txt"
    if not robots.is_file() or f"Sitemap: {site_url}/sitemap.xml" not in robots.read_text(encoding="utf-8"):
        problems.append("robots.txt missing sitemap declaration")

    _fail(problems)
    print(f"Site checks passed ({len(data.papers)} papers, {len(data.posts)} posts).")
