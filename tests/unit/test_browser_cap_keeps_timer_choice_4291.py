"""#4291: a browser target caps the round at 30s without losing the host's pick.

``round_duration`` reads capped, so every path that reads it and writes it back
(rematch, lobby patch) used to store the 30 and keep it on a real speaker.
"""

from __future__ import annotations

from custom_components.beatify.services.browser_player import PLATFORM_BROWSER
from custom_components.beatify.game.config import GameOptions
from tests.conftest import make_game_state, make_songs


def _browser_game(round_duration: int = 60):
    state = make_game_state()
    state.create_game(
        playlists=["test.json"],
        songs=make_songs(3),
        media_player="beatify_browser.tv",
        base_url="http://test",
        round_duration=round_duration,
        platform=PLATFORM_BROWSER,
    )
    assert state.round_duration == 30
    return state


def test_rematch_keeps_the_hosts_timer() -> None:
    state = _browser_game()
    state.rematch_game()

    assert state.round_duration == 30
    state.platform = "sonos"
    assert state.round_duration == 60


def test_lobby_patch_of_another_option_keeps_the_hosts_timer() -> None:
    state = _browser_game()
    patched, changed = GameOptions.patched(state, {"intro_mode_enabled": True})
    assert changed == ["intro_mode_enabled"]
    assert state.apply_lobby_options(patched)

    state.platform = "sonos"
    assert state.round_duration == 60


def test_lobby_patch_can_pick_the_capped_value() -> None:
    state = _browser_game()
    patched, changed = GameOptions.patched(state, {"round_duration": 30})
    assert changed == ["round_duration"]
    assert state.apply_lobby_options(patched)

    state.platform = "sonos"
    assert state.round_duration == 30


def test_reveal_pick_of_the_capped_value_is_kept_and_not_announced() -> None:
    state = _browser_game()
    state.set_round_settings(timer=30)
    state.apply_pending_round_settings()

    assert state.round_settings_notice is None
    state.platform = "sonos"
    assert state.round_duration == 30


def test_real_speaker_is_unchanged() -> None:
    state = _browser_game()
    state.platform = "sonos"

    assert GameOptions.capture(state).round_duration == 60
    state.set_round_settings(timer=45)
    state.apply_pending_round_settings()
    assert state.round_duration == 45
    assert state.round_settings_notice == {"round_duration": 45}
