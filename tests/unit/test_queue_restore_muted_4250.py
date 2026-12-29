"""#4250: the restored track must not be heard before its pause lands."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.beatify.services.playback import queue_restore
from custom_components.beatify.services.playback.queue_restore import MaQueueRestorer

LEADER = "media_player.esszimmer"
MEMBER = "media_player.kueche"
QUEUE = {"uri": "apple_music://track/1", "elapsed_time": 30}


@pytest.fixture(autouse=True)
def _fast(monkeypatch):
    for name in (
        "MA_PAUSE_CONFIRM_WAIT",
        "MA_PAUSE_SETTLE_HOLD",
        "MA_QUEUE_RESTORE_WAIT",
        "MA_LATE_START_WATCH",
    ):
        monkeypatch.setattr(queue_restore, name, 0.05)
    monkeypatch.setattr(queue_restore, "MA_PAUSE_GUARD_WINDOW", 0.3)
    monkeypatch.setattr(queue_restore, "MA_PAUSE_POLL", 0.01)
    monkeypatch.setattr(queue_restore, "MA_QUEUE_RESTORE_POLL", 0.01)


class Room:
    """Speakers that keep their mute flag; records what was audible."""

    def __init__(self, *, muted=(), features=None, group=True, fail=None):
        self.muted = {LEADER: LEADER in muted, MEMBER: MEMBER in muted}
        self.features = features
        self.group = [LEADER, MEMBER] if group else []
        self.fail = fail or (lambda domain, service, data: None)
        self.playing = False
        self.audible: list[str] = []
        self.calls: list[tuple[str, str, dict]] = []
        self.hass = MagicMock()
        self.hass.services.async_call = AsyncMock(side_effect=self._call)
        self.hass.states.get = MagicMock(side_effect=self._state)

    def _state(self, entity_id):
        state = MagicMock()
        state.state = "playing" if self.playing else "paused"
        state.attributes = {
            "is_volume_muted": self.muted[entity_id],
            "group_members": self.group,
        }
        if self.features is not None:
            state.attributes["supported_features"] = self.features
        return state

    async def _call(self, domain, service, data=None, **kwargs):
        data = data or kwargs.get("target") or {}
        self.calls.append((domain, service, data))
        self.fail(domain, service, data)
        if service == "volume_mute":
            self.muted[data["entity_id"]] = data["is_volume_muted"]
        elif service == "play_media":
            self.playing = True
            self.audible = [e for e, muted in self.muted.items() if not muted]
        elif service == "media_pause":
            self.playing = False

    def mutes(self):
        return [d for _, s, d in self.calls if s == "volume_mute"]


async def _restore(room: Room) -> bool:
    return await MaQueueRestorer(room.hass).restore_on(LEADER, dict(QUEUE))


async def test_whole_group_is_silent_while_the_track_plays_and_unmuted_after():
    room = Room()

    assert await _restore(room) is True

    assert room.audible == []
    assert room.muted == {LEADER: False, MEMBER: False}
    services = [s for _, s, _ in room.calls]
    assert services.index("volume_mute") < services.index("play_media")
    assert services[-2:] == ["volume_mute", "volume_mute"]


async def test_a_speaker_the_host_muted_stays_muted():
    room = Room(muted=(MEMBER,))

    await _restore(room)

    assert room.muted == {LEADER: False, MEMBER: True}
    assert MEMBER not in [d["entity_id"] for d in room.mutes()]


async def test_no_mute_command_for_a_speaker_that_cannot_mute():
    room = Room(features=1)  # PAUSE only

    assert await _restore(room) is True

    assert room.mutes() == []


@pytest.mark.parametrize("broken", ["play_media", "shuffle_set", "media_pause"])
async def test_unmuted_when_a_step_of_the_restore_fails(broken):
    def fail(domain, service, data):
        if service == broken:
            raise HomeAssistantError("nope")

    room = Room(fail=fail)

    await MaQueueRestorer(room.hass).restore_on(LEADER, dict(QUEUE, shuffle=True))

    assert room.muted == {LEADER: False, MEMBER: False}


async def test_unmuted_when_the_restore_is_cancelled():
    def fail(domain, service, data):
        if service == "play_media":
            raise asyncio.CancelledError

    room = Room(fail=fail)

    with pytest.raises(asyncio.CancelledError):
        await _restore(room)

    assert room.muted == {LEADER: False, MEMBER: False}


async def test_a_refused_unmute_is_retried():
    refused = []

    def fail(domain, service, data):
        if service == "volume_mute" and not data["is_volume_muted"] and not refused:
            refused.append(data)
            raise HomeAssistantError("busy")

    room = Room(fail=fail)

    await _restore(room)

    assert room.muted == {LEADER: False, MEMBER: False}


async def test_an_unmute_that_never_works_is_logged(caplog):
    def fail(domain, service, data):
        if service == "volume_mute" and not data["is_volume_muted"]:
            raise HomeAssistantError("gone")

    room = Room(group=False, fail=fail)

    assert await _restore(room) is True

    assert "may still be muted" in caplog.text
