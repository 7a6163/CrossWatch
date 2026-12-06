# CrossWatch test scripts
from __future__ import annotations

from types import SimpleNamespace

from cw_platform.id_map import (
    canonical_key,
    ids_from_guid,
    ids_from_jellyfin_providerids,
    keys_for_item,
    merge_ids,
    minimal,
)
from providers.scrobble.scrobble import _ids_from_meta
from providers.sync.plex._common import _build_minimal_from_row, ids_from_history_row, normalize
from providers.sync.plex._recovery_db import _local_ids
from providers.sync.trakt._common import normalize_watchlist_row
from providers.webhooks.plex import _all_ids_from_metadata


def test_ids_from_guid_common_patterns() -> None:
    assert ids_from_guid("com.plexapp.agents.imdb://tt1234567") == {"imdb": "tt1234567"}
    assert ids_from_guid("com.plexapp.agents.themoviedb://12345") == {"tmdb": "12345"}
    assert ids_from_guid("com.plexapp.agents.thetvdb://987") == {"tvdb": "987"}
    assert ids_from_guid("imdb://title/tt7654321") == {"imdb": "tt7654321"}
    assert ids_from_guid("tmdb://movie/550") == {"tmdb": "550"}
    assert ids_from_guid("tvdb://series/121361") == {"tvdb": "121361"}

    out = ids_from_guid("plex://movie/5d7769e8f")
    assert out.get("guid", "").startswith("plex://")


def test_ids_from_guid_xbmcnfo_agents() -> None:
    assert ids_from_guid("com.plexapp.agents.xbmcnfo://tt12299608?lang=xn") == {"imdb": "tt12299608"}
    assert ids_from_guid("com.plexapp.agents.xbmcnfotv://403245?lang=xn") == {"tvdb": "403245"}
    assert ids_from_guid("com.plexapp.agents.xbmcnfotv://tt10432456?lang=xn") == {"imdb": "tt10432456"}
    assert ids_from_guid("com.plexapp.agents.xbmcnfotv://5431580356316021290?lang=xn") == {}
    assert ids_from_guid("com.plexapp.agents.xbmcnfotv://123456789?lang=xn") == {"tvdb": "123456789"}
    assert ids_from_guid("com.plexapp.agents.xbmcnfotv://1234567890?lang=xn") == {}
    # Season and episode guids carry the show's id, so they never yield ids of their own.
    assert ids_from_guid("com.plexapp.agents.xbmcnfotv://317047/1/2?lang=xn") == {}
    assert ids_from_guid("com.plexapp.agents.xbmcnfotv://317047/1?lang=xn") == {}
    assert ids_from_guid("com.plexapp.agents.xbmcnfotv://tt10432456/1/2?lang=xn") == {}


def test_xbmcnfotv_episode_follows_the_legacy_episode_path() -> None:
    assert _local_ids("com.plexapp.agents.thetvdb://81797/1/2") == ({"tvdb": "81797"}, 1, 2)
    assert _local_ids("com.plexapp.agents.xbmcnfotv://317047/1/2") == ({"tvdb": "317047"}, 1, 2)
    assert _local_ids("com.plexapp.agents.xbmcnfotv://5431580356316021290/1/2") == ({}, 1, 2)


def test_xbmcnfotv_plex_episode_gets_show_ids_and_numbers_only() -> None:
    episode = SimpleNamespace(
        type="episode", title="Episode 2", year=2023, ratingKey=900, librarySectionID=3,
        guid="com.plexapp.agents.xbmcnfotv://317047/1/2?lang=xn", guids=[],
        grandparentGuid="com.plexapp.agents.xbmcnfotv://317047?lang=xn", grandparentRatingKey=55,
        grandparentTitle="Show", parentIndex=1, seasonNumber=1, index=2,
    )
    item = normalize(episode)

    assert not {"tvdb", "imdb", "tmdb"} & set(item["ids"])
    assert item["show_ids"] == {"tvdb": "317047", "plex": "55"}
    assert (item["season"], item["episode"]) == (1, 2)
    assert canonical_key(item) == "tvdb:317047#s01e02"


def test_xbmcnfotv_plex_history_row_keeps_the_show_id_off_the_episode() -> None:
    row = {
        "type": "episode", "ratingKey": "900", "grandparentRatingKey": "55", "grandparentTitle": "Show",
        "parentIndex": 1, "index": 2, "viewedAt": 1700000000,
        "guid": "com.plexapp.agents.xbmcnfotv://317047/1/2?lang=xn",
        "parentGuid": "com.plexapp.agents.xbmcnfotv://317047/1?lang=xn",
        "grandparentGuid": "com.plexapp.agents.xbmcnfotv://317047?lang=xn",
    }
    ids = ids_from_history_row(row)
    item = _build_minimal_from_row(row, ids)

    assert ids == {"plex": "900"}
    assert not {"tvdb", "imdb", "tmdb"} & set(item["ids"])
    assert item["show_ids"] == {"tvdb": "317047", "plex": "55"}
    assert canonical_key(item) == "tvdb:317047#s01e02"


def test_legacy_thetvdb_history_row_ids_are_unchanged() -> None:
    row = {"type": "episode", "ratingKey": "901", "guid": "com.plexapp.agents.thetvdb://81797/1/2?lang=en",
           "grandparentGuid": "com.plexapp.agents.thetvdb://81797?lang=en"}
    assert ids_from_history_row(row) == {"plex": "901", "tvdb": "81797"}


def test_xbmcnfo_movie_guid_in_scrobble_and_webhook_parsers() -> None:
    guid = "com.plexapp.agents.xbmcnfo://tt12299608?lang=xn"
    assert _ids_from_meta({"guid": guid}) == {"imdb": "tt12299608"}
    assert _all_ids_from_metadata({"guid": guid}) == {"imdb": "tt12299608"}


def test_ids_from_jellyfin_providerids_normalizes() -> None:
    ids = ids_from_jellyfin_providerids({"Imdb": "tt0012345", "Tmdb": " 550 ", "Tvdb": "tvdb-42"})
    assert ids == {"imdb": "tt0012345", "tmdb": "550", "tvdb": "42"}


def test_canonical_key_prefers_best_external_id() -> None:
    item = {"type": "movie", "title": "Fight Club", "year": 1999, "ids": {"tmdb": 550, "imdb": "tt0137523"}}
    assert canonical_key(item) == "tmdb:550"
    assert canonical_key({"type": "movie", "title": "Fight Club", "year": 1999, "ids": {"imdb": "tt0137523"}}) == "imdb:tt0137523"


def test_canonical_key_episode_uses_show_id_and_se() -> None:
    item = {
        "type": "episode",
        "season": 1,
        "episode": 2,
        "show_ids": {"imdb": "tt0903747"},
        "title": "Cat's in the Bag...",
        "year": 2008,
    }
    assert canonical_key(item) == "imdb:tt0903747#s01e02"


def test_fallback_title_year_key_when_no_ids() -> None:
    item = {"type": "movie", "title": "Some Indie", "year": 2024}
    assert canonical_key(item) == "movie|title:some indie|year:2024"


def test_keys_for_item_contains_multiple_matching_tokens() -> None:
    item = {"type": "show", "title": "Arcane", "year": 2021, "ids": {"tmdb": "94605"}}
    keys = keys_for_item(item)
    assert "tmdb:94605" in keys
    assert "show|title:arcane|year:2021" in keys


def test_merge_ids_keeps_priority_and_fills_gaps() -> None:
    old = {"imdb": "tt0000001", "tmdb": None}
    new = {"tmdb": 123}
    merged = merge_ids(old, new)
    assert merged["imdb"] == "tt0000001"
    assert merged["tmdb"] == "123"


TRAKT_PLEX = {"guid": "5d776825880197001ec967c4", "slug": "the-matrix"}


def test_object_id_values_are_dropped() -> None:
    ids = minimal({"type": "episode", "season": 1, "episode": 1,
                   "ids": {"tmdb": 6768683, "plex": {"guid": "694ad6302bf41624d91a2ea4"}, "tvdb": [1]}})["ids"]
    assert ids == {"tmdb": "6768683"}
    assert "plex" not in merge_ids({"plex": TRAKT_PLEX}, {"imdb": "tt0133093"})


def test_trakt_plex_object_is_not_a_plex_id() -> None:
    row = {"type": "movie", "movie": {"title": "The Matrix", "year": 1999,
           "ids": {"trakt": 481, "imdb": "tt0133093", "tmdb": 603, "plex": TRAKT_PLEX}}}
    assert "plex" not in normalize_watchlist_row(row)["ids"]
    episode = {"type": "episode", "episode": {"season": 1, "number": 2, "ids": {"tmdb": 1, "plex": {"guid": "a1"}}},
               "show": {"title": "Show", "ids": {"tvdb": 9, "plex": TRAKT_PLEX}}}
    out = normalize_watchlist_row(episode)
    assert "plex" not in out["ids"]
    assert "plex" not in out["show_ids"]
