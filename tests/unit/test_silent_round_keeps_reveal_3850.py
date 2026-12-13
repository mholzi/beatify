"""#3850: an idle speaker that never played is not a "song finished" signal.

In the rc5 live test the speaker stayed idle for the whole of round 4. The
REVEAL auto-advance read ``idle`` as the song having ended and advanced after
the first 2 s poll. Idle only means "song finished" once the speaker was seen
playing this round; otherwise the normal reveal dwell applies.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import custom_components.beatify.game.state_auto_advance as mod
from custom_components.beatify.game.state import GamePhase
from tests.conftest import make_game_state


def _state(monkeypatch, pstates):
    state = make_game_state()
    state.phase = GamePhase.REVEAL
    state.round = 4
    service = MagicMock()
    service.get_playback_state.side_effect = list(pstates) + [pstates[-1]] * 500
    state._media_player_service = service
    state.start_round = AsyncMock(return_value=True)
    state._on_round_end = AsyncMock()
    monkeypatch.setattr(mod.asyncio, "sleep", AsyncMock())
    return state


class TestSilentRound:
    async def test_idle_never_played_keeps_the_reveal(self, monkeypatch):
        state = _state(monkeypatch, ["idle"])
        ticks = []
        orig = state._song_finished

        def _count():
            ticks.append(1)
            return orig()

        state._song_finished = _count
        await state._reveal_auto_advance(0)
        # advanced only after the dwell (15 s / 2 s poll), not on the first tick
        assert len(ticks) >= 7
        state.start_round.assert_awaited_once()

    async def test_idle_after_playing_advances_immediately(self, monkeypatch):
        state = _state(monkeypatch, ["playing", "idle"])
        ticks = []
        orig = state._song_finished

        def _count():
            ticks.append(1)
            return orig()

        state._song_finished = _count
        await state._reveal_auto_advance(0)
        assert len(ticks) <= 2
        state.start_round.assert_awaited_once()

    async def test_configured_timer_still_caps_a_silent_round(self, monkeypatch):
        state = _state(monkeypatch, ["idle"])
        await state._reveal_auto_advance(4)
        state.start_round.assert_awaited_once()

    def test_no_media_service_leaves_the_guard_off(self):
        state = make_game_state()
        state._media_player_service = None
        assert state._note_audio_seen() is True

    def test_seen_is_remembered_per_round(self):
        state = make_game_state()
        state.round = 2
        state._media_player_service = MagicMock()
        state._media_player_service.get_playback_state.return_value = "playing"
        assert state._note_audio_seen() is True
        state._media_player_service.get_playback_state.return_value = "idle"
        assert state._note_audio_seen() is True
        state.round = 3
        assert state._note_audio_seen() is False


class TestSilentRoundLogWording:
    async def test_warning_states_what_is_measured_3867(self, monkeypatch, caplog):
        """#3867: the flag is sampled only during REVEAL, so the log must not
        claim the speaker "never played this round"."""
        import logging

        state = _state(monkeypatch, ["idle"])
        with caplog.at_level(logging.WARNING, logger=mod.__name__):
            await state._reveal_auto_advance(0)
        msgs = [r.getMessage() for r in caplog.records]
        assert any("not seen playing since the reveal began" in m for m in msgs)
        assert not any("never played this round" in m for m in msgs)
