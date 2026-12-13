"""Paper metadata, citations, and the groups displayed on the homepage."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

BADGE_LABELS = {
    "working": "Working",
    "journal": "Journal",
    "conference": "Conference",
    "thesis": "Thesis",
}
PAPER_TYPES = tuple(BADGE_LABELS)


@dataclass(frozen=True)
class VenueMetadata:
    """Derived display and ranking metadata for a canonical venue name."""

    abbreviation: str
    memberships: frozenset[str] = frozenset()

    @property
    def tier(self) -> str:
        return venue_tier_from_memberships(self.memberships)


# Papers store only the canonical full venue name. Badge abbreviations and
# ranking tiers are inferred here so authors never duplicate them in the data.
# Memberships were checked against the official lists on 2026-07-22; UTD24
# takes precedence when a journal also appears in FT50.
VENUE_METADATA_BY_NAME = {
    "Columbia University": VenueMetadata("Columbia"),
    "Conference on Learning Theory": VenueMetadata("COLT"),
    "INFORMS Journal on Optimization": VenueMetadata("IJOO"),
    "Journal of Machine Learning Research": VenueMetadata("JMLR"),
    "Journal of the American Statistical Association": VenueMetadata("JASA"),
    "Mathematics of Operations Research": VenueMetadata("MOR"),
    "Naval Research Logistics": VenueMetadata("NRL"),
    "Operations Research": VenueMetadata("OR", frozenset({"utd24", "ft50"})),
    "Operations Research Letters": VenueMetadata("ORL"),
    "Production and Operations Management": VenueMetadata(
        "POM", frozenset({"utd24", "ft50"})
    ),
    "Queueing Systems": VenueMetadata("QUESTA"),
    "Stochastic Systems": VenueMetadata("STSY"),
    "Winter Simulation Conference": VenueMetadata("WSC"),
}

VENUE_TIER_LABELS = {
    "utd24": "UTD24 journal",
    "ft50": "FT50 journal",
    "other": "Other venue",
}


def venue_tier_from_memberships(memberships: set[str] | frozenset[str]) -> str:
    """Resolve overlapping journal lists using the site's visual precedence."""
    if "utd24" in memberships:
        return "utd24"
    if "ft50" in memberships:
        return "ft50"
    return "other"


def venue_metadata(venue_name: str) -> VenueMetadata:
    """Return metadata inferred from an exact canonical full venue name."""
    try:
        return VENUE_METADATA_BY_NAME[venue_name]
    except KeyError as exc:
        raise ValueError(f"unrecognized venue name '{venue_name}'") from exc


def paper_citation(paper: dict[str, Any]) -> str:
    """Compose the venue and status once for the card, selection and search."""
    if paper["type"] == "working":
        status = paper["status"]
        return f"{status.strip()} {paper['venue']}" if paper.get("venue") else status
    bits = [paper.get("venue_display") or paper.get("venue")]
    volume, number = paper.get("volume"), paper.get("number")
    if volume:
        bits.append(f"{volume}({number})" if number else volume)
    if paper.get("pages"):
        bits.append(paper["pages"].replace("-", "–"))
    if paper.get("status"):
        bits.append(paper["status"])
    return ", ".join(part for part in bits if part)


def _prepare_paper(paper: dict[str, Any]) -> dict[str, Any]:
    venue_name = paper.get("venue")
    venue = venue_metadata(venue_name) if venue_name else None
    tier = venue.tier if venue else None
    citation = paper_citation(paper)
    working = paper["type"] == "working"
    if working:
        selected_venue = citation
    elif venue_name:
        selected_venue = f"{venue_name} · {paper['status']}" if paper.get("status") else venue_name
    else:
        selected_venue = ""

    topic = paper.get("topic", "Other")
    search_terms = [
        paper["title"], *paper["authors"],
        citation if working else venue_name,
        paper.get("venue_display"),
        venue.abbreviation if venue else None,
        None if working else paper.get("status"),
        topic, str(paper["year"]),
    ]
    return {
        **paper,
        "citation": citation,
        "selected_venue": selected_venue,
        "search_blob": " ".join(term for term in search_terms if term).lower(),
        "topic": topic,
        "venue_abbrev": venue.abbreviation if venue else None,
        "venue_tier": tier,
        "venue_tier_label": VENUE_TIER_LABELS[tier] if tier else None,
    }


def paper_context(papers: list[dict[str, Any]]) -> dict[str, Any]:
    """Preserve source order for ties in both update and publication dates."""
    prepared = [_prepare_paper(paper) for paper in papers]
    by_year = sorted(prepared, key=lambda p: p["year"], reverse=True)
    working = sorted(
        (p for p in prepared if p["type"] == "working"),
        key=lambda p: p.get("updated", f"{p['year']}-01-01"),
        reverse=True,
    )
    return {
        "selected_papers": [p for p in by_year if p.get("selected")],
        "working_papers": working,
        "publications": [p for p in by_year if p["type"] != "working"],
        "topics": sorted({p["topic"] for p in prepared}),
        "badge_labels": BADGE_LABELS,
    }
