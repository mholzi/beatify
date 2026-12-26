"""#4111 — ``beatify.start_game``: open a lobby from the saved setup.

A dashboard button or NFC tag calls the action. It must run the admin page's
own start path, refuse clearly, and never replace a game that is running.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import ServiceValidationError, Unauthorized

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.ha_services import async_register_services
from custom_components.beatify.server.saved_start import start_body_from_setup
from custom_components.beatify.server.setup_state import write_setup

from .conftest import make_start_game_request

COMPONENT = Path(__file__).resolve().parents[2] / "custom_components" / "beatify"
LANGUAGES = ("en", "de", "es", "fr", "it", "nl", "tr")


class _NoURLAvailableError(Exception):
    pass


@pytest.fixture
def env(start_game_env, tmp_path):
    """The start-game harness plus a saved setup and the registered action."""
    view, hass, _ = start_game_env
    playlist_dir = hass.config.path.return_value
    config = {"beatify": tmp_path / "beatify", "beatify/playlists": playlist_dir}
    hass.config.path.side_effect = lambda *parts: str(
        config.get("/".join(parts), playlist_dir)
    )

    async def _executor(func, *args):
        return func(*args)

    hass.async_add_executor_job = AsyncMock(side_effect=_executor)
    hass.auth.async_get_user = AsyncMock(return_value=SimpleNamespace(is_admin=False))
    handlers: dict = {}
    hass.services.async_register = lambda domain, name, handler, schema=None: (
        handlers.__setitem__(name, handler)
    )
    async_register_services(hass)

    network = ModuleType("homeassistant.helpers.network")
    network.NoURLAvailableError = _NoURLAvailableError
    network.get_url = MagicMock(return_value="http://ha.local:8123")
    output: dict = {}
    saved_output = AsyncMock()

    with (
        patch.dict(sys.modules, {"homeassistant.helpers.network": network}),
        patch(
            "custom_components.beatify.ha_services.async_load_game_output_settings",
            new=AsyncMock(return_value=output),
        ),
        patch(
            "custom_components.beatify.server.game_views."
            "async_save_game_output_settings",
            new=saved_output,
        ),
    ):

        async def call(user_id=None):
            await handlers["start_game"](
                SimpleNamespace(
                    domain=DOMAIN,
                    service="start_game",
                    data={},
                    context=SimpleNamespace(user_id=user_id),
                )
            )

        yield SimpleNamespace(
            view=view,
            hass=hass,
            game=hass.data[DOMAIN]["game"],
            call=call,
            network=network,
            output=output,
            saved_output=saved_output,
        )


def _save(hass, last_player="media_player.test", **settings) -> None:
    settings.setdefault("selectedPlaylists", [{"path": "test.json", "songCount": 2}])
    write_setup(hass, {"last_player": last_player, "game_settings": settings})


async def _refusal(env) -> ServiceValidationError:
    with pytest.raises(ServiceValidationError) as err:
        await env.call()
    assert err.value.translation_domain == DOMAIN
    return err.value


class TestSuccess:
    async def test_opens_a_lobby_with_the_saved_setup(self, env):
        _save(
            env.hass,
            duration=30,
            difficulty="hard",
            language="de",
            titleArtistMode=True,
            suddenDeathMode=True,
        )

        await env.call()

        game = env.game
        assert game.phase == GamePhase.LOBBY
        assert game.media_player == "media_player.test"
        assert game.playlists == ["test.json"]
        assert game.round_duration == 30
        assert game.difficulty == "hard"
        assert game.language == "de"
        assert game.title_artist_mode is True
        assert game.sudden_death_mode is True
        assert game.join_url.startswith("http://ha.local:8123/")

    async def test_stored_tts_and_lights_are_applied(self, env):
        _save(env.hass)
        env.output["tts"] = {"enabled": True, "entity_id": "tts.x"}
        env.output["party_lights"] = {"enabled": True, "entity_ids": ["light.a"]}
        env.game.configure_tts = AsyncMock()
        env.game.announce_game_start = AsyncMock()
        env.game.configure_party_lights = AsyncMock()

        await env.call()

        assert env.game.configure_tts.await_args.args == ("tts.x",)
        assert env.game.configure_party_lights.await_args.args[0] == ["light.a"]

    async def test_a_finished_game_makes_way(self, env):
        _save(env.hass)
        await env.call()
        first = env.game.game_id
        env.game.phase = GamePhase.END

        await env.call()

        assert env.game.game_id != first
        assert env.game.phase == GamePhase.LOBBY

    async def test_admin_page_start_stores_the_output_settings(self, env):
        body = {
            "playlists": ["test.json"],
            "media_player": "media_player.test",
            "tts": {"enabled": False},
        }

        resp = await env.view.post(make_start_game_request(env.hass, body))

        assert resp.status == 200
        env.saved_output.assert_awaited_once_with(
            env.hass,
            {"media_player": "media_player.test", "tts": {"enabled": False}},
        )


class TestRefusals:
    async def test_no_saved_setup(self, env):
        assert (await _refusal(env)).translation_key == "no_saved_setup"
        assert env.game.game_id is None

    async def test_setup_without_a_speaker(self, env):
        _save(env.hass, last_player=None)

        assert (await _refusal(env)).translation_key == "no_saved_setup"

    @pytest.mark.parametrize("missing", [False, True])
    async def test_speaker_unavailable_or_gone(self, env, missing):
        _save(env.hass)
        if missing:
            env.hass.states.get.return_value = None
        else:
            env.hass.states.get.return_value.state = "unavailable"

        err = await _refusal(env)

        assert err.translation_key == "speaker_unavailable"
        assert err.translation_placeholders == {"speaker": "media_player.test"}
        assert env.game.game_id is None

    @pytest.mark.parametrize(
        "phase",
        [GamePhase.LOBBY, GamePhase.PLAYING, GamePhase.REVEAL, GamePhase.PAUSED],
    )
    async def test_a_running_game_is_not_replaced(self, env, phase):
        _save(env.hass)
        await env.call()
        running = env.game.game_id
        env.game.phase = phase

        assert (await _refusal(env)).translation_key == "game_already_running"
        assert env.game.game_id == running
        assert env.game.phase == phase

    async def test_double_tap_creates_one_game(self, env):
        _save(env.hass)

        async def _slow(func, *args):
            await asyncio.sleep(0)
            return func(*args)

        env.hass.async_add_executor_job = AsyncMock(side_effect=_slow)
        with patch.object(env.game, "create_game", wraps=env.game.create_game) as spy:
            results = await asyncio.gather(
                env.call(), env.call(), return_exceptions=True
            )

        assert spy.call_count == 1
        assert results[0] is None
        assert results[1].translation_key == "game_already_running"

    async def test_non_admin_user(self, env):
        _save(env.hass)

        with pytest.raises(Unauthorized):
            await env.call(user_id="guest")

        assert env.game.game_id is None

    async def test_integration_not_set_up(self, env):
        env.hass.data = {}

        assert (await _refusal(env)).translation_key == "not_set_up"

    async def test_no_url(self, env):
        _save(env.hass)
        env.network.get_url.side_effect = _NoURLAvailableError

        assert (await _refusal(env)).translation_key == "no_url"
        assert env.game.game_id is None

    async def test_other_refusals_keep_their_message(self, env):
        _save(env.hass, selectedPlaylists=[{"path": "gone.json"}])

        err = await _refusal(env)

        assert err.translation_key == "action_refused"
        assert err.translation_placeholders["message"]


class TestSavedSetupMapping:
    def test_sends_every_option_the_admin_page_sends(self):
        source = (COMPONENT / "www" / "js" / "admin.js").read_text(encoding="utf-8")
        start = source.index("function buildGameOptionsPayload()")
        block = source[source.index("    return {", start) :]
        keys = re.findall(r"^        (\w+):", block[: block.index("\n    };")], re.M)
        assert len(keys) > 15

        body = start_body_from_setup({"game_settings": {"duration": 45}}, {})

        assert set(keys) <= set(body)

    def test_old_or_broken_values_do_not_block_the_party(self):
        body = start_body_from_setup(
            {
                "last_player": "media_player.x",
                "game_settings": {
                    "duration": "20",
                    "sampleDuration": 30,
                    "maxRounds": "x",
                    "selectedPlaylists": ["a.json", {"path": "b.json"}, {}],
                },
            },
            {},
        )

        assert body["round_duration"] == 20
        assert body["sample_duration"] == 0
        assert body["max_rounds"] == 0
        assert body["playlists"] == ["a.json", "b.json"]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_action_and_errors_are_translated(lang):
    data = json.loads((COMPONENT / "translations" / f"{lang}.json").read_text())
    assert data["services"]["start_game"]["name"]
    assert data["services"]["start_game"]["description"]
    for key in (
        "game_already_running",
        "no_saved_setup",
        "speaker_unavailable",
        "not_set_up",
        "no_url",
    ):
        assert data["exceptions"][key]["message"], key
    assert "{speaker}" in data["exceptions"]["speaker_unavailable"]["message"]
