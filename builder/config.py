"""Paths and build constants. Everything path-like lives here."""

from __future__ import annotations

import os
from pathlib import Path

from .validation import ga_id_value

ROOT = Path(__file__).resolve().parent.parent

# Sources
DATA_DIR = ROOT / "data"
BLOG_SOURCE_DIR = DATA_DIR / "blog"
TEMPLATES_DIR = ROOT / "templates"
SITE_TEMPLATES_DIR = TEMPLATES_DIR / "site"
STATIC_DIR = ROOT / "static"
ASSETS_DIR = ROOT / "assets"

# Outputs
DIST_DIR = ROOT / "dist"  # the deployable website artifact

# The CV is maintained separately (CV.tex -> CV.pdf at the repo root) and the
# committed PDF is copied into dist/ as a static file.
CV_PDF = ROOT / "CV.pdf"

# Files/directories skipped when copying static trees or hashing assets.
IGNORED_STATIC_NAMES = (".DS_Store", "__pycache__")

# Analytics: override with WY_GA_MEASUREMENT_ID, fall back to profile.json site.ga_id
GA_MEASUREMENT_ID_ENV = "WY_GA_MEASUREMENT_ID"


def ga_id(default: str) -> str:
    return ga_id_value(os.environ.get(GA_MEASUREMENT_ID_ENV, default).strip(), GA_MEASUREMENT_ID_ENV)


# Keep these previously published PDF URLs available for external citations.
# New unlinked PDFs fail the build until deliberately listed here.
PUBLISHED_UNLINKED_PDFS = frozenset({
    "papers/APS2017.pdf",
    "papers/IBM2017.pdf",
    "papers/INFORMS2016.pdf",
    "papers/INFORMS2017.pdf",
    "papers/INFORMS2018.pdf",
    "papers/RQNA_CUHK_SZ.pdf",
    "papers/Whitt_You_RQNA_main.pdf",
    "papers/Whitt_You_flow.pdf",
})

# Exact runtime versions keep a rebuild from silently changing third-party code.
RUNTIME_URLS = {
    "mathjax_url": "https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-chtml.js",
    "mermaid_url": "https://cdn.jsdelivr.net/npm/mermaid@11.16.1/dist/mermaid.esm.min.mjs",
    "hljs_base_url": "https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.11.1/build/",
}

# Meta CSP works on GitHub Pages; frame-ancestors needs an HTTP header.
# The build hashes the exact theme bootstrap. Inline styles are required by
# Markdown tables and the math/diagram renderers. Analytics permits basic GA4;
# enabling advertising features requires reviewing their additional origins.
CONTENT_SECURITY_POLICY = "; ".join((
    "default-src 'self'",
    "script-src 'self' '{theme_hash}' https://cdn.jsdelivr.net https://www.googletagmanager.com",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net",
    "font-src 'self' data: https://fonts.gstatic.com https://cdn.jsdelivr.net",
    "img-src 'self' data: https://*.google-analytics.com https://www.googletagmanager.com",
    "connect-src 'self' https://*.google-analytics.com https://*.google.com https://www.googletagmanager.com",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'none'",
))
