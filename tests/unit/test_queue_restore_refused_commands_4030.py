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
    states = iter(["playing"])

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
