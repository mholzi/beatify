"""Media-player & party-lights output subsystem for :class:`GameState`.

Issue #1271 next-increment extraction: the external-output cluster — media
transport (``stop_media``, ``set_volume_on_player``,
``play_deferred_song``), party-lights control (``configure_party_lights``,
``disable_party_lights``, ``_lights_set_phase``, ``_lights_flash``) and the
host-side ``adjust_volume`` helper — is pulled out of the ``game/state.py``
God-Object into this ``MediaControlMixin``.

The mixin is **behavior-preserving**: it carries the exact same methods that
previously lived on ``GameState`` (originally Stories 6.4 / Issues #321 /
#331 / #498). ``GameState`` inherits them, so its public API and every
caller / test are unchanged.

The mixin relies on attributes the host class owns and that live on ``self``
at runtime:

* ``self._media_player_service`` — :class:`MediaPlayerProtocol` instance (or
  ``None`` before the first round), the transport all playback flows through.
* ``self._party_lights`` — :class:`PartyLightsProtocol` instance (or ``None``).
* ``self._service_factories`` — the #2638 injection bundle; its ``party_lights``
  factory builds the service ``configure_party_lights`` installs. The mixin no
  longer touches ``self._hass`` at all.
* ``self._bg_tasks`` — set of fire-and-forget background tasks.
* ``self.volume_level`` — current game volume, clamped 0.0–1.0.

It carries no state of its own and imports nothing from ``state.py`` at
runtime (``GamePhase`` is a typing-only import), so the extraction introduces
no cyclic imports.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from typing import TYPE_CHECKING

from custom_components.beatify.const import VOLUME_STEP

from .state_auto_advance import _SAMPLE_RESUME_GRACE
from .state_contract import GameStateBase

if TYPE_CHECKING:
    from .protocols import PartyLightsProtocol
    from .state import GamePhase

_LOGGER = logging.getLogger(__name__)


class MediaControlMixin(GameStateBase):
    """Media-player & party-lights output behavior for :class:`GameState`.

    See module docstring for the host-class attributes this mixin reads.
    """

    async def stop_media(self) -> None:
        """Stop media playback if a media player service is available (#321)."""
        if self._media_player_service:
            await self._media_player_service.stop()

    async def silence_late_starts(self) -> None:
        """Arm the post-game silence watch at END (#3638). No-op without a speaker."""
        if self._media_player_service:
            await self._media_player_service.silence_after_game()

    def _arm_sample_stop(self) -> None:
        """(Re)arm the song-sample stop for the running round (#3152).

        Called wherever the round clock is stamped: round start, the re-stamp
        once announcements are over, the intro splash confirmation and a
        resume. No-op for a game without a sample length.
        """
        self._round_manager.arm_sample_stop(
            self._stop_sample_playback, self._on_round_end
        )

    async def _stop_sample_playback(self) -> None:
        """Silence the speaker when the sample is over; the round goes on."""
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        # PAUSED covers the moment of a resume: the stop is re-armed just
        # before the phase is restored, and every other way into PAUSED has
        # cancelled the task.
        if self.phase not in (GamePhase.PLAYING, GamePhase.PAUSED):
            return
        await self.stop_media()

    async def _resume_sample_playback(self) -> None:
        """Bring the song back for the reveal after a sample stop (#3152).

        The reveal plays the song as it always did. A song the HOST stopped
        (``song_stopped``) stays stopped — that was a decision, not a timer.
        """
        if not self._round_manager.sample_stopped or self.song_stopped:
            return
        if not self._media_player_service:
            return
        # #3709: the play is non-blocking, so until the speaker reports
        # playing the song-end poll must not read idle as "song finished".
        self._sample_resume_until = time.monotonic() + _SAMPLE_RESUME_GRACE
        try:
            await self._media_player_service.play()
            _LOGGER.info("Song resumed for the reveal after the sample stop")
        except Exception as err:  # noqa: BLE001 — must not block the reveal
            _LOGGER.warning("Resume after sample stop failed: %s (#3152)", err)

    async def set_volume_on_player(self, level: float) -> bool:
        """Apply volume level to the media player (#321).

        Returns:
            True if successful, False if failed or no media player.
        """
        if self._media_player_service:
            # #1516: capture the host's pre-game volume the first time Beatify
            # changes it, so end_game can hand the speaker back at the user's
            # original level. Idempotent — only the first call this game sticks.
            self._media_player_service.save_volume()
            return await self._media_player_service.set_volume(level)
        return False

    async def restore_player_volume(self) -> bool:
        """Restore the speaker to its pre-game volume (#1516).

        No-op (returns False) when there is no media player or when Beatify
        never changed the volume this game.
        """
        if self._media_player_service:
            return await self._media_player_service.restore_volume()
        return False

    async def restore_player_queue(self) -> bool:
        """Hand the speaker back the track it was playing before the game (#2143).

        No-op (returns False) when there is no media player, when the platform
        is not Music Assistant, or when the speaker was idle at game start.
        """
        if self._media_player_service:
            return await self._media_player_service.restore_queue()
        return False

    def release_media_player_service(self) -> None:
        """Drop the MediaPlayerService but keep what it owes the speaker (#2143).

        A mid-game speaker switch has to discard the service — it captures
        entity and platform at construction, so keeping it would route playback
        to the OLD device. But the service also holds the promises made to that
        device: its pre-game volume (#1516) and its pre-game queue (#2143).
        Nulling the reference alone threw both away, silently, and the old
        speaker was left at party volume with Beatify's last track on it.

        The volume half of that was already broken before #2143 existed and
        nobody had noticed: ``UpdateLobbyView`` explicitly permits a speaker
        switch during PLAYING and REVEAL, which is exactly when a volume has
        been captured.
        """
        service = self._media_player_service
        if service is not None:
            snapshot = service.snapshot_saved_states()
            if snapshot:
                self._pending_speaker_states.update(snapshot)
        self._media_player_service = None
        # #4159: a round start parked in the old speaker's play_song stops
        # waiting for it now, not when that speaker gets round to answering.
        task = self._start_play_task
        if task is not None and not task.done():
            task.cancel()

    async def play_deferred_song(self, song: dict) -> bool:
        """Play a song that was deferred for intro splash (#321).

        Returns:
            True if playback started, False otherwise.
        """
        if self._media_player_service:
            self._mark_playback_start()
            return await self._media_player_service.play_song(song)
        return False

    # ------------------------------------------------------------------
    # Party Lights (#331)
    # ------------------------------------------------------------------

    async def configure_party_lights(
        self,
        entity_ids: list[str],
        intensity: str = "medium",
        light_mode: str = "dynamic",
        wled_presets: dict[str, int] | None = None,
    ) -> None:
        """Configure and start Party Lights for the game.

        #2638: the concrete service is built by the injected ``party_lights``
        factory. With no factory wired (a game-logic unit test) this is a
        silent no-op and the game runs without lights.
        """
        factory = self._service_factories.party_lights
        if factory is None:
            _LOGGER.debug("No party-lights factory wired — party lights unavailable")
            return

        # #1402 B2: a reconfigure (admin changes intensity / mode / entities
        # mid-game via admin_set_party_lights) previously replaced the active
        # service outright — the old one was never stopped, so its captured
        # pre-party light states were dropped and the new service's start()
        # re-captured states that are now the PARTY colors it had applied. On
        # game-end the new service would then "restore" lights to party colors,
        # permanently losing the user's real original states. Carry the genuine
        # pre-party snapshot forward into the new instance so overlapping
        # entities still restore to their true original look.
        previous = self._party_lights or self._celebrating_lights
        inherited_states = previous.snapshot_saved_states() if previous else None
        # #4206: a celebration still running would paint over the new service.
        if self._celebrating_lights:
            await self._stop_celebrating_lights()

        self._party_lights = factory()
        await self._party_lights.start(
            entity_ids,
            intensity,
            light_mode,
            wled_presets,
            inherited_states=inherited_states,
        )
        # #2649: remember what was configured. Turning the lights off drops the
        # service (and with it the entity list), so without this the host could
        # switch them off from their phone and had no way to switch them back
        # on — the setup section is hidden during play.
        self.party_lights_config = {
            "entity_ids": list(entity_ids),
            "intensity": intensity,
            "light_mode": light_mode,
            "wled_presets": dict(wled_presets) if wled_presets else None,
        }

    async def disable_party_lights(self) -> None:
        """Stop Party Lights and restore original light states.

        #2649: ``party_lights_config`` is deliberately NOT cleared. Switching
        the lights off at 10pm is a moment, not a decision to unconfigure them
        — and the phone needs the entity list to switch them back on.
        """
        await self._stop_celebrating_lights()
        if self._party_lights:
            await self._party_lights.stop()
            self._party_lights = None

    def _start_light_celebration(self) -> None:
        """Run the END celebration in the background, then restore (#4206).

        The service is detached right away, so the END state reports the lights
        as off, as it did when the celebration was awaited.
        """
        lights = self._party_lights
        if not lights:
            return
        self._party_lights = None
        self._celebrating_lights = lights
        task = asyncio.create_task(self._celebrate_and_restore(lights))
        self._celebration_task = task
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)

    async def _celebrate_and_restore(self, lights: PartyLightsProtocol) -> None:
        try:
            await lights.celebrate()
        except Exception:  # noqa: BLE001
            _LOGGER.warning("Party Lights celebration failed")
        # disable/configure may have stopped this service in the meantime.
        if self._celebrating_lights is lights:
            await self._stop_celebrating_lights()

    async def _stop_celebrating_lights(self) -> None:
        lights, self._celebrating_lights = self._celebrating_lights, None
        if lights:
            await lights.stop()

    async def wait_for_light_celebration(self) -> None:
        """Let a running celebration finish before a teardown cuts it (#4206)."""
        task = self._celebration_task
        if task and not task.done():
            await asyncio.wait({task})

    async def _lights_set_phase(self, phase: GamePhase) -> None:
        """Set Party Lights phase color (fire-and-forget)."""
        if self._party_lights:
            try:
                await self._party_lights.set_phase(phase)
            except Exception:  # noqa: BLE001
                _LOGGER.warning("Party Lights phase change failed")

    async def _lights_flash(self, color: str) -> None:
        """Flash Party Lights (fire-and-forget)."""
        if self._party_lights:
            try:
                task = asyncio.create_task(self._party_lights.flash(color))
                self._bg_tasks.add(task)
                task.add_done_callback(self._bg_tasks.discard)
            except Exception:  # noqa: BLE001
                _LOGGER.warning("Party Lights flash failed")

    def current_volume(self) -> float:
        """The speaker's volume right now, 0.0-1.0 (#2557).

        The host's phone used to assume 0.5 because no volume ever reached the
        client: ``volume_changed`` is only sent back in reply to the host's own
        tap, and the state payload carried nothing. So the first press of
        up/down was made blind, and the at-the-limit guard was checking an
        invented number.

        Reads through to the media player when one is attached, so the value
        follows changes made outside Beatify (the speaker's own app, another HA
        automation) rather than only the taps we made ourselves.
        """
        if self._media_player_service:
            with contextlib.suppress(Exception):
                self.volume_level = self._media_player_service.get_volume()
        return self.volume_level

    def adjust_volume(self, direction: str) -> float:
        """
        Adjust volume level by step (Story 6.4).

        Args:
            direction: "up" to increase, "down" to decrease

        Returns:
            New volume level (clamped 0.0 to 1.0)

        """
        # Sync with actual media player volume before adjusting
        if self._media_player_service:
            self.volume_level = self._media_player_service.get_volume()

        if direction == "up":
            self.volume_level = min(1.0, self.volume_level + VOLUME_STEP)
        elif direction == "down":
            self.volume_level = max(0.0, self.volume_level - VOLUME_STEP)

        return self.volume_level
