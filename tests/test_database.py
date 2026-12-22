"""Tests for SQLite indexing, incremental cache hit, search filtering, sets, and alchemy combos."""

from __future__ import annotations

from pathlib import Path

from database.indexing_service import IndexingService
from database.models import SearchQuery
from database.repository import DatabaseRepository
from services.mock_data_service import create_mock_skyrim_fixture


def test_indexing_search_and_incremental_skip(tmp_path: Path) -> None:
    install = create_mock_skyrim_fixture(tmp_path / "skyrim_mock")
    repo = DatabaseRepository(tmp_path / "test.db")
    indexer = IndexingService(repo)

    summary1 = indexer.index_installation(install, force_full=True)
    assert summary1.success is True
    assert summary1.mode == "full"
    assert summary1.plugins_parsed == 2
    assert summary1.records_indexed > 15
    assert summary1.unresolved_records == 0

    # Second run without changes hits cache cleanly
    summary2 = indexer.index_installation(install, force_full=False)
    assert summary2.success is True
    assert summary2.mode == "up_to_date"

    # Search weapons including ESL light-slot dagger
    rows, total = repo.search_records(SearchQuery(text="Dagger", record_types=["WEAP"]))
    assert total == 1
    assert rows[0].resolved_form_id == "FE000801"
    assert rows[0].source_plugin == "MockExpansion.esl"

    # Search by FormID
    by_fid, _ = repo.search_records(SearchQuery(text="FE000801"))
    assert len(by_fid) == 1
    assert by_fid[0].editor_id == "MockLightDagger"

    # Dynamic armour set grouping
    sets = repo.get_armour_sets()
    assert "Sample Warden" in sets
    assert len(sets["Sample Warden"]) == 5

    # Alchemy verified ingredient combinations across ESM + ESL
    combos = repo.find_ingredient_combinations("Restore Vitality")
    assert len(combos) == 1
    names = {combos[0][0].display_name, combos[0][1].display_name}
    assert names == {"Sample Frostbark Root", "Sample Moon Moss"}

    # Favourites persistence
    assert repo.toggle_favourite(rows[0]) is True
    favs, _ = repo.search_records(SearchQuery(favourites_only=True))
    assert len(favs) == 1
    assert favs[0].resolved_form_id == "FE000801"

    repo.close()
