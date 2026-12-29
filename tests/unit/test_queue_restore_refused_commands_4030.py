"""#4030: a player command Music Assistant refuses must not reach HA's error log."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from homeassistant.exceptions import HomeAssistantError

from custom_components.beatify.services.playback import queue_restore

ENTITY = "media_player.esszimmer"


async def test_refused_pause_and_seek_are_handled_by_the_restore(monkeypatch):
    monkeypatch.setattr(queue_restore, "MA_PAUSE_SETTLE_HOLD", 0.0)
    monkeypatch.setattr(queue_restore, "MA_PAUSE_POLL", 0.0)
    core_errors: list[str] = []
    refused: list[str] = []
    # First reads: who to mute (#4250), what is loaded before the restore
    # (#4228); then the start.
    states = iter(["idle", "idle", "playing"])

    async def _call(domain, service, data=None, *, blocking=False, **kwargs):
        if service not in ("media_pause", "media_seek"):
            return
        refused.append(service)
        if not blocking:
            # What Home Assistant does with a failing fire-and-forget call.
            core_errors.append(service)
            return
        raise HomeAssistantError("The command to the player failed.")

    hass = MagicMock()
    hass.services.async_call = AsyncMock(side_effect=_call)
    hass.states.get = MagicMock(
        side_effect=lambda _e: MagicMock(state=next(states, "idle"))
    )

    restored = await queue_restore.MaQueueRestorer(hass).restore_on(
        ENTITY, {"uri": "spotify://track/x", "elapsed_time": 12}
    )

    assert restored is True
    assert refused == ["media_pause", "media_seek", "media_pause"]
    assert core_errors == []


async def test_no_pause_while_the_games_last_song_still_reads_playing(monkeypatch):
    """#4228: the stale `playing` of the game's song is not the restored track."""
    monkeypatch.setattr(queue_restore, "MA_PAUSE_SETTLE_HOLD", 0.0)
    monkeypatch.setattr(queue_restore, "MA_PAUSE_POLL", 0.0)
    monkeypatch.setattr(queue_restore, "MA_QUEUE_RESTORE_POLL", 0.0)
    old, new = "spotify://track/game", "spotify://track/host"
    # Before play_media, two polls on the leftover, a load gap, the new track.
    readings = iter(
        [("playing", old)] * 3 + [("idle", old), ("playing", new), ("paused", new)]
    )
    current = ("paused", new)
    paused_with: list[str] = []

    def _get(_entity):
        nonlocal current
        current = next(readings, ("paused", new))
        return MagicMock(state=current[0], attributes={"media_content_id": current[1]})

    async def _call(domain, service, data=None, **kwargs):
        if service == "media_pause":
            paused_with.append(current[1])

    hass = MagicMock()
    hass.services.async_call = AsyncMock(side_effect=_call)
    hass.states.get = MagicMock(side_effect=_get)

    assert await queue_restore.MaQueueRestorer(hass).restore_on(ENTITY, {"uri": new})
    assert paused_with
    assert old not in paused_with
