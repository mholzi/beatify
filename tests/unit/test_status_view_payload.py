"""`/beatify/api/status` and `/beatify/api/next-playlists`: payload by caller.

A caller that passes ``is_authorized_http`` (the admin screen, the wizard and
the playlist hub, which send the HA token through ``BeatifyAuth.fetch``) gets
the full status payload. Any other caller gets the reduced one: version,
setup flag and playlist names. Both views hold callers to a per-client rate
limit and reuse their discovery result for a few seconds.
"""

from __future__ import annotations

import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server import views as views_mod
from custom_components.beatify.server.playlist_views import NextPlaylistsView
from custom_components.beatify.server.views import StatusView
from tests.conftest import make_game_state, make_songs

_SAVED_SETUP = {
    "last_player": "media_player.kitchen",
    "game_settings": {"selectedPlaylists": ["eighties.json"]},
}
_PLAYLISTS = [
    {
        "path": "/config/beatify/playlists/eighties.json",
        "filename": "eighties.json",
        "name": "80s Hits",
        "source": "bundled",
        "song_count": 3,
        "tags": ["pop"],
    }
]
_PLAYERS = [
    {"entity_id": "media_player.kitchen", "friendly_name": "Kitchen", "state": "idle"}
]
_PRIVATE_KEYS = (
    "media_players",
    "media_player_twin_remap",
    "saved_setup",
    "playlist_dir",
    "active_game",
)


def _hass():
    gs = make_game_state()
    gs.create_game(
        playlists=["eighties.json"],
        songs=make_songs(3),
        media_player="media_player.kitchen",
        base_url="http://localhost:8123",
    )
    gs.phase = GamePhase.LOBBY
    hass = MagicMock()
    hass.data = {DOMAIN: {"game": gs, "playlist_dir": "/config/beatify/playlists"}}
    hass.config_entries.async_entries.return_value = []
    hass.async_add_executor_job = AsyncMock(side_effect=lambda fn, *a: fn(*a))
    return hass, gs


def _request(remote: str = "203.0.113.7"):
    request = MagicMock()
    request.remote = remote
    return request


@pytest.fixture
def stubs():
    discover = AsyncMock(return_value=_PLAYLISTS)
    players = AsyncMock(return_value=(list(_PLAYERS), {}))
    with (
        patch.object(views_mod, "async_discover_playlists", discover),
        patch.object(views_mod, "async_get_media_players_with_remap", players),
        patch.object(views_mod, "browser_target_players", return_value=[]),
        patch.object(views_mod, "registry_from_hass", return_value=None),
        patch.object(views_mod, "read_setup", return_value=dict(_SAVED_SETUP)),
        patch.object(
            views_mod,
            "async_shortlist_players",
            AsyncMock(side_effect=lambda _h, mp, _s: mp),
        ),
        patch.object(views_mod, "_get_version", return_value="9.9.9"),
    ):
        yield {"discover": discover, "players": players}


async def _get(view, request, *, authorized: bool):
    with patch.object(views_mod, "is_authorized_http", return_value=authorized):
        resp = await view.get(request)
    return resp.status, json.loads(resp.body)


async def _get_response(view, request, *, authorized: bool):
    with patch.object(views_mod, "is_authorized_http", return_value=authorized):
        return await view.get(request)


class TestStatusWithoutHostRights:
    async def test_only_the_reduced_payload(self, stubs):
        hass, gs = _hass()
        status, body = await _get(StatusView(hass), _request(), authorized=False)

        assert status == 200
        assert set(body) == {"version", "setup_complete", "playlists"}
        for key in _PRIVATE_KEYS:
            assert key not in body
        assert gs.game_id not in json.dumps(body)
        assert "media_player.kitchen" not in json.dumps(body)
        assert "/config" not in json.dumps(body)

    async def test_version_setup_flag_and_playlist_names_stay(self, stubs):
        hass, _ = _hass()
        _, body = await _get(StatusView(hass), _request(), authorized=False)

        assert body["version"] == "9.9.9"
        assert body["setup_complete"] is True
        assert body["playlists"] == [
            {"name": "80s Hits", "song_count": 3, "source": "bundled"}
        ]

    async def test_no_speaker_lookup_for_the_reduced_payload(self, stubs):
        hass, _ = _hass()
        await _get(StatusView(hass), _request(), authorized=False)
        stubs["players"].assert_not_awaited()

    async def test_discovery_is_reused_within_the_cache_window(self, stubs):
        hass, _ = _hass()
        view = StatusView(hass)
        for _ in range(3):
            await _get(view, _request(), authorized=False)
        assert stubs["discover"].await_count == 1

    async def test_rate_limit_kicks_in(self, stubs):
        hass, _ = _hass()
        view = StatusView(hass)
        for _ in range(view.RATE_LIMIT_REQUESTS):
            status, _ = await _get(view, _request(), authorized=False)
            assert status == 200
        status, body = await _get(view, _request(), authorized=False)
        assert status == 429
        assert body["code"] == "RATE_LIMITED"
        # Another client is counted on its own.
        status, _ = await _get(view, _request("203.0.113.8"), authorized=False)
        assert status == 200

    async def test_429_carries_retry_after_and_200_does_not(self, stubs):
        hass, _ = _hass()
        view = StatusView(hass)
        for _ in range(view.RATE_LIMIT_REQUESTS):
            resp = await _get_response(view, _request(), authorized=False)
            assert resp.status == 200
            assert "Retry-After" not in resp.headers
        resp = await _get_response(view, _request(), authorized=False)
        assert resp.status == 429
        retry_after = int(resp.headers["Retry-After"])
        assert 1 <= retry_after <= view.RATE_LIMIT_WINDOW

    async def test_retry_after_is_at_least_one_second(self, stubs):
        hass, _ = _hass()
        view = StatusView(hass)
        # Oldest hit is about to expire: still never reports 0.
        view._rate_limits["198.51.100.1"] = [
            time.time() - view.RATE_LIMIT_WINDOW + 0.01
        ]
        assert view._retry_after("198.51.100.1") == 1
        assert view._retry_after("unseen") == 1


class TestStatusWithHostRights:
    async def test_full_payload(self, stubs):
        hass, gs = _hass()
        status, body = await _get(StatusView(hass), _request(), authorized=True)

        assert status == 200
        assert body["media_players"][0]["entity_id"] == "media_player.kitchen"
        assert body["saved_setup"] == _SAVED_SETUP
        assert body["playlist_dir"] == "/config/beatify/playlists"
        assert body["active_game"]["game_id"] == gs.game_id
        assert body["playlists"][0]["path"].endswith("eighties.json")
        assert body["setup_complete"] is True

    async def test_admin_polling_is_not_rate_limited(self, stubs):
        hass, _ = _hass()
        view = StatusView(hass)
        for _ in range(view.RATE_LIMIT_REQUESTS + 5):
            status, _ = await _get(view, _request(), authorized=True)
            assert status == 200

    async def test_full_payload_is_fresh_on_every_call(self, stubs):
        hass, _ = _hass()
        view = StatusView(hass)
        await _get(view, _request(), authorized=True)
        await _get(view, _request(), authorized=True)
        assert stubs["discover"].await_count == 2


class TestNextPlaylists:
    def _hass(self, tmp_path):
        playlist_dir = tmp_path / "beatify" / "playlists"
        playlist_dir.mkdir(parents=True)
        (playlist_dir / "eighties.json").write_text(
            json.dumps(
                {
                    "name": "80s Hits",
                    "songs": [
                        {
                            "year": 1985,
                            "title": "Track",
                            "artist": "Someone",
                            "uri": "spotify:track:0000000000000000000001",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        hass = MagicMock()
        hass.config.path.return_value = str(playlist_dir)
        hass.data = {DOMAIN: {}}
        return hass

    async def test_rate_limit_kicks_in(self, tmp_path):
        view = NextPlaylistsView(self._hass(tmp_path))
        for _ in range(view.RATE_LIMIT_REQUESTS):
            resp = await view.get(_request())
            assert resp.status == 200
        resp = await view.get(_request())
        assert resp.status == 429

    async def test_discovery_is_reused_within_the_cache_window(self, tmp_path):
        from custom_components.beatify.server import playlist_views

        view = NextPlaylistsView(self._hass(tmp_path))
        with patch.object(
            playlist_views,
            "async_discover_playlists",
            AsyncMock(return_value=[]),
        ) as discover:
            await view.get(_request())
            await view.get(_request())
        assert discover.await_count == 1

    async def test_no_absolute_path_in_the_answer(self, tmp_path):
        hass = self._hass(tmp_path)
        resp = await NextPlaylistsView(hass).get(_request())
        assert str(tmp_path) not in resp.body.decode()
