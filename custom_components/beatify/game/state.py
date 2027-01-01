"""Game state management for Beatify.

Subsystem ownership
-------------------
GameState is the central coordinator.  It **owns** (creates and holds
a reference to) the following subsystems:

* ``PlayerRegistry`` — player lifecycle, lookups, sessions, reactions
* ``PowerUpManager`` — steals, bet tracking, streak achievements
* ``ChallengeManager`` — artist challenge & movie quiz state and logic
* ``RoundManager`` — round number, timer/deadline, intro mode, metadata
* ``HighlightsTracker`` — game highlights reel (exact matches, streaks, …)

It **references** (does not own, receives from outside):

* ``StatsService`` — historical game statistics and song difficulty
* media player — built on first round from the injected factory (#2638)
* party lights — optional, built from the injected factory (#2638)
* TTS announcer — optional, built from the injected factory (#2638)

#2638: GameState does not import ``services.*`` and does not know Home
Assistant exists when it builds these — nor, since #2710, when it drives them:
the post-announcement resume watchdog was the last place the game logic read
``hass.states`` and called a ``media_player`` service itself. It is handed a
``GameOutputFactories`` bundle (game/protocols.py) at construction; the
composition root fills it with HA-backed factories, a test fills it with fakes
or leaves it empty. The admin spectator WebSocket used to live here too — it is
an aiohttp socket the server opens and closes, so it now lives on
``BeatifyWebSocketHandler``.

Serialization is handled by ``GameStateSerializer`` (game/serializers.py)
which builds broadcast-ready dicts from GameState without GameState
needing to know its own wire format.

Reset logic uses ``GameStateConfig`` (game/config.py), a dataclass
whose fields define every resettable attribute and its default value.
"""

from __future__ import annotations

import asyncio
import logging
import time
from enum import Enum
from typing import TYPE_CHECKING, Any

from custom_components.beatify.const import (
    BROWSER_PREVIEW_SECONDS,
    BROWSER_TARGET_ROLES,
    DIFFICULTY_SCORING,
)
from custom_components.beatify.providers import PLATFORM_BROWSER

from .challenges import (
    ArtistChallenge,  # noqa: F401 (re-exported for backward compatibility)
    ChallengeManager,
    MovieChallenge,  # noqa: F401 (re-exported for backward compatibility)
    build_artist_options,  # noqa: F401 (re-exported for backward compatibility)
    build_movie_options,  # noqa: F401 (re-exported for backward compatibility)
)
from .config import GameStateConfig
from .highlights import HighlightsTracker
from .player import PlayerSession
from .playlist import PlaylistManager, get_playback_uri
from .player_registry import PlayerRegistry
from .powerups import PowerUpManager
from .round_manager import RoundManager
from .scoring import (
    ScoringService,
)
from .protocols import (
    GameOutputFactories,
    MediaPlayerProtocol,
    PartyLightsProtocol,
)
from .state_auto_advance import RevealAutoAdvanceMixin
from .state_challenge import ChallengeMixin
from .state_leaderboard import LeaderboardMixin
from .state_lifecycle import RoundLifecycleMixin
from .state_media import MediaControlMixin
from .state_pause import PauseResumeMixin
from .state_player import PlayerLifecycleMixin
from .state_reveal_transition import RevealTransitionMixin
from .state_round_delegation import RoundManagerDelegationMixin
from .state_setup import GameSetupMixin
from .state_scoring import RoundScoringMixin
from .state_serialization import StateSerializationMixin
from .state_tts import TtsAnnouncerMixin
from .state_vote_window import VoteWindowMixin

from .types import RoundAnalytics, _get_decade_label

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from homeassistant.core import HomeAssistant

    from custom_components.beatify.services.stats import StatsService

_LOGGER = logging.getLogger(__name__)


class GamePhase(Enum):
    """Game phase states."""

    LOBBY = "LOBBY"
    PLAYING = "PLAYING"
    REVEAL = "REVEAL"
    END = "END"
    PAUSED = "PAUSED"


# ---------------------------------------------------------------------------
# Phase-transition table (Issue #1273, AC#1 consolidation increment)
# ---------------------------------------------------------------------------
#
# The legal *forward* phase transitions, derived from every ``_set_phase`` call
# site in this module. This makes the transition graph an explicit, auditable
# data structure layered on the single ``_set_phase`` chokepoint — the exact
# follow-up the ``_set_phase`` docstring invited ("Follow-up increments can
# layer a transition table on top of this single chokepoint").
#
# IMPORTANT — observational, not enforcing: ``_set_phase`` only logs a WARNING
# when an *unexpected* edge is taken; it never raises and never blocks the
# write. This is deliberately behaviour-preserving: it surfaces drift (a new
# transition added without updating this table, or a genuinely illegal flip)
# without ever changing control flow. Exemptions: same-phase writes (e.g. the
# PLAYING→PLAYING next-round commit) and ``restore=True`` resumes are never
# checked — a resume legitimately restores PAUSED→PLAYING / PAUSED→REVEAL.
#
# Edges (source → allowed targets):
#   * LOBBY and END are valid targets from ANY phase — create_game /
#     rematch / reset re-initialise to LOBBY from anywhere, and
#     ``advance_to_end`` is a documented universal terminal.
#   * LOBBY   → PLAYING            (first round via ``_initialize_round``)
#   * PLAYING → REVEAL, PAUSED     (reveal / pause)
#   * REVEAL  → PLAYING, PAUSED    (next-round commit / pause)
# Same-phase forward writes (LOBBY→LOBBY re-init, PLAYING→PLAYING next round)
# are covered by the same-phase exemption, not by this table.
_VALID_PHASE_TRANSITIONS: dict[GamePhase, frozenset[GamePhase]] = {
    # LOBBY -> PAUSED is legitimate: if the very first round's playback fails
    # (e.g. the speaker is unreachable), the playback-failure handler pauses the
    # game while it is still in LOBBY (the PLAYING transition never completes).
    # See state_lifecycle playback-failure path (#768/#1627 speaker fails).
    GamePhase.LOBBY: frozenset({GamePhase.PLAYING, GamePhase.PAUSED}),
    GamePhase.PLAYING: frozenset({GamePhase.REVEAL, GamePhase.PAUSED}),
    GamePhase.REVEAL: frozenset({GamePhase.PLAYING, GamePhase.PAUSED}),
    GamePhase.PAUSED: frozenset(),
    GamePhase.END: frozenset(),
}

# Targets reachable from *any* source phase (re-init + universal terminal).
_UNIVERSAL_PHASE_TARGETS: frozenset[GamePhase] = frozenset(
    {GamePhase.LOBBY, GamePhase.END}
)

# Issue #1725: hard cap on consecutive finale sudden-death playoff rounds so a
# stubborn tie (e.g. nobody submitting) can never loop forever — once hit, the
# game falls back to today's shared-winner behavior.
FINALE_PLAYOFF_MAX_ROUNDS = 5

# #3261: why GameState.skip_song refused. The admin handler turns each into
# its own error frame; ``None`` means the song was swapped.
SKIP_SONG_NOT_PLAYING = "not_playing"
SKIP_SONG_NO_SONGS = "no_songs"
SKIP_SONG_FAILED = "failed"


class GameState(
    ChallengeMixin,
    GameSetupMixin,
    LeaderboardMixin,
    MediaControlMixin,
    PauseResumeMixin,
    PlayerLifecycleMixin,
    RevealAutoAdvanceMixin,
    RevealTransitionMixin,
    RoundLifecycleMixin,
    RoundManagerDelegationMixin,
    RoundScoringMixin,
    StateSerializationMixin,
    TtsAnnouncerMixin,
    VoteWindowMixin,
):
    """Manages game state and phase transitions.

    The TTS / spoken-announcement subsystem (Issue #1271 first-increment
    extraction) lives in :class:`~custom_components.beatify.game.state_tts.TtsAnnouncerMixin`.

    The leaderboard / ranking subsystem (Issue #1271 next-increment
    extraction) lives in :class:`~custom_components.beatify.game.state_leaderboard.LeaderboardMixin`.

    The media-player & party-lights output subsystem (Issue #1271
    next-increment extraction) lives in
    :class:`~custom_components.beatify.game.state_media.MediaControlMixin`.

    The challenge-delegation subsystem (Issue #1271 next-increment
    extraction, stacked on the media extraction) lives in
    :class:`~custom_components.beatify.game.state_challenge.ChallengeMixin`.

    The player-lifecycle subsystem (Issue #1271 next-increment extraction:
    PlayerRegistry + PowerUpManager delegation — player lookups, sessions,
    reactions, admin, steal/streak/bet pass-throughs) lives in
    :class:`~custom_components.beatify.game.state_player.PlayerLifecycleMixin`.

    The Title & Artist REVEAL vote-window subsystem (Issue #1271
    next-increment extraction — the #1180 Phase 4 vote-window scheduling +
    finalization writers the challenge-delegation cut deliberately left
    behind, coupled to the score lock and the auto-advance task) lives in
    :class:`~custom_components.beatify.game.state_vote_window.VoteWindowMixin`.

    The round-scoring & round-stats subsystem (Issue #1271 next-increment
    extraction, stacked on the vote-window cut — the round-end scoring pass
    plus highlights / analytics / song-result recording, i.e. the
    ``_end_round_unlocked`` phase 2 & 3 helpers; the shared
    ``_score_all_players`` loop deliberately stays here so the round-end and
    vote-window deferred-rescore paths cannot drift) lives in
    :class:`~custom_components.beatify.game.state_scoring.RoundScoringMixin`.

    The state-serialization & game-summary subsystem (Issue #1271
    next-increment extraction, stacked on the round-scoring cut — the
    frontend/StatsService serialization entry points ``get_state`` /
    ``get_reveal_players_state`` plus the end-of-game summary
    (``finalize_game``), live performance comparison (``get_game_performance``
    / ``_calculate_current_avg``), the ``StatsService`` wiring
    (``set_stats_service``) and the difficulty lookup (``get_song_difficulty``))
    lives in
    :class:`~custom_components.beatify.game.state_serialization.StateSerializationMixin`.

    The round-lifecycle / round-start subsystem (Issue #1271 next-increment
    extraction, stacked on the state-serialization cut — the full
    ``start_round`` orchestration
    (song selection, playback dispatch, metadata build, round-state commit) and
    its setup helpers (``_ensure_media_player_service``, ``_prepare_intro_round``,
    ``_build_round_metadata``, ``_initialize_round``); the round-*end* /
    REVEAL-transition path deliberately stays here) lives in
    :class:`~custom_components.beatify.game.state_lifecycle.RoundLifecycleMixin`.

    The pause / resume subsystem (Issue #1271 next-increment extraction, stacked
    on the round-lifecycle cut — the PLAYING/REVEAL→PAUSED pause gate
    (``pause_game``: phase snapshot, timer + media-playback stop, REVEAL
    auto-advance supersession) and the PAUSED→(previous phase) resume restore
    (``resume_game``: remaining-deadline timer/intro-timer restart, media
    resume, or immediate round-end if the deadline elapsed during the pause —
    always writing the phase through ``_set_phase(restore=True)`` so a
    resume-to-REVEAL never re-stamps ``reveal_started_at``); the ``_set_phase``
    chokepoint and ``_timer_countdown`` / ``end_round`` stay on ``GameState``)
    lives in
    :class:`~custom_components.beatify.game.state_pause.PauseResumeMixin`.

    The REVEAL auto-advance subsystem (Issue #1271 next-increment extraction,
    off ``main`` after the pause/resume cut — the #1012 unattended REVEAL→next
    machinery: the song-end / dwell auto-advance task (``_reveal_auto_advance``),
    the zero-guesses idle-halt task (``_reveal_idle_halt``), their shared
    song-end poll (``_song_finished``) and the cancel hook
    (``_cancel_auto_advance``); the scheduler that *starts* these tasks
    (``_schedule_reveal_advance``) and the ``_set_phase`` chokepoint stay on
    ``GameState``) lives in
    :class:`~custom_components.beatify.game.state_auto_advance.RevealAutoAdvanceMixin`.

    The game-setup subsystem (Issue #1271 next-increment extraction, off
    ``main`` — the new-session builder (``create_game``: token generation,
    PlaylistManager construction, storefront detection, round-tracking + config
    reset, challenge / power-up / mode configuration), the teardown
    (``end_game``) and the player-preserving rebuild (``rematch_game``), their
    shared field-reset (``_reset_game_internals``) and the Apple-Music
    storefront detection (``_detect_storefront``); the ``_set_phase`` chokepoint
    and ``_apply_config`` / ``_default_config`` stay on ``GameState``) lives in
    :class:`~custom_components.beatify.game.state_setup.GameSetupMixin`.

    The round-timer & REVEAL/terminal-transition subsystem (Issue #1271
    next-increment extraction, off ``main`` — the forward-flow machinery that
    carries a round from "all guesses in / timer expired" through REVEAL to the
    terminal END phase: the early-reveal gate (``check_all_guesses_complete``,
    ``_trigger_early_reveal``, ``trigger_early_reveal_if_complete``), the
    round-timer task (``_timer_countdown``, ``cancel_timer``), the REVEAL
    transition helpers (``_transition_to_reveal``, ``_apply_reveal_lights``), the
    intro-splash / deadline delegations (``confirm_intro_splash``,
    ``is_deadline_passed``) and the terminal ``advance_to_end``; the
    ``_set_phase`` chokepoint, ``_score_all_players``, ``_end_round_unlocked`` and
    ``_schedule_reveal_advance`` round-end SSOT stay on ``GameState``) lives in
    :class:`~custom_components.beatify.game.state_reveal_transition.RevealTransitionMixin`.

    The RoundManager delegation-property facade (Issue #1271 next-increment
    extraction, off ``main`` — the read-only / setter ``@property`` cluster that
    keeps the round-scoped public interface identical while the underlying
    attributes live on the owned ``RoundManager``: ``round`` / ``total_rounds`` /
    ``deadline`` / ``current_song`` / ``last_round`` / ``round_start_time`` /
    ``round_duration`` / ``song_stopped`` / ``round_analytics``, the intro-mode
    flags (``intro_mode_enabled`` / ``is_intro_round`` / ``intro_stopped`` /
    ``intro_splash_pending``), ``early_reveal``, ``metadata_pending`` and the
    ``PlaylistManager``-backed ``songs_remaining`` count; these are a pure
    pass-through facade with no SSOT of their own, the managers themselves stay
    on ``GameState``) lives in
    :class:`~custom_components.beatify.game.state_round_delegation.RoundManagerDelegationMixin`.
    """

    def __init__(
        self,
        time_fn: Callable[[], float] | None = None,
        *,
        service_factories: GameOutputFactories | None = None,
    ) -> None:
        """
        Initialize game state.

        Args:
            time_fn: Optional time function for testing. Defaults to time.time.
            service_factories: How to build the media player / party lights /
                TTS services (#2638). Omitted = none of them are wired, which is
                how the game logic is constructed without Home Assistant.

        """
        self._now = time_fn or time.time
        # #2638: the only route from the domain to a concrete output service.
        self._service_factories = service_factories or GameOutputFactories()
        self._hass: HomeAssistant | None = None
        self.game_id: str | None = None
        # #2688: songs already reported as wrong data in this game. Joining
        # needs nothing but a name, so the per-player cap (#2579) alone lets one
        # phone with twenty names file twenty issues per reveal. Reset with
        # every new game_id.
        self.reported_songs: set[str] = set()
        self.admin_token: str | None = None  # Issue #386: REST admin auth
        # #2947: the game_id this game replaced through a rematch. A guest who
        # scanned the QR code during the podium still holds that id; the
        # game-status endpoint uses it to point them at the rematch lobby
        # instead of answering "does not exist". One generation only.
        self.rematched_from_game_id: str | None = None
        #: #4210: True when the lobby was not opened by the admin page (API,
        #: automation, script), so the admin page's saved setup must not
        #: replace its settings. A wizard run by the host clears it; a rematch
        #: keeps it, because it carries the same settings over.
        self.keeps_own_setup: bool = False
        # #1358: monotonic game-identity epoch. Bumped by create_game /
        # end_game / rematch_game so a long-running start_round can detect that
        # the game it was launched for has been torn down or replaced while it
        # was parked inside an await (verify_responsive / play_song), and bail
        # instead of stamping PLAYING onto a game with game_id=None / no players.
        self._game_epoch: int = 0
        self.phase: GamePhase = GamePhase.LOBBY
        # #1012: REVEAL auto-advance (seconds; 0 = manual) + its task handle
        self.reveal_auto_advance: int = 0
        self._auto_advance_task: asyncio.Task | None = None
        # #1540 review: handle for the LOBBY media-player pre-warm task so a
        # game reset/recreate can cancel a still-running warm-up (analogous to
        # _auto_advance_task) instead of orphaning it.
        self._prewarm_task: asyncio.Task | None = None
        # #3041: the REST end-game hands the speaker back (volume + queue) in
        # the background so `game_ended` is not held up by the ~8 s Music
        # Assistant restore. The handle lets the next game wait for it before
        # it touches the same speaker.
        self._speaker_handback_task: asyncio.Task | None = None
        # #1180 Phase 4: title/artist near-miss vote window is open in REVEAL.
        self._title_artist_voting_open: bool = False
        # #1180: server-owned wall-clock deadline (in self._now units) for the
        # open vote window, so the serializer publishes an authoritative
        # vote_seconds_remaining (no client clock-skew). None when not voting.
        self._title_artist_vote_deadline: float | None = None
        # #1371: pause snapshot of the open vote window. pause_game() cancels the
        # vote-window task, whose CancelledError handler async-resets
        # _title_artist_voting_open / _title_artist_vote_deadline before
        # resume_game() runs — so the live flags are unreliable at resume time.
        # These capture the window state at pause so resume can re-arm it.
        self._paused_vote_open: bool = False
        self._paused_vote_deadline: float | None = None
        # #2883: pause snapshot of the round clock. A pause out of PLAYING
        # freezes the time left in the round; resume re-stamps the deadline
        # from it instead of letting the pause eat the round. None when the
        # pause did not interrupt a running round clock.
        self._paused_round_remaining_ms: int | None = None
        self._paused_at: float | None = None
        self._paused_clock_unstarted: bool = False
        # #1048: ms timestamp REVEAL was entered — clients compute remaining
        # countdown vs Date.now(). None outside REVEAL.
        self.reveal_started_at: int | None = None
        # Issue #331: Party Lights service
        self._party_lights: PartyLightsProtocol | None = None
        # #4206: the service running the END celebration, and its task.
        self._celebrating_lights: PartyLightsProtocol | None = None
        self._celebration_task: asyncio.Task | None = None
        # #2649: the last party-lights configuration, kept across a disable so
        # the host can switch them back on from their phone. None until the
        # lights are configured at all.
        self.party_lights_config: dict[str, Any] | None = None
        # Issue #447 / #1271: TTS announcement subsystem state lives in
        # TtsAnnouncerMixin; initialize it here so the attributes exist before
        # any announcement fires.
        self._init_tts_state()
        self._bg_tasks: set[asyncio.Task] = (
            set()
        )  # Issue #391: prevent GC of fire-and-forget tasks

        # Issue #347: Player management delegated to PlayerRegistry
        self._player_registry = PlayerRegistry(self._now)

        # Issue #464: Round lifecycle delegated to RoundManager
        self._round_manager = RoundManager(self._now)

        # Issue #464: Default config for config-driven reset
        self._default_config = GameStateConfig()

        # Apply config defaults to self
        self._apply_config(self._default_config)

        # Services (Epic 4)
        self._playlist_manager: PlaylistManager | None = None
        self._media_player_service: MediaPlayerProtocol | None = None
        # #2143: what speakers the game has switched away from still owe their
        # owners — {entity_id: {"volume": …, "queue": …}}. Lives on the game,
        # not on the service, because the service is exactly what a speaker
        # switch throws away. `release_media_player_service` fills it,
        # `_ensure_media_player_service` hands it to the replacement.
        self._pending_speaker_states: dict[str, dict[str, Any]] = {}
        # #4159: the round start's pending play_song, the speakers a switch
        # took it away from, and their running stop calls.
        self._start_play_task: asyncio.Future[bool] | None = None
        self._retired_speakers: dict[str, MediaPlayerProtocol] = {}
        self._retiring_tasks: set[asyncio.Future[None]] = set()
        # #4146: True once this game has asked a speaker to start a song.
        self._playback_start_attempted: bool = False

        # Callback for round end (Story 4.5)
        self._on_round_end: Callable[[], Awaitable[None]] | None = None

        # #1753: callback for the terminal game-end. Wired by the WS handler to
        # `finalize_and_end` so the unattended REVEAL auto-advance final round
        # runs the SAME one-shot (claim + record_game + advance_to_end) as the
        # two admin sockets — recording stats + firing the podium TTS exactly
        # once. When unset (REST/service path or tests) the auto-advance falls
        # back to `advance_to_end` directly.
        self._on_game_end: Callable[[], Awaitable[None]] | None = None

        # #3604: tells the room a round 2+ start is slow (`song_starting`) or
        # that its song failed and the next one is tried (`song_start_failed`).
        # Wired by the WS handler to a plain typed broadcast.
        self._on_song_start_notice: Callable[[str], Awaitable[None]] | None = None

        # Volume control (Story 6.4)
        self.volume_level: float = 0.5  # Default 50%

        # Platform identifier for playback routing (replaces is_mass). A
        # property: a browser target also caps the round timer (see below).
        self.platform = "unknown"

        # Stats service reference (Story 14.4)
        self._stats_service: StatsService | None = None
        # #4220: (game_id, comparison) as taken by record_game.
        self._recorded_comparison: tuple[str | None, dict[str, Any]] | None = None
        # #4009: who won the last party game — the TV lobby's "Last time" line.
        # Set by the HTTP/WS layer when a lobby opens (create, rematch); only
        # the LOBBY payload carries it. See services/game_history.py.
        self.last_game: dict[str, Any] | None = None

        # Issue #351: Power-up system (steals, bets, streak tracking)
        self._powerup_manager = PowerUpManager()

        # Story 20.1 / Issue #28: Challenge state (artist + movie quiz)
        self._challenge_manager = ChallengeManager()

        # Issue #442: Closest Wins mode
        self.closest_wins_mode: bool = False

        # Issue #1726: Ramp-up (difficulty-arc) song ordering
        self.rampup_order_enabled: bool = False
        # #1475: 0 = alle spielbaren Songs (historisches Verhalten).
        self.max_rounds: int = 0

        # Issue #827: Sudden Death mode (last-place player eliminated per round)
        self.sudden_death_mode: bool = False

        # #2586: what the host picked on this reveal for the next round, and
        # the one-round notice for the room once a real change has landed.
        self._pending_round_settings: dict[str, Any] = {}
        self.round_settings_notice: dict[str, Any] | None = None

        # Issue #1725: Finale ×2 (double the last round's score) + finale
        # sudden-death tiebreaker (playoff among tied leaders when songs remain).
        self.finale_double_enabled: bool = False
        self.finale_tiebreaker_enabled: bool = False
        # Runtime bookkeeping for the tiebreaker playoff (reset per game).
        self._finale_playoff_rounds: int = 0
        self._finale_playoff_active: bool = False

        # Issue #1724: Comeback Token — opt-in catch-up steal for trailing
        # players after the halfway round.
        self.comeback_token_enabled: bool = False
        # #2721: names granted a Comeback Token in the round that just ended.
        # Transient — recomputed by _maybe_grant_comeback_tokens() at the end
        # of every round, and empty in all but the halfway one.
        self.comeback_granted_this_round: list[str] = []
        # #4002: names handed a fresh sabotage token in the round that just
        # ended (#3881, every 7th song). Same lifecycle as the comeback list:
        # recomputed at the end of every round, empty in all but refill rounds.
        self.sabotage_refilled_this_round: list[str] = []

        # Issue #1727: Difficulty-aware bet scaling — the won-bet payout scales
        # with difficulty (easy 2x / normal 3x / hard 5x) instead of a flat 3x,
        # so betting stays worthwhile on Hard. Opt-in; default off = flat 3x.
        self.difficulty_bet_scaling_enabled: bool = False

        # Issue #1665: Sabotage powerup — one token per player per game, spent on
        # an opponent who is still guessing. Opt-in; default off = no tokens.
        self.sabotage_enabled: bool = False
        # #3881: refill the token every SABOTAGE_REFILL_EVERY_SONGS songs.
        self.sabotage_refill_enabled: bool = False
        # #4284: minus points for a wrong artist guess.
        self.artist_penalty_enabled: bool = False

        # Issue #42: Metadata update callback
        self._on_metadata_update: Callable[[dict[str, Any]], Awaitable[None]] | None = (
            None
        )

        # Issue AF2-013: Lock to prevent concurrent score updates
        self._score_lock: asyncio.Lock = asyncio.Lock()
        # #3261: True while skip_song swaps the running round's song. The
        # round is rolled back for that time, so end_round and void_round wait
        # it out instead of scoring the old song.
        self._song_swap_pending: bool = False

        # Issue #75: Game highlights reel
        self.highlights_tracker = HighlightsTracker()

        # Issue #441: Observer callbacks for HA entity updates
        self._state_callbacks: list[Callable[[], None]] = []

        # #2638: observers notified when a game is torn down or rebuilt
        # (``_reset_game_internals``). The server uses this to drop its admin
        # spectator socket at exactly the moment GameState used to null it.
        self._reset_callbacks: list[Callable[[], None]] = []

    def _apply_config(self, config: GameStateConfig) -> None:
        """Apply a GameStateConfig to self, setting all config-managed fields."""
        for field_name in GameStateConfig.field_names():
            setattr(self, field_name, getattr(config, field_name))

    @property
    def platform(self) -> str:
        """The speaker's platform identifier (``music_assistant``, ``sonos``…)."""
        return self._platform

    @platform.setter
    def platform(self, value: str) -> None:
        """Set the platform; a browser target caps the round at its preview.

        The preview a browser plays is 30 seconds long. Rounds on it are capped
        to that length instead of leaving the room silent for the rest of a
        45- or 60-second timer; the host's own choice stays stored and comes
        back with a real speaker. Every way a speaker is set (create, rematch,
        the lobby switch, the pre-start hook) writes this attribute, so the cap
        cannot drift from the speaker.
        """
        self._platform = value
        self._round_manager.round_duration_cap = (
            float(BROWSER_PREVIEW_SECONDS) if value == PLATFORM_BROWSER else None
        )

    @property
    def browser_playback(self) -> str | None:
        """``"tv"`` / ``"phone"`` when a browser plays the music, else None."""
        return BROWSER_TARGET_ROLES.get(self.media_player or "")

    def set_hass(self, hass: HomeAssistant) -> None:
        """Store the Home Assistant instance for service creation."""
        self._hass = hass

    def register_state_callback(self, cb: Callable[[], None]) -> None:
        """Register a callback invoked on every state change (Issue #441)."""
        self._state_callbacks.append(cb)

    def unregister_state_callback(self, cb: Callable[[], None]) -> None:
        """Remove a previously registered state callback (Issue #441)."""
        try:
            self._state_callbacks.remove(cb)
        except ValueError:
            pass

    def _notify_state_callbacks(self) -> None:
        """Notify all registered state observers (Issue #441)."""
        for cb in self._state_callbacks:
            cb()

    def register_reset_callback(self, cb: Callable[[], None]) -> None:
        """Register a callback invoked on every game teardown/rebuild (#2638).

        Fired from ``_reset_game_internals`` — i.e. by ``end_game()`` and
        ``rematch_game()``, at the one point both share.
        """
        self._reset_callbacks.append(cb)

    def _notify_reset_callbacks(self) -> None:
        """Notify all registered reset observers (#2638)."""
        for cb in self._reset_callbacks:
            cb()

    def async_shutdown(self) -> None:
        """Cancel every running game task/timer on integration unload (#1391).

        ``async_unload_entry`` pops ``hass.data[DOMAIN]`` but never tore down the
        live game infrastructure. If a game was active at unload, the round-timer
        task (``_timer_task``), the intro auto-stop timer (``_intro_stop_task``),
        the background metadata task (``_metadata_task``), the REVEAL
        ``_auto_advance_task`` and the fire-and-forget ``_bg_tasks`` (#391) all
        kept running against an orphaned GameState — firing media_player service
        calls and racing a fresh GameState after reload (two timers driving one
        media player). This cancels them all idempotently.
        """
        # Round timer, intro timer, and background metadata task all live on the
        # RoundManager (their cancel helpers are defensive no-ops when idle).
        self._round_manager.cancel_timer()
        self._round_manager._cancel_intro_timer()
        self._round_manager._cancel_sample_timer()  # #3152
        self._round_manager._cancel_metadata_task()
        # REVEAL auto-advance task (#1012).
        self._cancel_auto_advance()
        # Fire-and-forget party-light / media / TTS tasks (#391).
        for task in list(self._bg_tasks):
            if not task.done():
                task.cancel()
        self._bg_tasks.clear()

    # ------------------------------------------------------------------
    # Phase transitions — Single Source of Truth (Issue #1273)
    # ------------------------------------------------------------------
    #
    # ALL writes to ``self.phase`` now go through ``_set_phase`` — including the
    # two ``resume_game`` restores, which pass ``restore=True`` (#1273). There
    # are no remaining direct ``self.phase = …`` assignments anywhere in the
    # codebase. This makes the backend the one authoritative owner of the game
    # phase and gives every transition a single, auditable chokepoint. Two
    # invariants that were previously hand-maintained at each scattered
    # ``self.phase = …`` site are now enforced here so they can never drift:
    #
    #   * ``reveal_started_at`` (#1048) is owned by forward transitions: non-None
    #     *iff* phase is REVEAL — stamped on entry to REVEAL, cleared on every
    #     other forward transition. A ``restore=True`` resume deliberately leaves
    #     it untouched (resume must not restart the auto-advance countdown).
    #   * registered state observers (#441) are notified on every phase change.
    #
    # This centralises the *write* path. An explicit, auditable transition
    # table (``_VALID_PHASE_TRANSITIONS`` above) is now layered on top of this
    # chokepoint: ``_set_phase`` logs a WARNING on any forward edge missing from
    # the table. The check is observational only — it never raises or blocks, so
    # behaviour is unchanged; it exists to surface drift (an un-tabled new edge
    # or a genuinely illegal flip).

    def _set_phase(
        self, new_phase: GamePhase, *, notify: bool = True, restore: bool = False
    ) -> None:
        """Authoritatively transition the game to ``new_phase``.

        The single write-point for ``self.phase`` (Issue #1273). Maintains the
        ``reveal_started_at`` invariant (#1048) and notifies state observers
        (#441) so no transition site has to remember either bookkeeping step.

        Args:
            new_phase: The phase to transition into.
            notify: Whether to fire registered state callbacks. Defaults to
                True; pass False only when the caller batches its own notify
                immediately afterwards (kept for callers that interleave other
                bookkeeping between the phase write and the broadcast).
            restore: Pass True only from ``resume_game`` (#1273). A resume
                *restores* a previously-saved phase rather than making a forward
                transition, so it must NOT re-stamp ``reveal_started_at`` — a
                resume-to-REVEAL would otherwise restart the auto-advance
                countdown. With ``restore=True`` the ``reveal_started_at`` value
                is left exactly as-is (neither stamped nor cleared); only the
                phase write + notify happen. This lets the two resume writes
                join the SSOT chokepoint without changing behaviour. Defaults to
                False (forward transitions own the timestamp invariant).

        """
        # #1273 (AC#1 consolidation): observational transition-validity check.
        # Logs — never raises, never blocks — when a forward edge isn't in the
        # explicit transition table, so drift (an un-tabled new transition or a
        # genuinely illegal flip) is surfaced without altering control flow.
        # Same-phase writes and restores are exempt (see the table comment).
        if not restore and new_phase is not self.phase:
            allowed = _VALID_PHASE_TRANSITIONS.get(self.phase, frozenset())
            if new_phase not in _UNIVERSAL_PHASE_TARGETS and new_phase not in allowed:
                _LOGGER.warning(
                    "Unexpected phase transition %s -> %s (not in transition "
                    "table); proceeding. If this is a new legitimate edge, add "
                    "it to _VALID_PHASE_TRANSITIONS (#1273).",
                    self.phase.value,
                    new_phase.value,
                )
        self.phase = new_phase
        # #1048: the REVEAL-entry timestamp is owned entirely by forward phase
        # transitions. Entering REVEAL stamps it; any other phase clears it.
        # A restore (resume) deliberately leaves the timestamp untouched — see
        # the ``restore`` arg docstring.
        if not restore:
            if new_phase is GamePhase.REVEAL:
                self.reveal_started_at = int(self._now() * 1000)
            else:
                self.reveal_started_at = None
        if notify:
            self._notify_state_callbacks()

    def current_time(self) -> float:
        """Return the current timestamp from the injected clock."""
        return self._now()

    # ------------------------------------------------------------------
    # Player registry / power-up delegation lives in PlayerLifecycleMixin
    # (Issue #1271 extraction). See game/state_player.py.
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # RoundManager delegation properties (round / total_rounds / deadline /
    # current_song / last_round / round_start_time / round_duration /
    # song_stopped / round_analytics / the intro-mode flags / early_reveal /
    # songs_remaining / metadata_pending) live in RoundManagerDelegationMixin
    # (Issue #1271 extraction). See game/state_round_delegation.py.
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Power-up delegation properties live in PlayerLifecycleMixin
    # (Issue #1271 extraction). See game/state_player.py.
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Game setup (create / reset / end / rematch) + Apple-Music storefront
    # detection live in GameSetupMixin (Issue #1271 extraction).
    # See game/state_setup.py.
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Pause / resume lives in PauseResumeMixin (Issue #1271 extraction).
    # See game/state_pause.py.
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Player lifecycle / lookup + power-up delegation lives in
    # PlayerLifecycleMixin (Issue #1271 extraction). See game/state_player.py.
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Early-reveal gate (check_all_guesses_complete / _trigger_early_reveal /
    # trigger_early_reveal_if_complete), the round-timer task (_timer_countdown
    # / cancel_timer), the REVEAL transition helpers (_transition_to_reveal /
    # _apply_reveal_lights), the intro-splash / deadline delegations
    # (confirm_intro_splash / is_deadline_passed) and the terminal
    # advance_to_end live in RevealTransitionMixin (Issue #1271 extraction).
    # See game/state_reveal_transition.py.
    # ------------------------------------------------------------------

    def set_round_end_callback(self, callback: Callable[[], Awaitable[None]]) -> None:
        """
        Set callback to invoke when round ends (for broadcasting).

        Args:
            callback: Async function to call when round ends

        """
        self._on_round_end = callback

    def set_game_end_callback(self, callback: Callable[[], Awaitable[None]]) -> None:
        """Set the terminal game-end callback (#1753).

        The WS handler wires this to ``finalize_and_end`` so the unattended
        REVEAL auto-advance final round records stats + runs the podium ceremony
        through the SAME one-shot claim as the two admin sockets, instead of
        calling ``advance_to_end`` directly (which skipped ``record_game`` and
        the game-end claim).

        Args:
            callback: Async function running the finalize + record + end-ceremony
                one-shot for the current game.

        """
        self._on_game_end = callback

    def set_metadata_update_callback(
        self, callback: Callable[[dict[str, Any]], Awaitable[None]]
    ) -> None:
        """
        Set callback to invoke when song metadata is ready (Issue #42).

        Args:
            callback: Async function to call with metadata dict when available

        """
        self._on_metadata_update = callback

    def set_song_start_notice_callback(
        self, callback: Callable[[str], Awaitable[None]]
    ) -> None:
        """Set the callback that announces a slow or failed song start (#3604).

        Args:
            callback: Async function called with the message type,
                ``"song_starting"`` or ``"song_start_failed"``.

        """
        self._on_song_start_notice = callback

    def _score_all_players(
        self, correct_year: int | None, all_players: list[PlayerSession]
    ) -> None:
        """Score every player for the current round via ScoringService.

        Single source of truth for the per-player score loop so the round-end
        path (_end_round_unlocked) and the title/artist rescore path
        (_finalize_title_artist_window) cannot drift. In title/artist mode the
        manager is passed so scoring uses the title+artist points path (#1180).
        NOT idempotent — ScoringService.score_player_round accumulates score,
        rounds_played and round_scores — so each player must be scored exactly
        once per round. The caller is responsible for that (the title/artist
        near-miss path defers scoring to a single post-resolve invocation).

        #816: wrap per player so an unexpected state shape in ONE player doesn't
        abort the round-end transition; the rest still score and the round ends.
        """
        title_artist_manager = (
            self._challenge_manager if self.title_artist_mode else None
        )
        for player in self.players.values():
            # #1748 / #2612: an eliminated player or a finale-playoff spectator
            # is out of the round — do not accumulate any further score for
            # them. Their frozen totals must stand, so skip the per-player
            # scoring pass entirely. (The intro speed-rank pool in
            # _score_intro_round independently excludes out-of-play players so
            # survivors' ranks are unaffected.)
            if player.out_of_play:
                # #2559 Ghost League: ein Ausgeschiedener raet weiter, aber in
                # seinen EIGENEN Topf. Das ist der einzige Zweig, der einen
                # out_of_play-Spieler ueberhaupt noch punkten laesst, und er
                # laeuft ueber `score_ghost_round`, das `score`, `round_scores`,
                # `streak` und `closest_players` nachweislich nicht anfasst —
                # genau die Zusage, die der #1748-Riegel gibt.
                #
                # Nur Ausgeschiedene, nicht die Zuschauer eines Finale-Stechens:
                # die sind naechste Runde wieder dabei und haben keine eigene
                # Liga. Und nur im Sudden-Death-Modus, weil es ausserhalb davon
                # keine Geister gibt.
                if (
                    self.sudden_death_mode
                    and player.eliminated
                    and not player.playoff_spectator
                ):
                    ScoringService.score_ghost_round(
                        player,
                        correct_year=correct_year,
                        round_start_time=self.round_start_time,
                        round_duration=self.scoring_round_duration,
                        difficulty=self.difficulty,
                    )
                # #3001: a guest the host sat out (#2746) did not guess. Say so
                # with the flag every reveal already reads, or the phone turns
                # the unset years_off into 0 and headlines "Exact!". Only the
                # flag — score, streak and round_scores stay frozen as above.
                elif player.sat_out_by_host:
                    player.missed_round = True
                continue
            try:
                ScoringService.score_player_round(
                    player,
                    correct_year=correct_year,  # type: ignore[arg-type]
                    round_start_time=self.round_start_time,
                    round_duration=self.scoring_round_duration,
                    difficulty=self.difficulty,
                    artist_challenge=self.artist_challenge,
                    movie_challenge=self.movie_challenge,
                    is_intro_round=self.is_intro_round,
                    intro_round_start_time=self._round_manager._intro_round_start_time,
                    all_players=all_players,
                    streak_achievements=self.streak_achievements,
                    bet_tracking=self.bet_tracking,
                    title_artist_manager=title_artist_manager,
                    difficulty_bet_scaling_enabled=self.difficulty_bet_scaling_enabled,
                )
            except (KeyError, AttributeError, TypeError, ValueError) as err:
                _LOGGER.error(
                    "Scoring failed for player %s in round %d: %s — "
                    "their score is unchanged this round, round still ends",
                    getattr(player, "name", "?"),
                    self.round,
                    err,
                )
                continue
            # Issue #1725: Finale ×2 — on the last round, double the round score
            # so a trailing player can still swing the game. Applied here (right
            # after the per-player pass, before Closest-Wins zeroing in
            # _score_round) so the extra half survives Closest-Wins the same way
            # the original half does: for a non-closest player Closest-Wins later
            # subtracts the (now doubled) round_score back out to 0, and the
            # closest player keeps the doubled total. Only the year/title-artist
            # accuracy component is doubled (round_score); streak/artist/movie/
            # intro bonuses are left single. No-op for a missed round
            # (round_score 0) or when the flag is off / it isn't the last round,
            # so normal scoring stays byte-for-byte unchanged.
            if self.finale_double_enabled and self.last_round and player.round_score:
                bonus = player.round_score
                player.score += bonus
                player.round_score += bonus
                if player.round_scores:
                    player.round_scores[-1] = player.round_score
            # #4177: after Finale ×2; Closest-Wins rewrites the entry later.
            player.round_totals.append(player.round_total)

    async def _fetch_metadata_async(self, uri: str) -> None:
        """
        Fetch album art in background and update current_song (Issue #42).

        Fix #124: Only updates album_art — artist/title come from playlist
        data (set in start_round) and are never overwritten by media player
        state, which can be stale or from a different track (especially on
        Sonos/Spotify where queue management introduces race conditions).

        Args:
            uri: The song URI to fetch metadata for

        """
        try:
            if not self._media_player_service:
                _LOGGER.warning("No media player service for metadata fetch")
                return

            # Wait for metadata (this is the slow part we moved to background)
            metadata = await self._media_player_service.wait_for_metadata_update(uri)

            # Fix #124: Only update album_art from media player.
            # Artist/title are authoritative from playlist data — media player
            # state can report stale/wrong track info (especially Sonos + Spotify).
            if self.current_song:
                current_uri = get_playback_uri(self.current_song)
                if current_uri == uri:
                    self.current_song["album_art"] = metadata.get(
                        "album_art", "/beatify/static/img/no-artwork.svg"
                    )
                    self.metadata_pending = False

                    _LOGGER.info(
                        "Album art updated for: %s - %s",
                        self.current_song.get("artist"),
                        self.current_song.get("title"),
                    )

                    # Invoke callback to broadcast update (album art only)
                    if self._on_metadata_update:
                        await self._on_metadata_update(
                            {
                                "artist": self.current_song["artist"],
                                "title": self.current_song["title"],
                                "album_art": self.current_song["album_art"],
                            }
                        )
                else:
                    _LOGGER.debug("Metadata arrived for different song, ignoring")
            else:
                _LOGGER.debug("Metadata arrived for different song, ignoring")

        except asyncio.CancelledError:
            _LOGGER.debug("Metadata fetch cancelled")
            raise
        except (KeyError, AttributeError, TypeError, OSError) as err:  # noqa: BLE001
            _LOGGER.warning("Failed to fetch metadata: %s", err)
            self.metadata_pending = False

    async def end_round(self) -> None:
        """
        End the current round and transition to REVEAL.

        Calculates scores for all players and invokes round end callback.
        Acquires _score_lock to prevent concurrent score mutations (AF2-013).

        """
        async with self._score_lock:
            await self._end_round_unlocked()

    async def _end_round_unlocked(self) -> None:
        """Inner end_round logic. Caller MUST hold _score_lock.

        Short orchestrator over the round-end phases (#1272). Each helper runs
        under the caller-held _score_lock — none acquires the lock itself, so
        the _unlocked contract is preserved:
          1. guard + setup (timer cancel, previous-rank snapshot, correct_year)
          2. _score_round            — scoring pass + closest-wins + round_results
          3. _record_round_stats     — highlights, analytics, song-result stats
          4. _transition_to_reveal   — REVEAL announcement + phase flip
          5. _schedule_reveal_advance — vote window / auto-advance / idle-halt
          6. _apply_reveal_lights    — party-light phase + event flashes
          7. round-end broadcast callback
        """
        # Guard: skip if already transitioned (e.g. timer + early reveal race)
        if self.phase != GamePhase.PLAYING:
            _LOGGER.debug("end_round skipped — phase already %s", self.phase.value)
            return
        # #3261: the host is swapping this round's song. The round has been
        # rolled back and is waiting for its new song; scoring it now would
        # score the old song against guesses that were just cleared.
        if self._song_swap_pending:
            _LOGGER.debug("end_round skipped — song swap in progress (#3261)")
            return
        # #4192: a song nobody heard is never scored. While its replacement is
        # loading the round simply runs on with the new song; otherwise
        # (unconfirmed or still starting intro) the round is dropped.
        if self._round_manager.song_never_started():
            await self._void_round_unlocked(None)
            return

        # Cancel timer if still running
        self.cancel_timer()

        # Issue #23: Cancel intro timer if running
        self._round_manager._cancel_intro_timer()
        # #3152: the sample stop belongs to PLAYING; the reveal gets its song
        # back unless the host stopped it on purpose.
        self._round_manager._cancel_sample_timer()
        await self._resume_sample_playback()
        # #3093: a splash the host never confirmed must not outlive PLAYING
        self._round_manager.clear_intro_splash()

        # Store current ranks before scoring for rank change detection (5.5)
        self._store_previous_ranks()

        # Get correct year from current song
        correct_year = self.current_song.get("year") if self.current_song else None

        # Issue #415: Warn if scoring without a correct year when players submitted
        if correct_year is None:
            submitted_count = sum(1 for p in self.players.values() if p.submitted)
            if submitted_count > 0:
                _LOGGER.warning(
                    "Scoring round %d with no correct_year — %d submitted player(s) "
                    "will receive 0 points (current_song=%s)",
                    self.round,
                    submitted_count,
                    "missing" if self.current_song is None else "no year field",
                )

        # Phase 2: scoring pass (year/title-artist), closest-wins, round_results
        self._score_round(correct_year)

        # Issue #827: Sudden Death — after scoring, eliminate the lowest
        # round-delta survivor (from round 2 on). Runs before REVEAL so the
        # elimination is part of the reveal broadcast.
        #
        # #1747: in the deferred title/artist near-miss path, _score_round has
        # NOT scored anyone yet (per-player scores depend on the post-vote-window
        # near-miss resolution). Running elimination now would read stale
        # round_score / round-delta values and cut the wrong player. Defer it too
        # — _finalize_title_artist_window runs it once after the deferred scoring
        # pass. Only the non-deferred path eliminates here.
        if not self._title_artist_scoring_deferred():
            self._apply_sudden_death_elimination()
            # Issue #1724: after the halfway round's scores are final, hand the
            # trailing third a one-time catch-up steal. Deferred to the
            # title/artist path (below) when scoring isn't final yet.
            self._maybe_grant_comeback_tokens()
            self._maybe_refill_sabotage()  # #3881

        # Phase 3: highlights, round analytics, persisted song-result stats
        await self._record_round_stats(correct_year)

        # Phase 4: REVEAL announcement + transition to the REVEAL phase
        await self._transition_to_reveal(correct_year)

        # Phase 5: schedule the title/artist vote window or REVEAL auto-advance
        self._schedule_reveal_advance()

        # Phase 6: party-light phase update + exact/correct flashes
        await self._apply_reveal_lights(correct_year)

        _LOGGER.info("Round %d ended, phase: REVEAL", self.round)

        # Invoke callback to broadcast state
        if self._on_round_end:
            _LOGGER.debug("Invoking round_end callback to broadcast REVEAL state")
            try:
                await self._on_round_end()
                _LOGGER.debug("Round_end callback completed successfully")
            except (ConnectionError, OSError, TypeError) as err:
                _LOGGER.error("Round_end callback failed: %s", err)
            except Exception:  # noqa: BLE001 — a broadcast error must not strand REVEAL
                # #1575: any unexpected error in the broadcast callback must not
                # escape — the round has already transitioned to REVEAL above, so
                # swallowing it here keeps the game state consistent and avoids a
                # frozen client. Log with traceback so the failure stays visible.
                _LOGGER.error(
                    "Round_end callback raised unexpectedly — REVEAL state may not "
                    "have been broadcast (round %d)",
                    self.round,
                    exc_info=True,
                )
        else:
            _LOGGER.warning(
                "No round_end callback set - REVEAL state will not be broadcast!"
            )

    # ------------------------------------------------------------------
    # Dropping a round without scoring it (Issue #2646)
    # ------------------------------------------------------------------

    def _replacement_loading(self) -> bool:
        """Whether a failed intro song's replacement is still loading (#4192)."""
        rm = self._round_manager
        return rm.replacement_loading and rm.replacement_pending

    async def void_round(self, reason: str | None = None) -> bool:
        """End the current round WITHOUT scoring it. Issue #2646.

        The host's escape hatch for a round the song ruined — a cover version,
        or twenty seconds of silence out of Music Assistant. ``end_round`` is the
        only other way out of PLAYING and it always scores: everyone who did not
        answer is marked as having missed, their streaks reset
        (``game/scoring.py``), and in Sudden Death one of them is eliminated
        (:meth:`_apply_sudden_death_elimination`) — a player knocked out of the
        game by a broken recording.

        A voided round costs nobody anything and pays nobody anything:

        * **No points, for anyone.** Players who already answered lose their
          guess along with everybody else. Half-scoring a round whose *data* is
          the thing in doubt would credit an accuracy nobody can vouch for, and
          it would make the card on the host's phone ("No points, no broken
          streaks, nobody is eliminated") a lie for three of the eight people in
          the room.
        * **No streak is touched.** ``reset_round()`` clears the per-round
          fields (guess, bet, bonuses) and deliberately leaves ``score``,
          ``streak`` and the #1666 shield alone, so a run survives the round.
        * **Nobody is eliminated**, because the elimination pass never runs.

        The round number does **not** rewind: a voided round 5 is followed by
        round 6, and the game still ends after ``total_rounds`` rounds — one of
        which scored nothing. ``total_rounds`` is the size of the playable song
        pool (#2647), so there is no spare song to hand out as a replacement,
        and rewinding the counter would let a playlist full of covers loop
        forever while ``last_round`` quietly lied about where the game was.

        Playback is stopped: the reason the host reached for this is that the
        thing coming out of the speaker is wrong.

        Args:
            reason: Optional reason chip the host picked (see
                ``VOID_ROUND_REASONS``). Recorded, never acted on — where such
                reports should go is not decided, so nothing in the UI promises
                that anyone will read them.

        Returns:
            True if the round was voided, False if the phase had already moved
            on (timer fired, a second admin socket got there first).

        """
        async with self._score_lock:
            return await self._void_round_unlocked(reason)

    async def _void_round_unlocked(self, reason: str | None) -> bool:
        """Inner :meth:`void_round`. Caller MUST hold ``_score_lock``."""
        # Same guard as _end_round_unlocked: the round timer may have expired
        # and scored the round while the host was reading the card.
        if self.phase != GamePhase.PLAYING:
            _LOGGER.debug("void_round skipped — phase already %s", self.phase.value)
            return False
        if self._song_swap_pending:
            _LOGGER.debug("void_round skipped — song swap in progress (#3261)")
            return False
        # #4192: a REVEAL now would be overwritten by the pending round start.
        if self._replacement_loading():
            _LOGGER.debug("void_round skipped — replacement song loading (#4192)")
            return False

        self.cancel_timer()
        self._round_manager._cancel_intro_timer()
        self._round_manager._cancel_sample_timer()  # #3152
        self._round_manager.clear_intro_splash()  # #3093

        song = self.current_song or {}
        self.round_voided = True
        self.void_reason = reason
        self.voided_rounds.append(
            {
                "round": self.round,
                "title": song.get("title", ""),
                "artist": song.get("artist", ""),
                "uri": song.get("uri_ma_library", ""),
                "reason": reason,
                "at": self._now(),
            }
        )
        _LOGGER.info(
            "Round %d voided by host (reason=%s, song=%s — %s): not scored, "
            "no streaks broken, no elimination",
            self.round,
            reason or "none given",
            song.get("artist", "?"),
            song.get("title", "?"),
        )

        # Drop this round's guesses. Score, streak and the #1666 shield are not
        # touched by reset_round, which is exactly the promise the card made.
        for player in self.players.values():
            player.reset_round()

        # The song is the problem — stop it rather than let it play out under
        # the reveal card.
        await self.stop_media()

        # Straight to REVEAL, without the scoring pass, the elimination, the
        # round-stats recording or the reveal announcement: there is no result
        # to announce, and _announce_reveal would read the scores we just
        # cleared. Story 18.9 reaction reset mirrors _transition_to_reveal.
        self._set_phase(GamePhase.REVEAL)
        await self._lights_set_phase(GamePhase.REVEAL)

        # No auto-advance is armed. A voided round means the host is already
        # holding the phone — they tap Next when the room has caught up — and
        # arming the #1012 song-end advance would wait on a song we just
        # stopped. This is the same "hold on REVEAL" state the zero-guess
        # idle-halt path (#1012 follow-up) leaves the game in.
        self._cancel_auto_advance()

        if self._on_round_end:
            try:
                await self._on_round_end()
            except Exception:  # noqa: BLE001 — a broadcast error must not strand REVEAL
                _LOGGER.error(
                    "Round_end callback raised while voiding round %d",
                    self.round,
                    exc_info=True,
                )
        return True

    # ------------------------------------------------------------------
    # Swapping the song of a running round (Issue #3261)
    # ------------------------------------------------------------------

    async def skip_song(self) -> str | None:
        """Replace the running round's song with an unplayed one. Issue #3261.

        The third answer on the host's "End round N" card, next to scoring and
        voiding: the speaker played the wrong track, a live cut or a karaoke
        version, and the round should simply run again with a different song.

        * **Same round number.** The round is rolled back and started again
          through :meth:`start_round`, so the new song gets a fresh timer, a
          fresh challenge and the usual round-start announcements, and every
          screen shows it the way it shows a round after ``next_round``.
        * **No penalty.** Guesses already handed in are cleared with
          ``reset_round()``, which leaves score, streak and the #1666 shield
          alone. Nobody is scored, so nobody misses and nobody is eliminated.
        * **From the same pool.** The replacement is the next unplayed song of
          the game's playlist. The skipped one stays marked as played.

        The skipped track is logged at info level with its URI, so a playlist
        check can find it. How often a round may be swapped is not limited.

        Returns:
            ``None`` when the song was swapped, else one of the
            ``SKIP_SONG_*`` refusals.

        """
        if (
            self.phase != GamePhase.PLAYING
            or self._song_swap_pending
            or self._replacement_loading()
        ):
            return SKIP_SONG_NOT_PLAYING
        if self._songs_left_for_swap() < 1:
            return SKIP_SONG_NO_SONGS

        self._song_swap_pending = True
        try:
            async with self._score_lock:
                # The timer may have scored the round while the host read the
                # card.
                if self.phase != GamePhase.PLAYING:
                    return SKIP_SONG_NOT_PLAYING
                song = self.current_song or {}
                _LOGGER.info(
                    "Round %d: host skipped the song %s — %s (%s) (#3261)",
                    self.round,
                    song.get("artist", "?"),
                    song.get("title", "?"),
                    song.get("_resolved_uri") or song.get("uri") or "no uri",
                )
                self._round_manager._cancel_sample_timer()
                # Cancels the round and intro timers, takes the round number
                # back and drops the deadline, so nothing ends the round while
                # the new song starts.
                self._round_manager.abort_intro_round()
                for player in self.players.values():
                    player.reset_round()
            returned = list(self._returned_this_round)
            # #2586: same round, same settings; the room still gets its notice.
            settings_notice = self.round_settings_notice
            # #3321: the swapped-out song stays marked played, so the pool is
            # one song short of the rounds it has to fill. A capped game holds
            # the songs the cap left out in reserve (#2547); one of them makes
            # up for the swap, so the game keeps its length.
            manager = self._playlist_manager
            refilled = manager is not None and bool(
                manager.release_reserved_songs(1, reason="Song swap", next_up=True)
            )
            # The wrong song must not keep playing while the next one loads.
            try:
                await self.stop_media()
            except Exception as err:  # noqa: BLE001 — must not block the swap
                _LOGGER.warning("Stop before song swap failed: %s (#3261)", err)
            started = await self.start_round()
        finally:
            self._song_swap_pending = False

        self.round_settings_notice = settings_notice
        # A guest let back at this round's start is still back.
        self._returned_this_round = returned + [
            name for name in self._returned_this_round if name not in returned
        ]
        # #3321: a swap replaces the song inside the same round, so it does not
        # touch ``total_rounds``. The reserve song released above keeps the pool
        # whole. Only a game with no reserve left (no round cap, or a playlist
        # no larger than the cap) really ends a round earlier; there the #3279
        # accounting still has to say so, or the last reveal reads "9 of 10".
        if not refilled:
            self._shrink_total_rounds_to_pool()
        return None if started else SKIP_SONG_FAILED

    def _songs_left_for_swap(self) -> int:
        """Unplayed songs a swap can draw on, the round cap's reserve included."""
        manager = self._playlist_manager
        if manager is None:
            return 0
        return manager.get_remaining_count() + manager.reserve_count()

    # ------------------------------------------------------------------
    # Sudden Death mode (Issue #827)
    # ------------------------------------------------------------------

    def non_eliminated_players(self) -> list[PlayerSession]:
        """Spieler, die gerade mitspielen. Issue #827.

        #2578: prueft ``out_of_play`` statt ``eliminated``, damit ein Zuschauer
        im Finale-Stechen genauso ausgenommen ist — er soll weder als
        Sudden-Death-Kandidat gelten noch einen Comeback-Token bekommen. Der
        Unterschied zwischen beiden Zustaenden zaehlt fuer die **Anzeige**, nicht
        fuer die Frage, wer diese Runde mitspielt.
        """
        return [p for p in self.players.values() if not p.out_of_play]

    def _title_artist_scoring_deferred(self) -> bool:
        """Whether this round's scoring is deferred past the vote window (#1180).

        In title/artist mode with vote-eligible near-misses, per-player scoring
        depends on the final near-miss resolution, which only happens after the
        REVEAL vote window closes — so ``_score_round`` skips the main scoring
        loop and ``_finalize_title_artist_window`` runs the single post-resolve
        pass instead. Single source of truth for that predicate so the scoring
        pass (``_score_round``) and the Sudden Death elimination gate
        (``_end_round_unlocked``, #1747) can never disagree on whether scores are
        final yet.
        """
        return self.title_artist_mode and self.has_near_misses()

    @staticmethod
    def _sudden_death_round_delta(player: PlayerSession) -> int:
        """Full leaderboard delta a player earned this round (#1751).

        The Sudden Death elimination metric. Bare ``round_score`` is only the
        accuracy×speed×bet component; the round gain the TV actually shows also
        includes the streak, artist, movie and intro bonuses — exactly the sum
        ``score_player_round`` adds to ``player.score``. Comparing that same sum
        here keeps the OUT call consistent with the visible leaderboard delta: a
        player who scored 0 on the year but won the movie quiz is no longer cut
        ahead of a survivor whose leaderboard actually moved less.
        """
        return player.round_total

    @staticmethod
    def _sudden_death_order_key(
        player: PlayerSession,
    ) -> tuple[tuple[bool, int], int, tuple[bool, float]]:
        """Rank a player from *least* to *most* eliminable (#1750).

        Used with ``max()`` to pick the loser among the players tied for the
        lowest round delta. Closest-Wins zeros every non-closest submitter's
        round_score, so from round 2 the tie for last is essentially everyone
        but the closest — breaking it purely by submission speed would eliminate
        an accurate-but-deliberate player ahead of a wildly-wrong instant
        tapper. Mirroring #1721 (accuracy survives Closest-Wins voiding),
        accuracy decides first. Higher tuple = more eliminable:

          1. accuracy — a non-submitter (``years_off`` is None) is least
             accurate; otherwise a larger ``years_off`` is worse. (``years_off``
             is None for everyone in title/artist mode too, so this key ties out
             there and the next one decides.)
          2. base_score — the mode-agnostic accuracy signal (year accuracy score
             or title+artist points); lower is worse, so negate for ``max``.
          3. submission speed — a non-submitter is slowest of all, then the
             latest ``submission_time`` loses.
        """
        return (
            (player.years_off is None, player.years_off or 0),
            -player.base_score,
            (player.submission_time is None, player.submission_time or 0.0),
        )

    def _sudden_death_candidates(self) -> list[PlayerSession]:
        """Players this round's elimination may pick from (empty = nobody goes).

        Extracted from :meth:`_apply_sudden_death_elimination` for #2646 so the
        "who would go out if I ended the round now" preview asks the same
        question the elimination itself asks, instead of a second copy of the
        rules that can drift away from it.

        Empty when Sudden Death is off, in round 1 (never eliminates), with one
        survivor left (the auto-end guard in ``start_round`` carries that game to
        END instead), or when every survivor is a mid-round joiner still inside
        their #1752 grace round.
        """
        if not self.sudden_death_mode or self.round < 2:
            return []
        survivors = self.non_eliminated_players()
        if len(survivors) <= 1:
            return []
        # #1752: a mid-round joiner never played the round they joined (missed →
        # round_score 0, submission_time None), which would make them prime
        # elimination fodder in a round they never saw. Grant one grace round by
        # excluding them from this round's candidate pool.
        return [p for p in survivors if p.joined_round != self.round]

    def _predicted_elimination(self) -> str | None:
        """Who Sudden Death would cut if the round ended right now (#2646).

        Answerable **without running the scoring pass** in exactly the case the
        issue is about — a round ended while somebody has not answered — because
        of two properties of the real selection:

        1. Every round delta is >= 0 (a lost bet zeroes the score, it never goes
           negative), and a non-submitter's delta is exactly 0. So as soon as one
           candidate has not submitted, the minimum is 0 and every non-submitter
           is in ``tied_for_last``.
        2. ``_sudden_death_order_key`` ranks a non-submitter strictly above any
           submitter — no ``years_off``, no ``base_score``, no
           ``submission_time`` — and ``max`` therefore never reaches past them.
           All non-submitters tie on the whole key, so ``max`` keeps the first,
           which is what this returns.

        When everybody has answered the answer really does depend on the scoring
        pass, so this returns ``None`` and the host's card falls back to naming
        the consequence without naming the player.
        """
        for player in self._sudden_death_candidates():
            if not player.submitted:
                return player.name
        return None

    def preview_round_end(self) -> dict[str, Any]:
        """What scoring this round right now would cost (#2646).

        The numbers behind the host's "End round N" card. Every figure is about
        the players who have **not** answered — they are the ones a premature
        round end punishes, and their fate is decided before the scoring pass
        runs, so this needs no dry run of it.
        """
        active = [p for p in self.players.values() if not p.out_of_play]
        missing = [p for p in active if not p.submitted]
        return {
            "round": self.round,
            "player_count": len(active),
            "submitted_count": len(active) - len(missing),
            # Non-submitters score nothing and are marked as having missed.
            "counting_wrong": len(missing),
            # #1666: a held shield absorbs the miss, so that streak survives.
            "streaks_breaking": sum(
                1 for p in missing if p.streak > 0 and not p.streak_shield
            ),
            # None = "we cannot name them without scoring"; the card then says
            # what happens without saying to whom.
            "eliminated": self._predicted_elimination(),
            "elimination_possible": bool(self._sudden_death_candidates()),
            # #3261: "Play a different song" needs an unplayed song; at 0 the
            # card shows the choice disabled with the reason.
            "songs_left": self._songs_left_for_swap(),
        }

    def _apply_sudden_death_elimination(self) -> list[str]:
        """Eliminate the lowest round-delta survivor. Issue #827.

        Runs after scoring, from round 2 onward (round 1 never eliminates).
        Among the eligible survivors, the player with the lowest *round delta*
        (this round's full leaderboard gain, not cumulative — #1751) is
        eliminated. A tie for last is broken by accuracy first, then submission
        speed (#1750): the least-accurate / slowest submitter is out, and a
        non-submitter counts as slowest of all. Mid-round joiners get one grace
        round (#1752) — they are excluded from the candidate pool for the round
        they joined. Returns the names eliminated this round (empty when nothing
        happens).

        Caller holds ``_score_lock`` (invoked from ``_end_round_unlocked`` for
        the normal path, or ``_finalize_title_artist_window`` for the deferred
        title/artist near-miss path — #1747).
        """
        candidates = self._sudden_death_candidates()
        if not candidates:
            return []

        # #1751: compare the full round delta, not bare round_score.
        min_delta = min(self._sudden_death_round_delta(p) for p in candidates)
        tied_for_last = [
            p for p in candidates if self._sudden_death_round_delta(p) == min_delta
        ]

        # #1750: among the players tied for last, break by accuracy first, then
        # submission speed (a non-submitter counts as slowest of all).
        loser = max(tied_for_last, key=self._sudden_death_order_key)
        loser.eliminated = True
        loser.eliminated_round = self.round
        _LOGGER.info(
            "Sudden Death: eliminated %s in round %d (round delta %d)",
            loser.name,
            self.round,
            self._sudden_death_round_delta(loser),
        )
        return [loser.name]

    # ------------------------------------------------------------------
    # Comeback Token (Issue #1724)
    # ------------------------------------------------------------------

    @staticmethod
    def _halfway_round(total_rounds: int) -> int:
        """Round number after which comeback tokens are granted (#1724).

        The midpoint round: ``ceil(total_rounds / 2)``. For an even game
        (10 rounds) that is round 5 — half the game still remains. For an odd
        game (9 rounds) that is round 5, the true middle round, leaving rounds
        6-9 to spend the token. Always strictly less than ``total_rounds`` for
        ``total_rounds >= 2``, so trailing players get at least one round of
        runway; a 1-round game has no meaningful halfway and never grants.
        """
        return (total_rounds + 1) // 2

    def _maybe_grant_comeback_tokens(self) -> list[str]:
        """Grant a one-time catch-up steal to the trailing third (#1724).

        Fires exactly once per game — right after the halfway round's scores
        are final (see :meth:`_halfway_round`). Rubber-banding: the Steal
        power-up normally unlocks at a 3-streak, i.e. it is handed to players
        already winning, while its effect helps strugglers. The Comeback Token
        instead hands a steal to the players who are behind.

        Bottom third: the ``floor(n / 3)`` lowest-ranked of the still-active
        (non-eliminated) players, ranked by cumulative score descending with
        name as a stable tiebreak — the same ordering the leaderboard renders,
        so the cut-line is consistent and deterministic. A player already
        holding or having spent a steal is skipped (``unlock_steal`` returns
        False), and each player is granted at most once per game via the
        ``comeback_token_granted`` flag — even if they stay in the bottom third
        (defensive: the trigger already fires only once).

        No-op — normal behavior byte-for-byte unchanged — when the setting is
        off, it is not the halfway round, the game is too short to have a
        meaningful halfway (``total_rounds < 2``), or the active pool is too
        small for a non-empty bottom third (``n < 3``).

        Returns the names granted a token this call (empty when nothing
        happens). Caller holds ``_score_lock`` (same contract as
        :meth:`_apply_sudden_death_elimination`).
        """
        # #2721: cleared first, on every call. The grant is a one-round event
        # and this method runs at the end of every round — a value left over
        # from the halfway round would make the reveal replay the halftime
        # moment in rounds 6, 7, 8 and so on.
        self.comeback_granted_this_round = []

        if not self.comeback_token_enabled:
            return []
        if self.total_rounds < 2:
            return []
        if self.round != self._halfway_round(self.total_rounds):
            return []

        # Rank the still-active players; eliminated players (Sudden Death) are
        # out of the game and cannot use a steal, so they never count toward or
        # receive a token.
        active = self.non_eliminated_players()
        third = len(active) // 3
        if third <= 0:
            return []

        ranked = sorted(active, key=lambda p: (-p.score, p.name))
        bottom = ranked[-third:]

        granted: list[str] = []
        for player in bottom:
            if player.comeback_token_granted:
                continue
            # unlock_steal skips players who already have / have used a steal,
            # so a bottom-third player who earned a steal via streak keeps it
            # and is not double-counted.
            if player.unlock_steal():
                player.comeback_token_granted = True
                granted.append(player.name)

        # #2721: the grant is an *event*, and until now it left no trace in
        # the payload — the clients only ever saw the resulting steal, which
        # looks exactly like a streak unlock. Recording the names here is what
        # lets the reveal say why the token appeared, on the phone and on the
        # TV. Set unconditionally so a later round clears the previous value.
        self.comeback_granted_this_round = list(granted)

        if granted:
            _LOGGER.info(
                "Comeback Token: granted a catch-up steal to %s after round %d "
                "(halfway of %d)",
                ", ".join(granted),
                self.round,
                self.total_rounds,
            )
        return granted

    def set_sudden_death(self, enabled: bool) -> bool:
        """Toggle Sudden Death mid-game from the reveal screen. Issue #827.

        Returns the new state. Turning it ON arms eliminations starting next
        round; the current round's results stand. Turning it OFF stops further
        cuts but already-eliminated players stay out.
        """
        self.sudden_death_mode = bool(enabled)
        _LOGGER.info(
            "Sudden Death mode set to %s (live toggle)", self.sudden_death_mode
        )
        return self.sudden_death_mode

    def set_round_settings(
        self, *, timer: int | None = None, difficulty: str | None = None
    ) -> None:
        """Remember the host's timer/difficulty for the next round. Issue #2586.

        Parked instead of written to ``round_duration`` / ``difficulty``: both
        still describe the round on screen. A title/artist round is scored at
        the end of its vote window, *during* REVEAL, and reads both values then
        (speed bonus, bands), so writing them now would rescore the revealed
        round with the new settings. :meth:`apply_pending_round_settings` moves
        them over when the next round is committed.
        """
        if timer is not None:
            self._pending_round_settings["round_duration"] = timer
        if difficulty is not None:
            self._pending_round_settings["difficulty"] = difficulty

    def next_round_settings(self) -> dict[str, Any] | None:
        """What the next round will run with; None when there is no next round."""
        if self.last_round:
            return None
        return {
            # #4299: 0 is the "♪ Song" timer.
            "round_duration": int(
                self._pending_round_settings.get(
                    "round_duration", self.visible_round_duration
                )
            ),
            "difficulty": self._pending_round_settings.get(
                "difficulty", self.difficulty
            ),
        }

    def apply_pending_round_settings(self) -> None:
        """Move the parked settings onto the round being committed (#2586).

        Compares against the running values here rather than at tap time, so a
        host who goes 45 -> 30 -> 45 on one reveal changed nothing and the room
        is told nothing. A real change names only what changed; a round without
        one clears the previous notice, which is what makes it last one round.
        """
        pending = self._pending_round_settings
        self._pending_round_settings = {}
        notice: dict[str, Any] = {}
        timer = pending.get("round_duration")
        if timer is not None:
            # #4291: store the pick even when a browser target's cap hides it,
            # and announce it only when the running timer actually changes.
            # #4299: compared as the screens show it, so 0 ("♪ Song") counts.
            running = self.visible_round_duration
            self.round_duration = timer
            if self.visible_round_duration != running:
                notice["round_duration"] = self.visible_round_duration
        difficulty = pending.get("difficulty")
        if difficulty is not None and difficulty != self.difficulty:
            self.difficulty = difficulty
            scoring = DIFFICULTY_SCORING[difficulty]
            notice["difficulty"] = difficulty
            notice["close_points"] = scoring["close_points"]
            notice["close_range"] = scoring["close_range"]
        self.round_settings_notice = notice or None

    # ------------------------------------------------------------------
    # Finale sudden-death tiebreaker (Issue #1725)
    # ------------------------------------------------------------------

    def _release_playoff_song(self) -> bool:
        """Free one capped-out song so a playoff can be played (#2547).

        With a round cap the playable pool is sampled down to exactly
        ``max_rounds`` (#1475), so a game that runs to its last round ends with
        ``songs_remaining == 0`` by construction. The tiebreaker guard below
        then declined every tie at the end of a normal game — the one situation
        it was written for. The songs the cap dropped are kept in reserve and
        released one per playoff round, so the cap still governs normal play.

        Returns ``True`` when a song was released and the playoff may proceed.
        """
        manager = getattr(self, "_playlist_manager", None)
        release = getattr(manager, "reserve_songs_for_playoff", None)
        if not callable(release):
            return False
        return release(1) > 0

    def _release_finale_playoff(self) -> None:
        """Take back a playoff round that never started (#4194).

        Nobody stays a spectator, and the attempt does not count against
        ``FINALE_PLAYOFF_MAX_ROUNDS``.
        """
        for player in self.players.values():
            player.playoff_spectator = False
        self._finale_playoff_rounds = max(0, self._finale_playoff_rounds - 1)
        self._finale_playoff_active = False

    async def _settle_failed_playoff_start(self) -> None:
        """Resolve a playoff whose deferred intro song could not start (#4194).

        A pause on REVEAL is retried by the host's Next after resuming. With no
        song left the game is over: run the ceremony, the winners share.
        """
        if not self._finale_playoff_active:
            return
        if self.phase == GamePhase.PAUSED and self._previous_phase == GamePhase.REVEAL:
            self._release_finale_playoff()
        elif self.phase == GamePhase.END:
            self._release_finale_playoff()
            if self._on_game_end is not None:
                await self._on_game_end()
            else:
                await self.advance_to_end()

    async def maybe_start_finale_playoff(self) -> bool:
        """Arm + start a finale tiebreaker playoff round, if one is warranted.

        Called at the game-end decision point (the ``finalize_and_end`` WS
        chokepoint) BEFORE stats are finalized. When the game is about to end on
        a **tie for first** while **unplayed songs remain** and the host opted
        in (``finale_tiebreaker_enabled``), rather than declaring a shared winner
        this eliminates every non-tied player (reusing the #1472 ``eliminated``
        flag / :meth:`non_eliminated_players`) and starts one more round among
        ONLY the tied leaders. The tied players' scores then diverge and the next
        end-check resolves to a single winner.

        Returns ``True`` when a playoff round was started, or when its start
        paused the game on a speaker error (#4194; Next after resuming retries).
        Either way the caller re-broadcasts instead of finalizing. Returns
        ``False`` — keeping today's shared-winner behavior — in every other case:

        * the setting is off,
        * we are not at a genuine round boundary (only fires from REVEAL, where
          the just-played round's scores are final),
        * there is no tie for first (a single clear winner),
        * ``0`` unplayed songs remain (a naturally-completed playlist → shared
          winner, exactly the issue's fallback), or
        * the ``FINALE_PLAYOFF_MAX_ROUNDS`` recursion cap is hit (a stubborn tie
          falls back to a shared winner instead of looping forever).

        Interacts cleanly with Sudden Death: :meth:`compute_winners` already
        ranks survivors-first when Sudden Death has cut anyone, so the playoff
        runs among the tied *survivors*; during the playoff round the normal
        per-round Sudden-Death cut (if enabled) still applies and simply helps
        break the tie faster.
        """
        if not self.finale_tiebreaker_enabled:
            return False
        # Only from REVEAL: the round that just ended has final scores, so a tie
        # detected now is real. Force-ending from PLAYING (a round mid-flight)
        # or re-entering from END is deliberately not a playoff trigger.
        if self.phase != GamePhase.REVEAL:
            return False
        if self._finale_playoff_rounds >= FINALE_PLAYOFF_MAX_ROUNDS:
            _LOGGER.info(
                "Finale tiebreaker: playoff cap (%d) reached — shared winner stands",
                FINALE_PLAYOFF_MAX_ROUNDS,
            )
            return False
        if self.songs_remaining < 1 and not self._release_playoff_song():
            return False
        winners, _top = self.compute_winners()
        if len(winners) <= 1:
            return False

        # Arm the playoff: freeze everyone who is NOT tied for first out of the
        # round, so scoring skips them.
        #
        # #2578: das lief bis hierher ueber dasselbe `eliminated`, das Sudden
        # Death benutzt — bequem fuer den Scoring-Skip, falsch fuer alles andere.
        # Bei acht Spielern und zwei im Stechen zeigte der Fernseher **sechs
        # Totenkoepfe**, obwohl niemand ausgeschieden war; das Leaderboard
        # sortierte sie unter die Schnittlinie, und `_superlative_last_one_standing`
        # zaehlte sie als Ausgeschiedene, sodass der Sieger „Last One Standing"
        # mit der falschen Zahl bekam.
        #
        # `playoff_spectator` traegt jetzt die Bedeutung „zaehlt diese Runde
        # nicht", `eliminated` bleibt „ist raus". Wer schon vor dem Stechen
        # ausgeschieden war, behaelt `eliminated` — beide Zustaende koennen
        # gleichzeitig gelten.
        winner_names = {w.name for w in winners}
        for player in self.players.values():
            if player.name not in winner_names:
                player.playoff_spectator = True
        self._finale_playoff_rounds += 1
        self._finale_playoff_active = True
        _LOGGER.info(
            "Finale tiebreaker: %d-way tie for first (%s) with songs remaining — "
            "starting playoff round %d (of max %d)",
            len(winners),
            ", ".join(sorted(winner_names)),
            self._finale_playoff_rounds,
            FINALE_PLAYOFF_MAX_ROUNDS,
        )
        started = await self.start_round()
        if not started:
            # #4194: a speaker error pauses the game; it must not be ended
            # over that pause. Anything else (pool exhausted) is finalized by
            # the caller as a shared win.
            self._release_finale_playoff()
            return self.phase == GamePhase.PAUSED

        # #2734: speak it, but only now. The announcement waited a whole issue
        # for this line to be trustworthy — announcing a playoff that then does
        # not start is worse than the silence it replaces, and this is the one
        # branch where that could still happen.
        await self.announce_finale_playoff(sorted(winner_names))
        return True

    def _schedule_reveal_advance(self) -> None:
        """Schedule the REVEAL vote window or auto-advance task (#1272).

        Sync; caller holds _score_lock. Cancels any prior auto-advance, then
        either opens the title/artist vote window (which owns the dwell) or
        schedules the song-end auto-advance / idle-halt task.
        """
        # #1012: schedule the unattended REVEAL auto-advance — always on
        # (timer 0 = advance at song-end). start_round itself ends the
        # game when songs are exhausted, so this also carries the final
        # round's REVEAL through to END.
        #
        # Exception: a round where nobody submitted a guess means the party
        # is idle — let the song finish, stop playback, and hold on REVEAL
        # instead of burning through the playlist unattended. The host's
        # manual "Next round" still resumes the game.
        self._cancel_auto_advance()
        # #1180 Phase 4: in title/artist mode the conditional vote window owns
        # the REVEAL dwell. It opens the 30s window when there are near-misses
        # (the window task also scores + rebroadcasts on expiry), or resolves
        # immediately and falls through to the normal auto-advance when there
        # are none. When the window is open it already owns _auto_advance_task,
        # so skip the song-end auto-advance scheduling entirely.
        # Race mode has no near-miss Crowd Court — the answer was raced live, so
        # there is nothing to vote on. Skip straight to the auto-advance.
        if self.title_artist_mode and not self.title_artist_race_mode:
            self._schedule_title_artist_vote_window()
        if not self._title_artist_voting_open:
            self._schedule_song_end_auto_advance()

    def round_had_engagement(self) -> bool:
        """Whether anyone actually played this round (drives idle-halt).

        Normally "did the party engage?" is "did anyone submit a guess?".
        Race mode never marks players ``submitted`` (unlimited attempts), so
        engagement is read off the live guess feed instead — otherwise a
        fully-raced round would wrongly look idle. Single source of truth for
        both the idle-halt auto-advance branch and the ``idle_halt`` state flag
        surfaced to the REVEAL screen.
        """
        if self.title_artist_race_mode and self.title_artist_challenge:
            return bool(self.title_artist_challenge.feed)
        return any(p.submitted for p in self.players.values())

    def _schedule_song_end_auto_advance(self) -> None:
        """Spawn the song-end auto-advance / idle-halt task (#1012).

        The non-vote-window tail of :meth:`_schedule_reveal_advance`: if anyone
        engaged this round, arm the song-end auto-advance; otherwise the party is
        idle, so arm the idle-halt (let the song finish, stop, hold on REVEAL).
        Assumes the caller already cancelled any prior task and that no vote
        window owns the ``_auto_advance_task`` slot. Reused by
        ``resume_game`` (#1371) to re-arm a REVEAL that was paused mid-dwell.
        """
        if self.round_had_engagement():
            self._auto_advance_task = asyncio.create_task(
                self._reveal_auto_advance(self.reveal_auto_advance)
            )
        else:
            _LOGGER.info(
                "Round %d ended with zero guesses — holding after song-end",
                self.round,
            )
            self._auto_advance_task = asyncio.create_task(self._reveal_idle_halt())

    # ------------------------------------------------------------------
    # REVEAL transition (_transition_to_reveal / _apply_reveal_lights), the
    # round-timer task (_timer_countdown / cancel_timer), the intro-splash /
    # deadline delegations (confirm_intro_splash / is_deadline_passed) and the
    # terminal advance_to_end live in RevealTransitionMixin (Issue #1271
    # extraction). See game/state_reveal_transition.py.
    # ------------------------------------------------------------------

    def calculate_round_analytics(self) -> RoundAnalytics:
        """Calculate round analytics (Story 13.3). Delegates to ScoringService (#139)."""
        correct_year = self.current_song.get("year") if self.current_song else None
        return ScoringService.calculate_round_analytics(
            list(self.players.values()),
            correct_year,
            self.round_start_time,
        )

    @staticmethod
    def _get_decade_label(year: int) -> str:
        """Get decade label for a year (e.g., 1985 -> '1980s')."""
        return _get_decade_label(year)

    def calculate_superlatives(self) -> list[dict[str, Any]]:
        """Calculate fun awards (Story 15.2). Delegates to ScoringService (#139)."""
        return ScoringService.calculate_superlatives(
            list(self.players.values()),
            rounds_played=self.round,
            movie_quiz_enabled=self.movie_quiz_enabled,
            intro_mode_enabled=self.intro_mode_enabled,
            title_artist_mode_enabled=self.title_artist_mode,
            sudden_death_mode_enabled=self.sudden_death_mode,
        )
