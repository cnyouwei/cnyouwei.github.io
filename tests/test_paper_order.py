"""Ordering and working-paper status rules for independent paper records."""

import unittest

from builder import data
from builder.papers import paper_context
from builder.validation import DataError


def paper(name, year, **fields):
    return {
        "id": name, "title": name, "authors": ["Author"], "year": year,
        "type": "working", "status": "In progress", **fields,
    }


class PaperOrderTests(unittest.TestCase):
    def test_update_ties_preserve_source_order_and_missing_dates_use_january_first(self):
        records = [
            paper("first", 2024, updated="2026-02-01"),
            paper("second", 2026, updated="2026-02-01"),
            paper("undated", 2026),
            paper("latest", 2023, updated="2026-03-01"),
            paper("oldest", 2025, updated="2025-12-31"),
        ]
        working = paper_context(records)["working_papers"]
        self.assertEqual([p["id"] for p in working], ["latest", "first", "second", "undated", "oldest"])

    def test_publications_and_selections_follow_year(self):
        context = paper_context([
            paper("old", 2023, type="journal", selected=True),
            paper("draft", 2024, updated="2026-03-01", selected=True),
            paper("new", 2025, type="conference", selected=True),
        ])
        self.assertEqual([p["id"] for p in context["publications"]], ["new", "old"])
        self.assertEqual([p["id"] for p in context["selected_papers"]], ["new", "draft", "old"])

    def test_publication_badge_and_citation(self):
        article = paper("published", 2026, type="journal", venue="Operations Research",
                        volume="74", number="2", pages="1-20", status="Forthcoming")
        card = paper_context([article])["publications"][0]
        self.assertEqual((card["venue_abbrev"], card["venue_tier"]), ("OR", "utd24"))
        self.assertEqual(card["citation"], "Operations Research, 74(2), 1–20, Forthcoming")

    def test_updated_rejects_invalid_date(self):
        with self.assertRaises(DataError):
            data._validate_papers({"papers": [paper("draft", 2026, updated="2026-02-30")]})


class WorkingPaperStatusTests(unittest.TestCase):
    def test_display_and_search_use_one_status(self):
        draft = paper("draft", 2026, venue="Operations Research", status="Under review at", selected=True)
        records, _ = data._validate_papers({"papers": [draft]})
        context = paper_context(records)
        card = context["working_papers"][0]
        expected = "Under review at Operations Research"
        self.assertEqual(card["citation"], expected)
        self.assertEqual(context["selected_papers"][0]["selected_venue"], expected)
        self.assertIn(expected.lower(), card["search_blob"])
        self.assertEqual(card["search_blob"].count("operations research"), 1)

    def test_venue_in_status_is_rejected_even_for_overlapping_names(self):
        for venue in ("Operations Research", "Mathematics of Operations Research"):
            draft = paper("draft", 2026, venue="Operations Research", status=f"Under review at {venue}")
            with self.subTest(venue=venue), self.assertRaisesRegex(DataError, "omit the venue"):
                data._validate_papers({"papers": [draft]})
