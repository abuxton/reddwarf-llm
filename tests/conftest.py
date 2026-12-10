"""Pytest configuration and shared fixtures for Red Dwarf LLM tests."""

import json
from collections.abc import Generator
from pathlib import Path

import pytest

from reddwarf.quotes.database import Quote, QuoteDatabase


@pytest.fixture
def test_quotes() -> list[Quote]:
    """Minimal set of test quotes (10+ required for validation)."""
    return [
        Quote(id=1, text="Test quote 1", character="Lister", episode="Test", season=1),
        Quote(id=2, text="Test quote 2", character="Rimmer", episode="Test", season=1),
        Quote(id=3, text="Test quote 3", character="Holly", episode="Test", season=1),
        Quote(id=4, text="Test quote 4", character="Cat", episode="Test", season=1),
        Quote(id=5, text="Test quote 5", character="Kryten", episode="Test", season=1),
        Quote(id=6, text="Test quote 6", character="Lister", episode="Test", season=1),
        Quote(id=7, text="Test quote 7", character="Rimmer", episode="Test", season=1),
        Quote(id=8, text="Test quote 8", character="Holly", episode="Test", season=1),
        Quote(id=9, text="Test quote 9", character="Cat", episode="Test", season=1),
        Quote(id=10, text="Test quote 10", character="Kryten", episode="Test", season=1),
    ]


@pytest.fixture
def red_dwarf_quotes(tmp_path: Path) -> Generator[QuoteDatabase, None, None]:
    """Red Dwarf quotes database for testing.

    Uses actual test quotes file if available, otherwise creates minimal set.
    """
    # Try to load from fixtures directory
    fixtures_path = Path("tests/fixtures/test_quotes.json")
    if fixtures_path.exists():
        yield QuoteDatabase.from_json(fixtures_path)
    else:
        # Create temporary quotes file
        test_quotes_data = [
            {
                "id": 1,
                "text": "Everybody's dead, Dave.",
                "character": "Holly",
                "episode": "The End",
                "season": 1,
            },
            {
                "id": 2,
                "text": "Smoke me a kipper!",
                "character": "Ace Rimmer",
                "episode": "Dimension Jump",
                "season": 4,
            },
            {
                "id": 3,
                "text": "Smegging hell!",
                "character": "Lister",
                "episode": "Various",
                "season": 1,
            },
            {
                "id": 4,
                "text": "What a guy!",
                "character": "Various",
                "episode": "Dimension Jump",
                "season": 4,
            },
            {
                "id": 5,
                "text": "I'm going to eat you little fishie!",
                "character": "Cat",
                "episode": "Confidence and Paranoia",
                "season": 1,
            },
        ]

        temp_quotes_file = tmp_path / "test_quotes.json"
        with open(temp_quotes_file, "w") as f:
            json.dump(test_quotes_data, f)

        yield QuoteDatabase.from_json(temp_quotes_file)
