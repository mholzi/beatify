"""Tests for StartGameView's existing-game guard (#935)."""

from __future__ import annotations

import json
import logging
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


from custom_components.beatify.const import DEFAULT_ROUND_DURATION, DOMAIN
from custom_components.beatify.game.playlist import async_load_playlist_songs
from custom_components.beatify.game.state import GamePhase, GameState
from custom_components.beatify.server.views import StartGameView

from .conftest import (
    VALID_START_GAME_PLAYLIST,
    make_start_game_request,
    write_start_game_playlist,
)


def _hass_with_game(phase: GamePhase) -> MagicMock:
    """Build a mock hass holding an active game in the given phase."""
    game = MagicMock()
    game.game_id = "test-game-id"
    game.phase = phase
    hass = MagicMock()
    hass.data = {DOMAIN: {"game": game}}
    return hass


def _request() -> MagicMock:
    """Build a minimal mock request (only `.remote` is read before the guard)."""
    request = MagicMock()
    request.remote = "1.2.3.4"
    return request


class TestStartGameExistingGameGuard:
    """start-game must hand the client a recoverable code for a LOBBY game (#935)."""

    async def test_existing_lobby_game_returns_game_in_lobby(self):
        # A game already in the lobby is recoverable — the client should
        # begin gameplay, not dead-end on "End current game first".
        view = StartGameView(_hass_with_game(GamePhase.LOBBY))
        resp = await view.post(_request())
        assert resp.status == 409
        assert json.loads(resp.body)["error"] == "GAME_IN_LOBBY"

    async def test_existing_playing_game_returns_already_started(self):
        # A game mid-play genuinely must be ended first — keep the old code.
        view = StartGameView(_hass_with_game(GamePhase.PLAYING))
        resp = await view.post(_request())
        assert resp.status == 409
        assert json.loads(resp.body)["error"] == "GAME_ALREADY_STARTED"

    async def test_existing_reveal_game_returns_already_started(self):
        view = StartGameView(_hass_with_game(GamePhase.REVEAL))
        resp = await view.post(_request())
        assert resp.status == 409
        assert json.loads(resp.body)["error"] == "GAME_ALREADY_STARTED"


class TestMissingGameStateIsRefused:
    """One composition root, and start-game is not it (#2675).

    ``async_setup_entry`` builds the GameState, calls ``set_hass``, attaches the
    stats service and registers four callbacks. This view used to keep a second,
    partial copy of that wiring for the case where ``hass.data[DOMAIN]["game"]``
    is missing. The copy had drifted: it never called ``set_hass``, so it
    produced a game that started cleanly and then failed on the first playback
    attempt, with the error surfacing at song one rather than at Start.

    The branch is unreachable in a set-up integration, so it was deleted. What
    remains has to be an honest refusal — never a half-built game.
    """

    async def test_missing_domain_key_returns_internal_error(self):
        hass = MagicMock()
        hass.data = {DOMAIN: {}}

        resp = await StartGameView(hass).post(_request())

        assert resp.status == 500
        assert json.loads(resp.body)["error"] == "INTERNAL_ERROR"

    async def test_missing_domain_entirely_returns_internal_error(self):
        """An unloaded entry leaves no DOMAIN key at all — not even a dict."""
        hass = MagicMock()
        hass.data = {}

        resp = await StartGameView(hass).post(_request())

        assert resp.status == 500
        assert json.loads(resp.body)["error"] == "INTERNAL_ERROR"

    async def test_no_game_state_is_constructed_behind_the_hosts_back(self):
        """The refusal must not leave a stray GameState in hass.data.

        That is the whole failure mode: a second construction path seeds the
        domain key with something the setup path never wired, and every later
        request finds it and believes the integration is healthy.
        """
        hass = MagicMock()
        hass.data = {DOMAIN: {}}

        await StartGameView(hass).post(_request())

        assert "game" not in hass.data[DOMAIN]


# ---------------------------------------------------------------------------
# Happy-path start-game: body flags reach game_state (#1180)
# ---------------------------------------------------------------------------


class TestTitleArtistModeStartFlag:
    """StartGameView forwards title_artist_mode into create_game (#1180)."""

    async def test_title_artist_mode_forwarded(self, start_game_env):
        view, hass, body = start_game_env
        body["title_artist_mode"] = True

        resp = await view.post(make_start_game_request(hass, body))
        assert resp.status == 200

        game_state = hass.data[DOMAIN]["game"]
        assert game_state.title_artist_mode is True

    async def test_title_artist_mode_defaults_off(self, start_game_env):
        view, hass, body = start_game_env
        body.pop("title_artist_mode", None)

        resp = await view.post(make_start_game_request(hass, body))
        assert resp.status == 200

        game_state = hass.data[DOMAIN]["game"]
        assert game_state.title_artist_mode is False


# ---------------------------------------------------------------------------
# #1627 follow-up: game-start safety remap of a stale native-twin selection
# ---------------------------------------------------------------------------


def _twin_registry_entry(entity_id: str, platform: str, unique_id: str) -> MagicMock:
    """Fake entity-registry entry (mirrors the #1628 test helper style)."""
    entry = MagicMock()
    entry.entity_id = entity_id
    entry.platform = platform
    entry.unique_id = unique_id
    entry.domain = "media_player"
    return entry


def _twin_start_game_env(media_player: str, entries: list[MagicMock], tmp_path=None):
    """A StartGameView whose entity registry serves both the twin remap
    (``.entities.values()``) and per-entity platform lookup (``.async_get``).

    Returns a context-manager-style generator yielding ``(view, hass, body)``;
    the caller drives it with ``next(...)``. The registry is shared by
    ``async_get_native_twin_remap`` (patched on
    ``homeassistant.helpers.entity_registry.async_get``) and the view's own
    platform detection (patched on ``game_views.er.async_get``).
    """
    by_id = {e.entity_id: e for e in entries}

    game_state = GameState()
    hass = MagicMock()
    hass.data = {DOMAIN: {"game": game_state}}

    media_state = MagicMock()
    media_state.state = "playing"
    hass.states.get.return_value = media_state
    hass.config.path.return_value = str(write_start_game_playlist(tmp_path))

    async def _executor(func, *args):
        return VALID_START_GAME_PLAYLIST

    hass.async_add_executor_job = AsyncMock(side_effect=_executor)

    body = {"playlists": ["test.json"], "media_player": media_player}

    registry = MagicMock()
    registry.entities.values = MagicMock(return_value=list(entries))
    registry.async_get = MagicMock(side_effect=lambda eid: by_id.get(eid))

    return game_state, hass, body, registry


class TestNativeTwinRemapAtStart:
    """StartGameView remaps a stale native-twin selection to its MA twin (#1627)."""

    async def test_native_twin_id_remapped_to_ma_twin(self, tmp_path):
        entries = [
            _twin_registry_entry(
                "media_player.esszimmer", "music_assistant", "RINCON_X"
            ),
            _twin_registry_entry(
                "media_player.unnamed_room", "alexa_media", "RINCON_X"
            ),
        ]
        game_state, hass, body, registry = _twin_start_game_env(
            "media_player.unnamed_room", entries, tmp_path
        )

        with (
            patch(
                "custom_components.beatify.server.game_views.is_authorized_http",
                new=MagicMock(return_value=True),
            ),
            patch(
                "custom_components.beatify.server.game_views.er.async_get",
                return_value=registry,
            ),
            patch(
                "homeassistant.helpers.entity_registry.async_get",
                return_value=registry,
            ),
        ):
            view = StartGameView(hass)
            resp = await view.post(make_start_game_request(hass, body))

        assert resp.status == 200
        # The stale native twin was healed to the MA twin before create_game.
        assert game_state.media_player == "media_player.esszimmer"
        assert game_state.platform == "music_assistant"

    async def test_native_sonos_twin_is_not_remapped(self, tmp_path):
        """#4060: a deliberately chosen native sonos speaker stays chosen."""
        entries = [
            _twin_registry_entry(
                "media_player.esszimmer", "music_assistant", "RINCON_X"
            ),
            _twin_registry_entry("media_player.unnamed_room", "sonos", "RINCON_X"),
        ]
        game_state, hass, body, registry = _twin_start_game_env(
            "media_player.unnamed_room", entries, tmp_path
        )

        with (
            patch(
                "custom_components.beatify.server.game_views.is_authorized_http",
                new=MagicMock(return_value=True),
            ),
            patch(
                "custom_components.beatify.server.game_views.er.async_get",
                return_value=registry,
            ),
            patch(
                "homeassistant.helpers.entity_registry.async_get",
                return_value=registry,
            ),
        ):
            view = StartGameView(hass)
            resp = await view.post(make_start_game_request(hass, body))

        assert resp.status == 200
        assert game_state.media_player == "media_player.unnamed_room"
        assert game_state.platform == "sonos"

    async def test_normal_id_untouched(self, tmp_path):
        entries = [
            _twin_registry_entry(
                "media_player.esszimmer", "music_assistant", "RINCON_X"
            ),
            _twin_registry_entry("media_player.kitchen", "sonos", "RINCON_Y"),
        ]
        game_state, hass, body, registry = _twin_start_game_env(
            "media_player.esszimmer", entries, tmp_path
        )

        with (
            patch(
                "custom_components.beatify.server.game_views.is_authorized_http",
                new=MagicMock(return_value=True),
            ),
            patch(
                "custom_components.beatify.server.game_views.er.async_get",
                return_value=registry,
            ),
            patch(
                "homeassistant.helpers.entity_registry.async_get",
                return_value=registry,
            ),
        ):
            view = StartGameView(hass)
            resp = await view.post(make_start_game_request(hass, body))

        assert resp.status == 200
        # A normal (non-twin) MA entity_id is used as-is.
        assert game_state.media_player == "media_player.esszimmer"


# ---------------------------------------------------------------------------
# #1766 / #4113: start-game reuses the cached parse of a selected playlist
# instead of re-reading + re-parsing the file.
# ---------------------------------------------------------------------------


class TestStartGameReusesDiscoveryParse:
    """StartGameView must serve an already cached parse (#1766, #4113)."""

    async def test_cache_hit_skips_executor_read(self, tmp_path):
        # The file was parsed moments ago. Start must reuse that parse.
        playlist_dir = tmp_path / "beatify" / "playlists"
        playlist_dir.mkdir(parents=True)
        playlist_file = playlist_dir / "test.json"
        document = json.dumps(
            {
                "name": "Test",
                "songs": [
                    {
                        "year": 1985,
                        "title": "Cached Song",
                        "artist": "Cached Artist",
                        "uri": "spotify:track:0000000000000000000009",
                    }
                ],
            }
        )
        playlist_file.write_text(document, encoding="utf-8")

        game_state = GameState()
        hass = MagicMock()
        hass.data = {DOMAIN: {"game": game_state}}
        media_state = MagicMock()
        media_state.state = "playing"
        hass.states.get.return_value = media_state
        hass.config.path.return_value = str(playlist_dir)
        hass.async_add_executor_job = AsyncMock(side_effect=lambda fn, *a: fn(*a))

        await async_load_playlist_songs(hass, playlist_file.resolve())
        # Same size and mtime, unparseable content: only a re-read would notice.
        stat = playlist_file.stat()
        playlist_file.write_text("x" * len(document), encoding="utf-8")
        os.utime(playlist_file, ns=(stat.st_atime_ns, stat.st_mtime_ns))

        body = {"playlists": ["test.json"], "media_player": "media_player.test"}

        with (
            patch(
                "custom_components.beatify.server.game_views.is_authorized_http",
                new=MagicMock(return_value=True),
            ),
            patch(
                "custom_components.beatify.game.playlist.async_discover_playlists",
                new=AsyncMock(return_value=[]),
            ),
            patch(
                "custom_components.beatify.server.game_views.er.async_get"
            ) as mock_async_get,
            patch(
                "custom_components.beatify.server.game_views.get_platform_capabilities",
                return_value={"supported": True},
            ),
            patch(
                "custom_components.beatify.server.game_views."
                "async_get_native_twin_remap",
                new=AsyncMock(return_value={}),
            ),
        ):
            entity_entry = MagicMock()
            entity_entry.platform = "music_assistant"
            mock_async_get.return_value.async_get.return_value = entity_entry

            view = StartGameView(hass)
            resp = await view.post(make_start_game_request(hass, body))

        assert resp.status == 200
        assert json.loads(resp.body)["warnings"] == []


class TestRoundDurationProvenanceLog:
    """start-game must record where the round timer came from (#1867).

    #1867 ran a 30 s timer while every screen said 45 s, and settling it needed
    the raw request body — which no log held. The only prior trace was
    "Round N started (%.1fs timer)": the effective value, with no way to tell a
    host's choice from a server fallback. These pin both halves of that
    distinction, since the fallback case is precisely the one that means
    "nobody chose this".
    """

    async def test_logs_client_value_when_sent(self, start_game_env, caplog):
        view, hass, body = start_game_env
        body["round_duration"] = 30

        with caplog.at_level(logging.INFO):
            resp = await view.post(make_start_game_request(hass, body))
        assert resp.status == 200

        line = next(
            r.getMessage()
            for r in caplog.records
            if "round_duration=" in r.getMessage()
        )
        assert "round_duration=30s" in line
        assert "client sent 30" in line

    async def test_logs_the_default_and_that_the_client_sent_nothing(
        self, start_game_env, caplog
    ):
        view, hass, body = start_game_env
        body.pop("round_duration", None)

        with caplog.at_level(logging.INFO):
            resp = await view.post(make_start_game_request(hass, body))
        assert resp.status == 200

        line = next(
            r.getMessage()
            for r in caplog.records
            if "round_duration=" in r.getMessage()
        )
        assert f"round_duration={DEFAULT_ROUND_DURATION}s" in line
        # The absent case must be distinguishable from a client that sent the
        # same number — that difference is the whole point of the line.
        assert "client sent None" in line


# --- #3474: one speaker resolve step shared by StartGameView and the lobby ---


@pytest.mark.asyncio
async def test_resolve_media_player_browser_target_skips_ha_lookups():
    from unittest.mock import MagicMock

    from custom_components.beatify.server import game_views
    from custom_components.beatify.services.browser_player import (
        BROWSER_TARGET_ROLES,
        is_browser_target,
    )

    hass = MagicMock()
    target = next(iter(BROWSER_TARGET_ROLES))
    assert is_browser_target(target)
    entity_id, platform, state, err = await game_views._resolve_media_player(
        hass, target
    )
    assert (entity_id, state, err) == (target, None, None)
    assert platform == game_views.PLATFORM_BROWSER
    hass.states.get.assert_not_called()


@pytest.mark.asyncio
async def test_validate_media_player_reports_unavailable_speaker():
    from unittest.mock import MagicMock, patch

    from custom_components.beatify.server import game_views

    hass = MagicMock()
    hass.states.get.return_value = MagicMock(state="unavailable")
    with patch.object(game_views, "async_get_native_twin_remap", return_value={}):
        entity_id, _, err = await game_views._validate_media_player(
            hass, "media_player.off", "spotify"
        )
    assert entity_id == "media_player.off"
    assert err is not None and err.status == 400


class TestMaxRoundsClampHint:
    """A round cap below the floor is raised, and the caller is told (#4256)."""

    async def test_below_minimum_is_reported_and_logged(self, start_game_env, caplog):
        view, hass, body = start_game_env
        body["max_rounds"] = 6

        with caplog.at_level(logging.WARNING):
            resp = await view.post(make_start_game_request(hass, body))

        assert resp.status == 200
        assert json.loads(resp.body)["max_rounds_clamped_from"] == 6
        assert "max_rounds=6 is below the minimum; raised to 10" in caplog.text

    @pytest.mark.parametrize("max_rounds", [0, 10, 25])
    async def test_accepted_value_adds_nothing(
        self, start_game_env, caplog, max_rounds
    ):
        view, hass, body = start_game_env
        body["max_rounds"] = max_rounds

        with caplog.at_level(logging.WARNING):
            resp = await view.post(make_start_game_request(hass, body))

        assert resp.status == 200
        assert "max_rounds_clamped_from" not in json.loads(resp.body)
        assert "below the minimum" not in caplog.text
