"""Tests for the search module."""

import pytest

from muc.search import fuzzy_match, highlight_match, search_sounds


class TestFuzzyMatch:
    """Tests for fuzzy_match function."""

    @pytest.mark.parametrize(
        ("query", "target", "low", "high", "exact"),
        [
            ("airhorn", "airhorn", None, None, 1.0),
            ("Airhorn", "airhorn", None, None, 1.0),
            ("air", "airhorn", 0.9, 1.0, None),
            ("horn", "airhorn", 0.7, 0.9, None),
            ("airhon", "airhorn", 0.3, 1.01, None),
            ("xyz", "airhorn", -0.01, 0.3, None),
        ],
    )
    def test_fuzzy_match_scores(
        self,
        query: str,
        target: str,
        low: float | None,
        high: float | None,
        exact: float | None,
    ) -> None:
        """Test fuzzy_match scoring across exact, prefix, contains, typo, and non-matching cases."""
        score = fuzzy_match(query, target)
        if exact is not None:
            assert score == exact
        else:
            assert low is not None
            assert high is not None
            assert low < score < high


class TestSearchSounds:
    """Tests for search_sounds function."""

    @pytest.fixture
    def sample_sounds(self) -> dict:
        """Fixture providing sample sound dictionary.

        Returns:
            Dictionary of sound names to paths.

        """
        return {
            "airhorn": "/path/to/airhorn.mp3",
            "rickroll": "/path/to/rickroll.mp3",
            "explosion": "/path/to/explosion.mp3",
            "applause": "/path/to/applause.mp3",
            "dramatic": "/path/to/dramatic.mp3",
        }

    @pytest.fixture
    def sample_tags(self) -> dict:
        """Fixture providing sample tags dictionary.

        Returns:
            Dictionary of sound names to tag lists.

        """
        return {
            "airhorn": ["loud", "meme"],
            "rickroll": ["meme", "music"],
            "explosion": ["loud", "effect"],
            "applause": ["effect"],
            "dramatic": ["music", "effect"],
        }

    def test_empty_query(self, sample_sounds: dict) -> None:
        """Test empty query returns no results."""
        results = search_sounds("", sample_sounds)
        assert results == []

    @pytest.mark.parametrize(
        ("query", "expected_name", "expected_type", "expected_score"),
        [
            ("airhorn", "airhorn", "exact", 1.0),
            ("air", "airhorn", "prefix", None),
            ("horn", "airhorn", "contains", None),
            ("rcikroll", "rickroll", "fuzzy", None),
        ],
    )
    def test_match_types(
        self,
        sample_sounds: dict,
        query: str,
        expected_name: str,
        expected_type: str,
        expected_score: float | None,
    ) -> None:
        """Test exact, prefix, contains, and fuzzy match types."""
        results = search_sounds(query, sample_sounds)
        assert len(results) > 0
        assert results[0].name == expected_name
        assert results[0].match_type == expected_type
        if expected_score is not None:
            assert results[0].score == expected_score

    def test_tag_search(self, sample_sounds: dict, sample_tags: dict) -> None:
        """Test search by tag."""
        results = search_sounds("loud", sample_sounds, tags=sample_tags)
        assert len(results) >= 2
        # Should find airhorn and explosion (both have "loud" tag)
        result_names = [r.name for r in results]
        assert "airhorn" in result_names or "explosion" in result_names

    def test_limit_results(self, sample_sounds: dict) -> None:
        """Test limiting number of results."""
        results = search_sounds("a", sample_sounds, limit=2)
        assert len(results) <= 2

    def test_min_score_filter(self, sample_sounds: dict) -> None:
        """Test minimum score filtering."""
        # Search with high min_score
        results = search_sounds("xyz", sample_sounds, min_score=0.5)
        assert len(results) == 0

    def test_results_sorted_by_score(self, sample_sounds: dict) -> None:
        """Test results are sorted by score descending."""
        results = search_sounds("a", sample_sounds)
        if len(results) > 1:
            for i in range(len(results) - 1):
                assert results[i].score >= results[i + 1].score


class TestHighlightMatch:
    """Tests for highlight_match function."""

    @pytest.mark.parametrize(
        ("text", "query", "expected"),
        [
            ("airhorn", "air", "[bold cyan]air[/bold cyan]horn"),
            ("airhorn", "xyz", "airhorn"),
            ("AirHorn", "air", "[bold cyan]Air[/bold cyan]Horn"),
        ],
    )
    def test_highlight_match(self, text: str, query: str, expected: str) -> None:
        """Test highlight_match for found, not found, and case-insensitive cases."""
        assert highlight_match(text, query) == expected
