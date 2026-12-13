"""Render the website into dist/."""

from __future__ import annotations

import base64
import datetime as dt
from dataclasses import dataclass, field
import hashlib
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

from markupsafe import Markup

from .config import (
    ASSETS_DIR,
    CONTENT_SECURITY_POLICY,
    CV_PDF,
    DIST_DIR,
    IGNORED_STATIC_NAMES,
    RUNTIME_URLS,
    SITE_TEMPLATES_DIR,
    STATIC_DIR,
    ga_id,
)
from .data import SiteData
from .papers import paper_context
from .render import site_env
from .validation import DataError, local_target


def build_context(data: SiteData) -> dict[str, Any]:
    # Inline exactly the normalized text whose hash is allowed by the policy.
    theme_js = (SITE_TEMPLATES_DIR / "partials" / "theme-init.js").read_text(encoding="utf-8").strip()
    theme_hash = "sha256-" + base64.b64encode(hashlib.sha256(theme_js.encode("utf-8")).digest()).decode("ascii")

    students = data.team["students"]
    measurement_id = ga_id(data.profile["site"]["ga_id"])
    site_url = data.profile["site"]["base_url"]
    profile = data.profile
    share_image_url = urljoin(f"{site_url}/", profile["avatar"].get("share_src", profile["avatar"]["src"]))
    person_json = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": profile["name"],
        **({"alternateName": profile["name_cn"]} if profile.get("name_cn") else {}),
        "jobTitle": profile["position"][0],
        "affiliation": {"@type": "CollegeOrUniversity", "name": profile["position"][-1]},
        "url": f"{site_url}/",
        "image": share_image_url,
        "sameAs": [link["url"] for link in profile["links"] if urlsplit(link["url"]).scheme == "https"],
    }
    return {
        "profile": profile,
        "site_url": site_url,
        "share_image_url": share_image_url,
        "person_json": person_json,
        "build_year": dt.datetime.now(dt.timezone.utc).year,
        "asset_versions": static_asset_versions(STATIC_DIR),
        "runtime_config": {**RUNTIME_URLS, "ga_id": measurement_id, "production_hostname": urlsplit(site_url).hostname},
        "theme_init_js": Markup(theme_js),
        "content_security_policy": CONTENT_SECURITY_POLICY.format(theme_hash=theme_hash),
        **paper_context(data.papers),
        "highlight_authors": data.highlight_authors,
        "talks": data.talks,
        "students_current": [s for s in students if s["status"] == "current"],
        "students_former": [s for s in students if s["status"] == "former"],
    }


def static_asset_versions(source: Path) -> dict[str, str]:
    """Stable cache keys change only when the deployed asset bytes change."""
    return {
        path.relative_to(source).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        for path in source.rglob("*")
        if path.is_file() and not any(name in path.parts for name in IGNORED_STATIC_NAMES)
    }


@dataclass(frozen=True)
class Page:
    """One rendered URL; the same registry drives metadata and the sitemap."""

    path: str
    template: str
    title: str
    description: str
    page_id: str
    scripts: tuple[str, ...] = ()
    values: dict[str, Any] = field(default_factory=dict)
    indexed: bool = True

    @property
    def root(self) -> str:
        # A custom 404 can be served from an arbitrarily deep missing URL.
        return "/" if self.page_id == "not-found" else "../" * self.path.count("/")

    def url(self, origin: str) -> str:
        return f"{origin}/{self.path}"


def page_registry(data: SiteData) -> list[Page]:
    profile = data.profile["site"]
    posts = [{**post, "path": f"blogs/{post['slug']}.html"} for post in data.posts]
    courses = [
        {**course, "path": f"teaching/{course['slug']}.html" if course["published"] else None}
        for course in data.teaching["courses"]
    ]
    pages = [Page(
        path="index.html", template="home.html.j2", title=profile["title"],
        description=profile["meta_description"], page_id="home",
        scripts=("pages/research.js",), values={"posts": posts, "courses": courses},
    )]
    for post in posts:
        pages.append(Page(
            path=post["path"], template="blog_post.html.j2",
            title=f"{post['title']} | {profile['title']}", description=post["summary"],
            page_id="blog-post", scripts=("pages/blog_post.js",), values={"post": post},
        ))
    for course in courses:
        if course["path"]:
            pages.append(Page(
                path=course["path"], template="course.html.j2",
                title=f"{course['code']} {course['title']} | Teaching", description=course["summary"],
                page_id="course", values={"course": course},
            ))
    pages.append(Page(
        path="404.html", template="404.html.j2", title=f"Page not found | {profile['title']}",
        description=f"Find research, teaching materials, and notes on {data.profile['name']}'s website.",
        page_id="not-found", indexed=False,
    ))
    paths = [page.path.casefold() for page in pages]
    if len(paths) != len(set(paths)):
        raise DataError("duplicate page output path")
    return pages


def _copy_tree(src: Path, dst: Path) -> None:
    resolved_src = src.resolve()
    for candidate in src.rglob("*"):
        if candidate.is_symlink() and not candidate.resolve().is_relative_to(resolved_src):
            raise DataError(f"static symlink escapes source directory: {candidate}")
    shutil.copytree(
        src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns(*IGNORED_STATIC_NAMES)
    )


def build_site(data: SiteData, *, output_dir: Path = DIST_DIR) -> None:
    """Replace a dedicated output directory with a fresh build."""
    env = site_env()
    context = build_context(data)
    pages = page_registry(data)

    # Fresh output directory.
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)

    # Static files keep their public URLs: css/, js/, assets/, CV.pdf.
    _copy_tree(STATIC_DIR, output_dir)
    _copy_tree(ASSETS_DIR, output_dir / "assets")
    # Preserve the earlier public icon URL from the same source as /favicon.svg.
    shutil.copy2(output_dir / "favicon.svg", output_dir / "assets" / "favicon.svg")
    shutil.copy2(CV_PDF, output_dir / "CV.pdf")

    for page in pages:
        page_context = {
            **context, **page.values, "root": page.root, "page_id": page.page_id,
            "page_scripts": page.scripts,
            "page_url": page.url(context["site_url"]),
            "page_title": page.title, "page_description": page.description,
            "page_indexed": page.indexed,
        }
        target = local_target(output_dir, page.path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(env.get_template(page.template).render(**page_context), encoding="utf-8")

    sitemap = ElementTree.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for page in pages:
        if page.indexed:
            ElementTree.SubElement(ElementTree.SubElement(sitemap, "url"), "loc").text = page.url(context["site_url"])
    ElementTree.ElementTree(sitemap).write(output_dir / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    (output_dir / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {context['site_url']}/sitemap.xml\n", encoding="utf-8")

    published = sum(page.page_id == "course" for page in pages)
    print(
        f"Site built: {len(data.papers)} papers, {len(data.posts)} posts, "
        f"{published} course pages -> {output_dir}"
    )
