"""Game-action HTTP views for Beatify (start, end, pause, rematch, gameplay)."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import json
import logging
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.helpers import entity_registry as er

from custom_components.beatify.library.config import (
    SOURCE_PLAYLIST,
    TA_MIN_YEAR_CONFIDENCE,
    parse_library_config,
    parse_library_source,
)
from custom_components.beatify.server.setup_state import (
    async_clear_game_output_settings,
    async_load_game_output_settings,
    async_load_library_settings,
    async_save_game_output_settings,
)
from custom_components.beatify.game.start_gameplay import (
    REFUSE_ALREADY_STARTED,
    begin_gameplay,
    refusal_to_start,
    start_epoch,
    start_failure,
    start_superseded,
)
from custom_components.beatify.const import (
    DEFAULT_ROUND_DURATION,
    DIFFICULTY_DEFAULT,
    DOMAIN,
    ERR_GAME_ALREADY_STARTED,
    ERR_INTERNAL,
    ERR_MEDIA_PLAYER_UNAVAILABLE,
    ERR_NO_PLAYABLE_SONGS,
    ERR_NO_PLAYLISTS_SELECTED,
    MAX_REMATCH_PLAYLISTS,
    MIN_PLAYERS,
    PROVIDER_DEFAULT,
    PROVIDER_MA_LIBRARY,
    SAMPLE_DURATION_OPTIONS,
)
from custom_components.beatify.game.config import (
    GameOptions,
    OptionValidationError,
    VALID_DIFFICULTIES,
    normalize_reveal_auto_advance,
    validate_provider,
)
from custom_components.beatify.game.playlist import (
    MIN_ROUNDS,
    async_load_songs_from_paths,
)
from custom_components.beatify.game.serializers import _party_lights_state
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.game.state_setup import NoPlayableSongsError
from custom_components.beatify.providers import (
    PLATFORM_BROWSER,
    get_provider,
)
from custom_components.beatify.server.ws_handlers._helpers import finalize_and_end
from custom_components.beatify.server.base import (
    BeatifyAdminView,
    RateLimitMixin,
    _json_error,
)
from custom_components.beatify.server.companion_auth import is_authorized_http
from custom_components.beatify.server.serializers import (
    build_state_message,
)
from custom_components.beatify.server.setup_state import clear_setup
from custom_components.beatify.services.browser_player import is_browser_target
from custom_components.beatify.services.game_history import async_refresh_last_game
from custom_components.beatify.services.media_player import (
    async_get_native_twin_remap,
    get_platform_capabilities,
    resolve_entity_platform,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


def _validate_provider(provider: str) -> str:
    """Coerce unknown providers to PROVIDER_DEFAULT."""
    return validate_provider(provider)


def _option_error_response(err: OptionValidationError) -> web.Response:
    """Convert a :class:`OptionValidationError` to the standard 400 response."""
    return _json_error(
        err.message,
        400,
        code="INVALID_REQUEST",
        message_key=err.message_key,
        details=err.details or None,
    )


def _validate_sample_duration(
    raw: Any, round_duration: float
) -> tuple[int, web.Response | None]:
    """Check a ``sample_duration`` against the allowed steps and the round (#3152).

    Returns ``(seconds, None)`` with 0 for "the whole round", or
    ``(0, error response)``. A sample has to be one of
    ``SAMPLE_DURATION_OPTIONS`` and strictly shorter than the answer time: a
    song that plays as long as the round is the whole round, and the wizard
    never offers it.
    """
    if raw is None or raw == 0:
        return 0, None
    if isinstance(raw, bool) or not isinstance(raw, int | float | str):
        seconds = None
    elif isinstance(raw, float) and not raw.is_integer():
        seconds = None
    else:
        try:
            seconds = int(raw)
        except (ValueError, TypeError):
            seconds = None
    if seconds is None or seconds not in SAMPLE_DURATION_OPTIONS:
        return 0, _json_error(
            "Song sample length must be one of "
            f"{', '.join(str(s) for s in SAMPLE_DURATION_OPTIONS)} seconds",
            400,
            code="INVALID_REQUEST",
            message_key="SAMPLE_DURATION_INVALID",
            details={"options": ", ".join(str(s) for s in SAMPLE_DURATION_OPTIONS)},
        )
    if seconds >= round_duration:
        return 0, _json_error(
            "Song sample length must be shorter than the round duration",
            400,
            code="INVALID_REQUEST",
            message_key="SAMPLE_DURATION_TOO_LONG",
            details={"sample": seconds, "round": int(round_duration)},
        )
    return seconds, None


class StartGameView(RateLimitMixin, HomeAssistantView):
    """Handle start game requests."""

    url = "/beatify/api/start-game"
    name = "beatify:api:start-game"
    requires_auth = False  # auth handled in-handler so Companion path works (#1131)

    RATE_LIMIT_REQUESTS = 5
    RATE_LIMIT_WINDOW = 60  # seconds

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize view."""
        self.hass = hass
        self._init_rate_limits()

    async def post(self, request: web.Request) -> web.Response:
        """Start a new game."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        client_ip = request.remote or "unknown"
        if not self._check_rate_limit(client_ip):
            return _json_error("Too many requests", 429, code="RATE_LIMITED")

        return await self.async_start_game(
            request.json, functools.partial(self._get_base_url, request)
        )

    async def async_start_game(
        self,
        read_body: Callable[[], Awaitable[dict[str, Any]]],
        get_base_url: Callable[[], str],
    ) -> web.Response:
        """The one start path, for the admin page and ``beatify.start_game``.

        The caller has already authorised the request. ``read_body`` is only
        awaited once the existing-game guard has passed.

        #4111: one start at a time. The guard runs before several awaits, so a
        double tap on an NFC tag (or a tap while the admin page is starting)
        would otherwise pass it twice and replace the first lobby.
        """
        data = self.hass.data.get(DOMAIN, {})
        lock = data.setdefault("start_game_lock", asyncio.Lock())
        async with lock:
            return await self._async_start_game(data, read_body, get_base_url)

    async def _async_start_game(
        self,
        data: dict[str, Any],
        read_body: Callable[[], Awaitable[dict[str, Any]]],
        get_base_url: Callable[[], str],
    ) -> web.Response:
        """Guard, validate and create the game (under the start lock)."""
        game_state = data.get("game")

        # #2675: there is exactly one composition root, and it is
        # ``async_setup_entry``. It builds the GameState, calls ``set_hass``,
        # attaches the stats service and registers four callbacks that only the
        # setup path holds references to. This view used to carry a second,
        # partial copy of that wiring for the case where the domain key is
        # missing — a branch ``async_setup_entry`` makes unreachable, and one
        # that had already drifted: it never called ``set_hass``, so the game it
        # built started fine and then failed at the first song. A second
        # construction path is not defence, it is a copy that goes stale
        # unnoticed. If the key is missing, the config entry is not set up; say
        # so here rather than hand the host a game that cannot play music.
        if game_state is None:
            return _json_error(
                "Beatify is not set up — reload the integration",
                500,
                code=ERR_INTERNAL,
                message_key="NOT_SET_UP",
            )

        # Check for existing game
        if game_state.game_id:
            if game_state.phase == GamePhase.END:
                # Game is already finished -- auto-clean state so a new game can start
                # without requiring the user to explicitly dismiss the end screen (#206)
                await game_state.end_game()
            elif game_state.phase == GamePhase.LOBBY:
                # #935: a LOBBY game already exists — the caller should begin
                # gameplay, not create another. A distinct code lets the client
                # recover by routing to start-gameplay instead of dead-ending
                # the host on "End current game first" for a game that is
                # sitting right there in the lobby.
                return _json_error(
                    "A game is already in the lobby — start gameplay instead",
                    409,
                    code="GAME_IN_LOBBY",
                )
            else:
                return _json_error(
                    "End current game first", 409, code=ERR_GAME_ALREADY_STARTED
                )

        try:
            body = await read_body()
        except (ValueError, UnicodeDecodeError):
            return _json_error("Invalid JSON", 400, code="INVALID_REQUEST")

        playlist_paths = body.get("playlists", [])
        media_player = body.get("media_player")
        language = body.get("language", "en")
        round_duration = body.get("round_duration")  # Story 13.1
        difficulty = body.get("difficulty", DIFFICULTY_DEFAULT)  # Story 14.1
        provider = body.get("provider", PROVIDER_DEFAULT)  # Story 17.2
        artist_challenge_enabled = body.get(
            "artist_challenge_enabled", True
        )  # Story 20.7
        artist_penalty_enabled = bool(body.get("artist_penalty_enabled", False))
        movie_quiz_enabled = body.get("movie_quiz_enabled", True)  # Issue #28
        intro_mode_enabled = body.get("intro_mode_enabled", False)  # Issue #23
        closest_wins_mode = body.get("closest_wins_mode", False)  # Issue #442
        sudden_death_mode = bool(body.get("sudden_death_mode", False))  # Issue #827
        title_artist_mode = body.get("title_artist_mode", False)  # #1180
        # #3557: Race variant of Title & Artist (live, first-correct-wins). It
        # implies Title & Artist, so the song filter below and the challenge
        # setup both see the base mode switched on.
        title_artist_race_mode = body.get("title_artist_race_mode", False) is True
        title_artist_mode = bool(title_artist_mode) or title_artist_race_mode
        title_only_mode = body.get("title_only_mode", False) is True  # #4293
        # #4325: tiles and the live race exclude each other; the race wins.
        title_artist_choice_mode = (
            body.get("title_artist_choice_mode", False) is True
            and not title_artist_race_mode
        )
        rampup_order_enabled = bool(
            body.get("rampup_order_enabled", False)
        )  # Issue #1726
        # #1475: 0 or missing means "play every song" — the historic behaviour.
        # Negative or unparseable values fall back to 0 instead of raising: a
        # malformed payload must not block a party. The ten-round floor is
        # applied by PlaylistManager, not here.
        try:
            max_rounds = max(0, int(body.get("max_rounds", 0) or 0))
        except (TypeError, ValueError):
            max_rounds = 0
        finale_double_enabled = bool(
            body.get("finale_double_enabled", False)
        )  # Issue #1725
        finale_tiebreaker_enabled = bool(
            body.get("finale_tiebreaker_enabled", False)
        )  # Issue #1725
        comeback_token_enabled = bool(
            body.get("comeback_token_enabled", False)
        )  # Issue #1724
        difficulty_bet_scaling_enabled = bool(
            body.get("difficulty_bet_scaling_enabled", False)
        )  # Issue #1727
        sabotage_enabled = bool(body.get("sabotage_enabled", False))  # Issue #1665
        # #3881: only meaningful with sabotage on; stored as sent otherwise so a
        # host who flips sabotage off and on again keeps the choice.
        sabotage_refill_enabled = bool(body.get("sabotage_refill_enabled", False))
        reveal_auto_advance = body.get("reveal_auto_advance", 0)  # #1012
        party_lights_config = body.get("party_lights")  # Issue #331
        tts_config = body.get("tts")  # Issue #447

        reveal_auto_advance = normalize_reveal_auto_advance(reveal_auto_advance)

        # Validate difficulty (Story 14.1)
        if difficulty not in VALID_DIFFICULTIES:
            difficulty = DIFFICULTY_DEFAULT

        # Validate provider (Story 17.6 + #808). See _validate_provider for
        # the cost of forgetting to update this list.
        provider = _validate_provider(provider)
        # Crate Digger: the raw client block. The stored settings
        # are merged over it (server-authoritative) inside
        # _generate_library_songs — the client payload is only a fallback for
        # keys the Store doesn't have.
        library_config = body.get("library") or {}

        # Validate round_duration if provided (Story 13.1)
        if round_duration is not None:
            try:
                round_duration = int(round_duration)
            except (ValueError, TypeError):
                return _json_error(
                    "Invalid round duration value",
                    400,
                    code="INVALID_REQUEST",
                    message_key="ROUND_DURATION_INVALID",
                )
            for opt_err in GameOptions(round_duration=round_duration).validate():
                if opt_err.message_key == "ROUND_DURATION_RANGE":
                    return _option_error_response(opt_err)

        # #3152: how long the song plays, separately from the answer time.
        # Missing, null and 0 all mean "the whole round".
        sample_duration, sample_err = _validate_sample_duration(
            body.get("sample_duration"),
            round_duration if round_duration is not None else DEFAULT_ROUND_DURATION,
        )
        if sample_err is not None:
            return sample_err

        # Crate Digger GENERATES its playlist from the host's own library at
        # create time (see the library branch below), so it legitimately
        # arrives with no playlist paths. Every other provider must select at
        # least one — a game with no source cannot be played.
        if not playlist_paths and provider != PROVIDER_MA_LIBRARY:
            # #2294: own code so the client can say WHICH rejection fired. Twelve
            # create-game rejections used to share INVALID_REQUEST, which the
            # frontend renders as one generic sentence.
            return _json_error(
                "No playlists selected", 400, code=ERR_NO_PLAYLISTS_SELECTED
            )

        if not media_player:
            return _json_error(
                "No media player selected",
                400,
                code="INVALID_REQUEST",
                message_key="NO_MEDIA_PLAYER",
            )

        # A browser target (TV screen / this phone) is no Home Assistant
        # entity: nothing to remap, look up or find unavailable. Whether its
        # page is open is checked when a round starts, like a dead speaker.
        # #3474: the resolve step (twin remap #1627, existence, unavailable)
        # lives in ``_resolve_media_player``, shared with
        # ``_validate_media_player``. Only the platform/provider check stays
        # here, AFTER the song-loading errors below, so the order of the
        # rejections the client sees is unchanged.
        (
            media_player,
            platform,
            media_player_state,
            resolve_err,
        ) = await _resolve_media_player(self.hass, media_player)
        if resolve_err is not None:
            return resolve_err

        # Load and validate playlists -- or, for the library provider, sample a
        # fresh playlist from the enriched library pool (no files involved).
        songs: list[dict[str, Any]] = []
        # #2648: the read/validate/tag loop moved to game/playlist.py so the
        # rematch's playlist swap runs the very same one — including the
        # path-traversal guard and the #1766 reuse of the memoised discovery
        # parse. Two copies of that would have been two things to keep in step.
        file_songs: list[dict[str, Any]] = []
        warnings: list[str] = []
        if playlist_paths:
            file_songs, warnings = await async_load_songs_from_paths(
                self.hass, playlist_paths
            )
        if provider == PROVIDER_MA_LIBRARY and playlist_paths:
            # #3979: My Music plays library songs only. A built-in playlist in
            # the request (a leftover pick from another provider, or a
            # preselected suggestion the wizard saved into setup.json) carries
            # no uri_ma_library, so it can never be played here. Keep what is
            # library-sourced (a saved Crate Digger playlist) and, when nothing
            # is left, treat the request as "no playlists picked" so the songs
            # come from the pool, as the wizard promises.
            file_songs = [s for s in file_songs if s.get("uri_ma_library")]
            if not file_songs:
                _LOGGER.info(
                    "Library game: ignoring %d selected playlist(s) without "
                    "library songs -> generating fresh songs",
                    len(playlist_paths),
                )
                playlist_paths = []
        if provider == PROVIDER_MA_LIBRARY and not playlist_paths:
            # No playlists picked -> fresh mix sampled from the library pool.
            # (Saved Crate Digger playlists, when selected, load through the
            # normal file path above -- their songs carry uri_ma_library.)
            _LOGGER.info(
                "Library game: no playlists selected -> generating fresh songs"
            )
            songs, err_resp = await _generate_library_songs(
                self.hass, library_config, title_artist_mode=bool(title_artist_mode)
            )
            if err_resp is not None:
                return err_resp
        elif provider == PROVIDER_MA_LIBRARY:
            import time as _time

            self.hass.data.setdefault(DOMAIN, {})["library_last_generate"] = {
                "ts": int(_time.time()),
                "skipped_playlists": len(playlist_paths),
            }
            _LOGGER.info(
                "Library game: %d saved playlist(s) selected -> playing those "
                "(popularity/genre settings do not apply to saved playlists)",
                len(playlist_paths),
            )
        songs.extend(file_songs)

        if not songs:
            return _json_error(
                "No valid songs found in selected playlists",
                400,
                code=ERR_NO_PLAYABLE_SONGS,  # #2294
                message_key="NO_VALID_SONGS",
            )

        # Get base URL for join URL construction (from request URL)
        base_url = get_base_url()

        # Validate platform compatibility (resolves #38, #39)

        # #1663: the admin UI renders setup errors concretely ("Speaker X can't
        # play Apple Music") by interpolating {speaker}/{provider} from these
        # details. Fall back to the entity_id if the state carries no friendly
        # name. PROVIDER_LABELS gives each provider a human, translatable-free
        # display name.
        speaker_name = media_player_state.name if media_player_state else media_player

        platform_err = _check_speaker_platform(
            platform, provider, speaker_name=speaker_name
        )
        if platform_err is not None:
            return platform_err

        # #2635: the admin's options as ONE object, not a kwargs dict that had
        # to be kept in step with create_game's parameter list by hand. An
        # option missing here used to reach create_game as its default with no
        # error; a wrong name is now a TypeError at construction.
        # Story 13.1 (round_duration), Story 14.1 (difficulty),
        # Story 17.2 (provider), Story 20.7 (artist_challenge_enabled).
        create_options = GameOptions(
            difficulty=difficulty,
            provider=provider,
            platform=platform,
            artist_challenge_enabled=artist_challenge_enabled,  # Story 20.7
            artist_penalty_enabled=artist_penalty_enabled,  # #4284
            movie_quiz_enabled=movie_quiz_enabled,  # Issue #28
            intro_mode_enabled=intro_mode_enabled,  # Issue #23
            closest_wins_mode=closest_wins_mode,  # Issue #442
            sudden_death_mode=sudden_death_mode,  # Issue #827
            title_artist_mode=title_artist_mode,  # #1180
            title_artist_race_mode=title_artist_race_mode,  # #3557
            title_only_mode=title_only_mode,  # #4293
            title_artist_choice_mode=title_artist_choice_mode,  # #4325
            rampup_order_enabled=rampup_order_enabled,  # Issue #1726
            finale_double_enabled=finale_double_enabled,  # Issue #1725
            finale_tiebreaker_enabled=finale_tiebreaker_enabled,  # Issue #1725
            comeback_token_enabled=comeback_token_enabled,  # Issue #1724
            difficulty_bet_scaling_enabled=difficulty_bet_scaling_enabled,  # Issue #1727
            sabotage_enabled=sabotage_enabled,  # Issue #1665
            sabotage_refill_enabled=sabotage_refill_enabled,  # #3881
            reveal_auto_advance=reveal_auto_advance,  # #1012
            max_rounds=max_rounds,  # #1475
            sample_duration=sample_duration,  # #3152
        )
        if round_duration is not None:
            create_options = replace(create_options, round_duration=round_duration)

        # #1867: state the round timer's provenance at the one moment it is
        # decided. The only prior trace was "Round N started (%.1fs timer)",
        # which shows the effective value but not whether the client asked for
        # it or the server fell back — the difference between "the host chose
        # this" and "nobody chose this". Settling #1867 needed the raw payload,
        # which no log had; one line here makes the next report a lookup.
        _LOGGER.info(
            "Game created with round_duration=%ss (client sent %r)",
            create_options.round_duration,
            body.get("round_duration"),
        )

        # #2530: create_game validates before it mutates (#1378) and signals a
        # rejection by raising. Uncaught, that ValueError left aiohttp to answer
        # with a bare 500 "Server got itself in trouble" — a response carrying no
        # code at all, which defeats the whole point of #2294 (every create-game
        # rejection gets its own code so the client can say WHICH one fired) and
        # sends the i18n lookup in errors.<CODE> looking for nothing.
        # #3041: a REST end-game hands the speaker back in the background. The
        # new game's first volume/queue capture and its first song must not run
        # while that restore is still replaying the host's old track.
        await game_state.wait_for_speaker_handback()

        try:
            result = game_state.create_game(
                playlists=playlist_paths,
                songs=songs,
                media_player=media_player,
                base_url=base_url,
                options=create_options,
            )
        except NoPlayableSongsError as err:
            return _json_error(
                str(err),
                400,
                code=ERR_NO_PLAYABLE_SONGS,
                message_key="NO_PLAYABLE_FOR_PROVIDER",
                details={"provider": err.provider},
            )
        except ValueError as err:
            # The only other raise in create_game is the round-duration range
            # check, which the block above already rejects with its own code —
            # so this arm is a backstop for a future validation, not dead code.
            # It must not borrow NO_PLAYABLE_SONGS: a wrong code is worse than a
            # generic one, because the client renders it as a specific sentence.
            _LOGGER.warning("create_game rejected the request: %s", err)
            return _json_error(str(err), 400, code="INVALID_REQUEST")

        # #4009: the TV lobby's "Last time" line.
        await async_refresh_last_game(self.hass, game_state)

        # Crate Digger: install the pre-start hook so the songs
        # are regenerated from the CURRENT settings on the LOBBY -> first
        # round transition, and the persisted output settings re-applied.
        # See game/state_lifecycle.py for why this must run from start_round.
        if provider == PROVIDER_MA_LIBRARY and not playlist_paths:
            _arm_library_regen(self.hass, game_state)

        # #4210: only the admin page marks its creates. Anyone else (REST
        # client, automation, ``beatify.start_game``) chose these settings, and
        # the admin page's saved setup must not replace them.
        game_state.keeps_own_setup = body.get("from_admin_page") is not True

        result["warnings"] = warnings
        result["admin_token"] = (
            game_state.admin_token
        )  # Issue #386: for REST admin auth

        # #4256: PlaylistManager raises a round cap below the floor (#1475).
        # Say so, or an automation author never learns why the game is longer.
        if 0 < max_rounds < MIN_ROUNDS:
            _LOGGER.warning(
                "max_rounds=%d is below the minimum; raised to %d rounds",
                max_rounds,
                MIN_ROUNDS,
            )
            result["max_rounds_clamped_from"] = max_rounds

        # Record game start time for analytics (Story 19.1)
        stats_service = data.get("stats")
        if stats_service:
            stats_service.record_game_start()

        # Set game language (Story 12.4, 16.3)
        if language in ("en", "de", "es", "fr", "nl", "it"):
            game_state.language = language

        # Issue #331/#517: Configure Party Lights if enabled
        if party_lights_config and party_lights_config.get("enabled"):
            pl_entities = party_lights_config.get("entity_ids", [])
            pl_intensity = party_lights_config.get("intensity", "medium")
            pl_light_mode = party_lights_config.get("light_mode", "dynamic")
            pl_wled_presets = party_lights_config.get("wled_presets")
            if pl_entities:
                await game_state.configure_party_lights(
                    pl_entities, pl_intensity, pl_light_mode, pl_wled_presets
                )

        # Issue #447: Configure TTS if enabled
        # Issue #471 Phase 1: Forward Game Flow toggles too.
        if tts_config and tts_config.get("enabled"):
            tts_entity_id = tts_config.get("entity_id", "")
            if tts_entity_id:
                await game_state.configure_tts(
                    tts_entity_id,
                    announce_game_start=tts_config.get("announce_game_start", True),
                    announce_winner=tts_config.get("announce_winner", True),
                    announce_round_start=tts_config.get("announce_round_start", True),
                    announce_countdown=tts_config.get("announce_countdown", False),
                    announce_time_up=tts_config.get("announce_time_up", True),
                    announce_correct_answer=tts_config.get(
                        "announce_correct_answer", True
                    ),
                    announce_nobody_correct=tts_config.get(
                        "announce_nobody_correct", True
                    ),
                    announce_exact_guess=tts_config.get("announce_exact_guess", True),
                    announce_closest_guess=tts_config.get(
                        "announce_closest_guess", True
                    ),
                    announce_streak_milestone=tts_config.get(
                        "announce_streak_milestone", True
                    ),
                    announce_streak_broken=tts_config.get(
                        "announce_streak_broken", False
                    ),
                    announce_leader_change=tts_config.get(
                        "announce_leader_change", True
                    ),
                    announce_tied_first=tts_config.get("announce_tied_first", True),
                    announce_bet_won=tts_config.get("announce_bet_won", True),
                    announce_bet_lost=tts_config.get("announce_bet_lost", True),
                    announce_player_join=tts_config.get("announce_player_join", True),
                    announce_player_reconnect=tts_config.get(
                        "announce_player_reconnect", False
                    ),
                    announce_last_round=tts_config.get("announce_last_round", True),
                    announce_podium=tts_config.get("announce_podium", True),
                    announce_rematch=tts_config.get("announce_rematch", True),
                    announce_intro_round=tts_config.get("announce_intro_round", True),
                    announce_steal_unlocked=tts_config.get(
                        "announce_steal_unlocked", True
                    ),
                    announce_steal_used=tts_config.get("announce_steal_used", True),
                    announce_finale_playoff=tts_config.get(
                        "announce_finale_playoff", True
                    ),
                    # Issue #1211: compensate for pre-round TTS overhead so the
                    # timer doesn't eat into actual music play time.
                    tts_pre_round_delay=float(tts_config.get("tts_pre_round_delay", 0)),
                )
                await game_state.announce_game_start()

        # #4111: ``beatify.start_game`` re-applies speaker, TTS and lights from
        # this store. Lobby changes alone left it empty for a host who never
        # touched those settings while a lobby was open.
        output = {
            key: body[key]
            for key in ("media_player", "tts", "party_lights")
            if body.get(key) is not None
        }
        with contextlib.suppress(Exception):
            await async_save_game_output_settings(self.hass, output)

        # Broadcast to WebSocket clients
        ws_handler = data.get("ws_handler")
        if ws_handler:
            state_msg = build_state_message(game_state)
            if state_msg:
                await ws_handler.broadcast(state_msg)

        return web.json_response(result)

    def _get_base_url(self, request: web.Request) -> str:
        """Get base URL for join URL construction from request."""
        # Use the request URL - this is what the user actually used to access the app
        url = request.url
        return (
            f"{url.scheme}://{url.host}:{url.port}"
            if url.port
            else f"{url.scheme}://{url.host}"
        )


class EndGameView(BeatifyAdminView):
    """Handle end game requests."""

    url = "/beatify/api/end-game"
    name = "beatify:api:end-game"
    # rc15 (#1131): HA's middleware-enforced auth would block the request
    # before is_authorized_http() ever runs, so Companion bypass requests
    # land on a generic 401 HTML page from HA → admin.js fetches it and
    # response.json() throws → "Network error" alert. Match the pattern
    # StartGameView / ForceResetView / RematchView already use.
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """End the current game."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        data = self.hass.data.get(DOMAIN, {})
        game_state = data.get("game")

        if not game_state or not game_state.game_id:
            return _json_error(
                "No active game",
                404,
                code="GAME_NOT_STARTED",
                message_key="NO_ACTIVE_GAME",
            )

        ws_handler = data.get("ws_handler")

        # #2442: finalize BEFORE the teardown. end_game() clears the state, so
        # a broadcast_state() after it serialises nothing and players never see
        # a `phase: END` — no podium, no scoreboard, no share card. This path
        # is the admin UI's fallback for a closed admin socket, so it runs
        # exactly when the host's connection is already shaky.
        if game_state.phase in (
            GamePhase.PLAYING,
            GamePhase.REVEAL,
            GamePhase.PAUSED,
        ):
            await game_state.stop_media()
            # #1698: title/artist scoring for the running round is deferred
            # until the vote window closes; resolve it or the podium misses
            # the last round entirely.
            await game_state.resolve_title_artist_if_pending()
            # allow_playoff=False: this endpoint tears the game down in the
            # same request, so arming one more round here would contradict
            # its own response.
            if ws_handler:
                await finalize_and_end(ws_handler, game_state, allow_playoff=False)
                # The END state carries the final standings. It has to reach
                # the clients before end_game() empties the state below.
                await ws_handler.broadcast_state()
            else:
                await game_state.advance_to_end()

            # #2724: advance_to_end has QUEUED the winner and podium phrases,
            # not spoken them — `_tts_announce` reserves a slot on the
            # estimated speaker timeline and lets a background task sleep
            # until its turn. `end_game()` below calls `disable_tts()` and
            # then resets the round counter, so a podium task that wakes
            # afterwards either finds `_tts_service is None` (the exception is
            # swallowed as "TTS announcement failed") or is dropped by the
            # staleness guard. Either way the host hears nothing.
            #
            # The WebSocket path does not need this: it leaves the game in END
            # and only tears down on Dismiss, by which time the ceremony is
            # over. This endpoint is the fallback for a CLOSED admin socket —
            # the host is not looking at a screen, which is exactly when the
            # spoken podium is the whole point. So wait for it here.
            drain = getattr(game_state, "drain_announcements", None)
            if callable(drain):
                try:
                    await drain()
                except Exception as err:  # noqa: BLE001 — teardown must run
                    _LOGGER.warning(
                        "Waiting for the end-game announcements failed: %s", err
                    )

            # #4206: the celebration runs in the background now; end_game()
            # below would restore the lights in the middle of it.
            celebration = getattr(game_state, "wait_for_light_celebration", None)
            if callable(celebration):
                try:
                    await celebration()
                except Exception as err:  # noqa: BLE001 — teardown must run
                    _LOGGER.warning("Waiting for the celebration failed: %s", err)

        # #3041: the speaker hand-back (volume + Music Assistant queue) runs in
        # the background. Inline it held `game_ended` and this response for
        # ~8 s while the game itself was over in 0.3 s — the TV sat on the
        # podium and "Start New Game" hung. StartGameView waits for the
        # hand-back before a new game can touch the same speaker.
        await game_state.end_game(defer_speaker_handback=True)

        # Broadcast game_ended to WebSocket clients so players clean up properly
        if ws_handler:
            await ws_handler.broadcast({"type": "game_ended"})

        return web.json_response({"success": True})


class ForceResetView(RateLimitMixin, HomeAssistantView):
    """Emergency escape hatch when state gets stuck (#777 follow-up).

    Requires a logged-in HA user (#998). Recovery is no longer tied to a
    per-game admin token — any household HA user can unwedge stuck state —
    so the old "you might not have a valid token" rationale no longer
    applies. Still rate-limited per IP to prevent DoS abuse.

    #2036: the reset also drops the persisted setup blob. The client half of
    the reset clears ``localStorage`` and reloads, but the server kept
    reporting ``setup_complete: true`` — and ``reconcileSavedSetup()`` wrote
    the saved speaker straight back into the emptied storage on that same
    load, so the wizard stayed shut and the host landed on the ready-to-host
    screen again. The reset therefore spans the whole installation, not just
    the device that pressed it; that follows from it already ending the
    running game for everyone, and the confirm dialog plus the 3/hour rate
    limit sit in front of it.
    """

    url = "/beatify/api/force-reset"
    name = "beatify:api:force-reset"
    requires_auth = False  # auth handled in-handler so Companion path works (#1131)

    # Tighter than EndGameView's defaults — this kills active games, so
    # 3 hits per hour per IP is plenty for legitimate "I got stuck" use.
    RATE_LIMIT_REQUESTS = 3
    RATE_LIMIT_WINDOW = 3600  # seconds

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize view."""
        self.hass = hass
        self._init_rate_limits()

    async def post(self, request: web.Request) -> web.Response:
        """Force-end any active game and report what was cleaned up."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        client_ip = request.remote or "unknown"
        if not self._check_rate_limit(client_ip):
            return _json_error("Too many requests", 429, code="RATE_LIMITED")

        data = self.hass.data.get(DOMAIN, {})
        game_state = data.get("game")
        ended_game_id = None
        if game_state and game_state.game_id:
            ended_game_id = game_state.game_id
            try:
                await game_state.end_game()
            except Exception:
                # Even if end_game raises, the user is stuck and needs
                # the response — log and continue rather than 500.
                _LOGGER.exception("force-reset: end_game raised; continuing anyway")

            ws_handler = data.get("ws_handler")
            if ws_handler:
                try:
                    await ws_handler.broadcast({"type": "game_ended"})
                    await ws_handler.broadcast_state()
                except Exception:
                    _LOGGER.exception("force-reset: WS broadcast raised; continuing")

        # #2036: drop the persisted setup blob so the reloading client really
        # comes up unconfigured. Failures here must not swallow the rest of the
        # recovery — the caller is stuck and the game is already ended.
        cleared_setup = False
        try:
            cleared_setup = await self.hass.async_add_executor_job(
                clear_setup, self.hass
            )
        except OSError:
            _LOGGER.exception("force-reset: clearing the setup blob failed; continuing")

            # Reset must also drop OUR persisted output settings. Upstream 4.2.0
        # (#2036) made reset installation-wide — it clears the server-side
        # setup blob so "reset means reset". Our game_output_settings Store is
        # invisible to that cleanup, so without this the pre-start hook would
        # faithfully re-apply the PRE-reset device/TTS/lights to the next
        # game — silently contradicting the reset the user just performed.
        with contextlib.suppress(Exception):
            await async_clear_game_output_settings(self.hass)
            _LOGGER.info("Force reset: cleared persisted output settings")

        return web.json_response(
            {
                "success": True,
                "ended_game_id": ended_game_id,
                "cleared_setup": cleared_setup,
            }
        )


class RematchGameView(HomeAssistantView):
    """Handle rematch game requests (Issue #108)."""

    url = "/beatify/api/rematch-game"
    name = "beatify:api:rematch-game"
    requires_auth = False  # auth handled in-handler so Companion path works (#1131)

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize view."""
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Start a rematch with current players."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        from custom_components.beatify.game.state import GamePhase

        data = self.hass.data.get(DOMAIN, {})
        game_state = data.get("game")

        if not game_state or not game_state.game_id:
            return _json_error(
                "No active game",
                404,
                code="GAME_NOT_FOUND",
                message_key="NO_ACTIVE_GAME",
            )

        # Rematch is safe without token -- game is already in END phase,
        # and the action just resets for a new game with the same players.
        # Token auth was blocking rematch from the player page (#535).
        if game_state.phase != GamePhase.END:
            return _json_error(
                "Can only rematch from END phase",
                400,
                code="INVALID_PHASE",
                message_key="REMATCH_END_ONLY",
            )

        # #2648: the same optional playlist swap the WebSocket path takes. This
        # view is the fallback player-end.js uses when the socket is gone, so
        # it has to understand the same request or the swap silently degrades
        # into "the same playlist again" at the worst possible moment.
        swap_songs: list[dict[str, Any]] | None = None
        swap_paths: list[str] | None = None
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            body = {}
        raw_playlists = body.get("playlists") if isinstance(body, dict) else None
        if raw_playlists is not None:
            if not isinstance(raw_playlists, list) or not all(
                isinstance(p, str) for p in raw_playlists
            ):
                return _json_error(
                    "playlists must be a list of paths",
                    400,
                    code="INVALID_REQUEST",
                    message_key="PLAYLISTS_REQUIRED",
                )
            swap_paths = raw_playlists[:MAX_REMATCH_PLAYLISTS]
            if not swap_paths:
                return _json_error(
                    "No playlists selected", 400, code=ERR_NO_PLAYLISTS_SELECTED
                )
            swap_songs, _warnings = await async_load_songs_from_paths(
                self.hass, swap_paths
            )
            if not swap_songs:
                return _json_error(
                    "No valid songs found in selected playlists",
                    400,
                    code=ERR_NO_PLAYABLE_SONGS,
                    message_key="NO_VALID_SONGS",
                )

        player_count = len(game_state.players)
        try:
            game_state.rematch_game(songs=swap_songs, playlists=swap_paths)
        except NoPlayableSongsError as err:
            # Validated before anything was mutated — the finished game stands.
            return _json_error(
                str(err),
                400,
                code=ERR_NO_PLAYABLE_SONGS,
                message_key="NO_PLAYABLE_FOR_PROVIDER",
                details={"provider": err.provider},
            )

        # #4009: the new lobby names the game that just ended.
        await async_refresh_last_game(self.hass, game_state)

        # Broadcast to WebSocket clients
        ws_handler = data.get("ws_handler")
        if ws_handler:
            await ws_handler.broadcast({"type": "rematch_started"})
            await ws_handler.broadcast_state()

        return web.json_response(
            {
                "success": True,
                "player_count": player_count,
                "new_game_id": game_state.game_id,
            }
        )


_RECENT_KEY = "library_recent_uris"
_RECENT_SONGS_KEY = "library_recent_songs"
_RECENT_SONGS_CAP = 60
_RECENT_CAP = 400


def _recent_played_uris(hass: HomeAssistant) -> set[str]:
    return set(hass.data.get(DOMAIN, {}).get(_RECENT_KEY, []))


def remember_played_songs(hass: HomeAssistant, songs: list[dict[str, Any]]) -> None:
    """Record what a game actually played, newest first, for the panel.

    The recency list already tracks URIs to avoid repeats; this keeps the
    display fields alongside them so the Crate Digger panel can offer "fix
    this song" for what was just heard, without re-reading the pool.
    """
    store = hass.data.setdefault(DOMAIN, {})
    prev = store.get(_RECENT_SONGS_KEY, [])
    fresh = [
        {
            "uri": s_.get("uri_ma_library"),
            "title": s_.get("title"),
            "artist": s_.get("artist"),
            "year": s_.get("year"),
        }
        for s_ in songs
        if s_.get("uri_ma_library")
    ]
    seen: set[str] = set()
    combined: list[dict[str, Any]] = []
    for item in fresh + prev:
        uri = item.get("uri")
        if uri and uri not in seen:
            seen.add(uri)
            combined.append(item)
    store[_RECENT_SONGS_KEY] = combined[:_RECENT_SONGS_CAP]


def _remember_played_uris(hass: HomeAssistant, uris: list[str | None]) -> None:
    store = hass.data.setdefault(DOMAIN, {})
    prev = store.get(_RECENT_KEY, [])
    fresh = [u for u in uris if u]
    combined = (prev + fresh)[-_RECENT_CAP:]
    store[_RECENT_KEY] = combined


async def _resolve_ma_playlist_uris(
    hass: HomeAssistant, ma_playlist: dict[str, str], min_confidence: int
) -> tuple[set[str] | None, web.Response | None]:
    """Resolve the host's MA playlist to pool URIs. Returns (uris, error)."""
    from custom_components.beatify.library.playlist_source import (
        async_check_ma_playlist,
    )

    name = ma_playlist.get("name") or ma_playlist["item_id"]
    try:
        result = await async_check_ma_playlist(
            hass,
            item_id=ma_playlist["item_id"],
            provider=ma_playlist["provider"],
            min_confidence=min_confidence,
        )
    except Exception:
        _LOGGER.exception("Reading Music Assistant playlist %s failed", name)
        return None, _json_error(
            f"Could not read the playlist '{name}' from Music Assistant. "
            "Pick it again in the My Music settings, or switch back to "
            "the whole library.",
            400,
            code="LIBRARY_PLAYLIST_UNAVAILABLE",
            details={"playlist": name},
        )
    if result is None:
        return None, _json_error(
            "Your library hasn't been scanned yet. Open Settings and run "
            "'Scan library' first (this takes a while on the first run).",
            400,
            code="LIBRARY_POOL_MISSING",
            message_key="LIBRARY_POOL_MISSING",
        )
    if not result["usable"]:
        return None, _json_error(
            f"None of the {result['total']} songs in '{name}' can be played "
            "yet: they are not scanned or have no reliable year.",
            400,
            code="LIBRARY_PLAYLIST_EMPTY",
            details={"playlist": name, "total": result["total"]},
        )
    _LOGGER.info(
        "Library game from MA playlist %s: %d of %d songs usable",
        name,
        result["usable"],
        result["total"],
    )
    return set(result["usable_uris"]), None


async def _generate_library_songs(
    hass: HomeAssistant,
    library_config: dict[str, Any],
    title_artist_mode: bool = False,
) -> tuple[list[dict[str, Any]], web.Response | None]:
    """Sample a game's songs from the library pool. Returns (songs, error).

    ``title_artist_mode`` (#3103): Title & Artist asks for the title and the
    artist, never the year, so the year-accuracy gate has nothing to protect
    and is lowered to "any year the scan found". Songs with no year at all
    stay out: the playlist schema requires an integer year.
    """
    from custom_components.beatify.library import async_generate_library_playlist

    # SERVER-AUTHORITATIVE settings: the panel persists every change to the
    # HA Store immediately, so the Store is always current. The client payload
    # is only a fallback for keys the Store doesn't have — a stale browser, an
    # unhydrated lobby page, or cached JS can no longer start a game with
    # silent defaults (observed: a "Rock"-filtered setup generating with
    # genres=None because the lobby page never mounts the settings panel).

    stored = await async_load_library_settings(hass)
    effective = dict(library_config or {})
    effective.update(stored)  # stored wins over client payload
    size, slider, min_confidence, pop_percent, genres = parse_library_config(effective)
    source, ma_playlist = parse_library_source(effective)
    if title_artist_mode:
        min_confidence = min(min_confidence, TA_MIN_YEAR_CONFIDENCE)

    # #2939: a Music Assistant playlist as the source. The playlist is read
    # again at every start, so edits the host makes in MA are picked up.
    only_uris: set[str] | None = None
    recent: set[str] | None = _recent_played_uris(hass)
    if source == SOURCE_PLAYLIST and ma_playlist is not None:
        only_uris, error = await _resolve_ma_playlist_uris(
            hass, ma_playlist, min_confidence
        )
        if error is not None:
            return [], error
        # The recently-played exclusion is deliberately OFF here: on a
        # hand-picked 37-song set it would silently drop the songs the last
        # game played — the very shrinkage the "37 of 45" line exists to
        # rule out.
        recent = None
    try:
        playlist = await async_generate_library_playlist(
            hass,
            size=size,
            difficulty_slider=slider,
            popularity_percent=pop_percent,
            genres=genres or None,
            min_confidence=min_confidence,
            exclude_uris=recent,
            only_uris=only_uris,
        )
    except Exception as err:
        _LOGGER.exception("Library playlist generation failed")
        return [], _json_error(
            f"Library playlist generation failed: {err}",
            500,
            code="LIBRARY_GENERATION_FAILED",
            message_key="LIBRARY_GENERATION_FAILED",
            details={"detail": str(err)},
        )

    if playlist is None:
        return [], _json_error(
            "Your library hasn't been scanned yet. Open Settings and run "
            "'Scan library' first (this takes a while on the first run).",
            400,
            code="LIBRARY_POOL_MISSING",
            message_key="LIBRARY_POOL_MISSING",
        )
    songs = playlist.get("songs", [])
    if not songs:
        return [], _json_error(
            "No songs in your library have a verified release year yet at this "
            "strictness. Scan again to verify more songs, or relax the "
            '"Year accuracy" setting.',
            400,
            code="LIBRARY_POOL_EMPTY",
            message_key="LIBRARY_POOL_EMPTY",
        )
    for song in songs:
        song["_playlist_source"] = "library"
    _remember_played_uris(hass, [s.get("uri_ma_library") for s in songs])
    remember_played_songs(hass, songs)
    return songs, None


# Recently-played URIs across games, so a new library game doesn't recycle the
# same songs. Small ring buffer in hass.data; capped so it can't grow forever.
_RECENT_KEY = "library_recent_uris"
_RECENT_CAP = 400


def _check_speaker_platform(
    platform: str, provider: str, *, speaker_name: str
) -> web.Response | None:
    """Reject a speaker whose platform is unsupported or cannot play ``provider``.

    The last two steps of speaker validation, shared by ``StartGameView`` and
    the lobby speaker switch (#3153). Returns the error response, or ``None``.
    """
    # Validate platform is supported
    capabilities = get_platform_capabilities(platform)
    if not capabilities.get("supported"):
        return _json_error(
            capabilities.get("reason", "This player type is not supported"),
            400,
            code="UNSUPPORTED_PLAYER",
            details={"speaker": speaker_name},
        )

    # Validate the provider is one this speaker can actually serve.
    #
    # #2713: one check against the registry, where there were five
    # copy-pasted blocks. They covered apple_music, youtube_music, tidal,
    # deezer and amazon_music — so Crate Digger or ytmusic_free on a Sonos
    # or an Echo passed this gate and started a game that could never play
    # a note, even though the wizard had already greyed the chip out. The
    # message and the `provider` detail are built from the same fields the
    # blocks spelled out, so the five wordings they produced are unchanged.
    provider_spec = get_provider(provider)
    if provider_spec is not None and not provider_spec.plays_on(platform):
        # #3235: errors.PROVIDER_NOT_SUPPORTED tells the host to switch to a
        # Music Assistant speaker. Amazon Music is not on Music Assistant at
        # all, it only plays on an Echo, so it gets its own message_key.
        message_key = None
        if provider_spec.id == "amazon_music":
            message_key = "PROVIDER_NOT_SUPPORTED_AMAZON"
        return _json_error(
            f"{provider_spec.label} is not supported on this speaker. "
            f"{provider_spec.unsupported_hint}",
            400,
            code="PROVIDER_NOT_SUPPORTED",
            details={
                "speaker": speaker_name,
                "provider": provider_spec.label,
                "provider_id": provider_spec.id,
            },
            message_key=message_key,
        )
    return None


async def _resolve_media_player(
    hass: HomeAssistant, entity_id: str
) -> tuple[str, str, Any, web.Response | None]:
    """Resolve a chosen speaker to its entity, state and platform (#3474).

    The native-twin remap (#1627), existence and ``unavailable`` (#3343)
    checks, then the platform lookup. A browser target is no Home Assistant
    entity, so it skips all of that. Returns ``(entity_id, platform, state,
    error_response)``; the entity_id is the remapped one and ``state`` is
    ``None`` for a browser target. The platform/provider check is separate
    (``_check_speaker_platform``) so ``StartGameView`` can run it after its
    song-loading errors.
    """
    if is_browser_target(entity_id):
        return entity_id, PLATFORM_BROWSER, None, None
    twin_remap = await async_get_native_twin_remap(hass)
    if entity_id in twin_remap:
        ma_twin = twin_remap[entity_id]
        _LOGGER.info(
            "Remapped native-twin media player %s → MA twin %s (#1627)",
            entity_id,
            ma_twin,
        )
        entity_id = ma_twin
    state = hass.states.get(entity_id)
    if not state:
        return (
            entity_id,
            "unknown",
            None,
            _json_error(
                "Media player not found",
                400,
                code="INVALID_REQUEST",
                message_key="MEDIA_PLAYER_NOT_FOUND",
            ),
        )
    if state.state == "unavailable":
        # #3343: same code and details on every path, so the admin shows one
        # message for a powered-off speaker.
        return (
            entity_id,
            "unknown",
            state,
            _json_error(
                "Media player is unavailable",
                400,
                code=ERR_MEDIA_PLAYER_UNAVAILABLE,
                details={"entity_id": entity_id},
            ),
        )
    entity_entry = er.async_get(hass).async_get(entity_id)
    platform = entity_entry.platform if entity_entry else "unknown"
    return entity_id, platform, state, None


async def _validate_media_player(
    hass: HomeAssistant, entity_id: str, provider: str
) -> tuple[str, str, web.Response | None]:
    """Validate a speaker chosen after the game was created (#3153).

    ``_resolve_media_player`` (twin remap, existence, ``unavailable``) plus
    the platform and ``provider_spec.plays_on`` check (#2713). Returns
    ``(entity_id, platform, error_response)``; the entity_id is the remapped
    one. ``StartGameView`` shares the resolve step but runs the platform check
    itself, after its song-loading errors (#3474).
    """
    entity_id, platform, state, err = await _resolve_media_player(hass, entity_id)
    if err is not None:
        return entity_id, platform, err
    speaker_name = state.name if state else entity_id
    err = _check_speaker_platform(platform, provider, speaker_name=speaker_name)
    return entity_id, platform, err


async def _apply_tts_config(game_state: Any, tts_config: Any) -> bool:
    """Apply a frontend TTS config dict correctly, or disable on falsy.

    configure_tts takes the ENTITY ID as its first positional argument plus
    unpacked announce_* keywords — passing the raw dict "worked" silently and
    then crashed speak() at hass.states.get(<dict>) (the tts.py:81 frames).
    Mirrors the create endpoint's unpacking; single source for update +
    pre-start paths.
    """
    if not (tts_config and isinstance(tts_config, dict) and tts_config.get("enabled")):
        await game_state.disable_tts()
        return False
    entity_id = tts_config.get("entity_id", "")
    if not entity_id or not isinstance(entity_id, str):
        await game_state.disable_tts()
        return False
    kwargs: dict[str, Any] = {
        k: v
        for k, v in tts_config.items()
        if isinstance(k, str) and k.startswith("announce_") and isinstance(v, bool)
    }
    delay = tts_config.get("tts_pre_round_delay")
    if isinstance(delay, (int, float)):
        kwargs["tts_pre_round_delay"] = float(delay)
    await game_state.configure_tts(entity_id, **kwargs)
    return True


async def _apply_party_lights_config(game_state: Any, cfg: Any) -> bool:
    """Apply a frontend party-lights config dict correctly, or disable.

    configure_party_lights takes (entity_ids, intensity, light_mode,
    wled_presets) — the raw dict as first arg made Python iterate its KEYS as
    entity ids ("Party Lights started: 4 lights" = four config keys), then
    every phase change failed against nonexistent entities.
    """
    if not (cfg and isinstance(cfg, dict) and cfg.get("enabled")):
        await game_state.disable_party_lights()
        return False
    entities = cfg.get("entity_ids") or []
    if not isinstance(entities, list) or not entities:
        await game_state.disable_party_lights()
        return False
    await game_state.configure_party_lights(
        entities,
        cfg.get("intensity", "medium"),
        cfg.get("light_mode", "dynamic"),
        cfg.get("wled_presets"),
    )
    return True


class UpdateLobbyView(BeatifyAdminView):
    """Apply setting changes to an EXISTING lobby (pre-game).

    Rooms freeze their parameters at creation; any control still changeable
    while a lobby exists therefore lagged one game (confirmed on hardware for
    the media player: switching output devices only took effect on the NEXT
    game). This endpoint covers the device, TTS, party lights, and — in LOBBY
    only — the game options (#2769) and the playlist selection (#2888). No-ops with
    {"updated": false} when there is no lobby-phase game, so the frontend can
    fire-and-forget on every change without tracking game state.
    """

    url = "/beatify/api/game/update-lobby"
    name = "beatify:api:game:update-lobby"
    requires_auth = False  # auth handled in-handler (Companion bypass, #1131)

    async def post(self, request: web.Request) -> web.Response:
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        from custom_components.beatify.game.state import GamePhase

        data = self.hass.data.get(DOMAIN, {})
        game_state = data.get("game")
        if (
            not game_state
            or not game_state.game_id
            or game_state.phase
            not in (GamePhase.LOBBY, GamePhase.PLAYING, GamePhase.REVEAL)
        ):
            return web.json_response({"updated": False})

        try:
            body = await request.json()
        except ValueError:
            return _json_error("Invalid JSON", 400, code="INVALID_REQUEST")

        # #4210: ``setup_sync`` marks a push the admin page makes on its own
        # to mirror the saved setup (before start, speaker re-select on load).
        # A lobby that keeps its own setup ignores it. ``setup_edited`` is the
        # host finishing the wizard: from then on the lobby is the host's.
        if game_state.phase == GamePhase.LOBBY:
            if body.get("setup_edited") is True:
                game_state.keeps_own_setup = False
            elif body.get("setup_sync") is True and game_state.keeps_own_setup:
                return web.json_response({"updated": False, "kept": True})

        updated: list[str] = []
        # #4313: patch & validate lobby game_options before checking the
        # speaker so compatibility is verified against the NEW provider rather
        # than the old one.
        raw_game_options = body.get("game_options")
        patched_options: GameOptions | None = None
        changed_options: list[str] = []
        if game_state.phase == GamePhase.LOBBY and isinstance(raw_game_options, dict):
            # #3152: null means "the whole round" here as it does at create.
            # GameOptions.patched skips a value of the wrong type, which would
            # read a null as "leave the sample as it is".
            if (
                "sample_duration" in raw_game_options
                and raw_game_options["sample_duration"] is None
            ):
                raw_game_options = {**raw_game_options, "sample_duration": 0}
            patched_options, changed_options = GameOptions.patched(
                game_state, raw_game_options
            )
            option_errors = patched_options.validate()
            if option_errors:
                return _option_error_response(option_errors[0])

        target_provider = (
            patched_options.provider
            if patched_options is not None
            else game_state.provider
        )
        # #4110: the admin sends speaker, TTS and party lights with every
        # settings change, so their names in ``updated`` do not mean that
        # anything on the screens is different. Of the three a lobby frame
        # carries only the lights.
        lights_before = _party_lights_state(game_state)
        # #3223: a rejected speaker no longer ends the request. The admin sends
        # the speaker with every settings change (TTS, party lights, language),
        # so returning here threw those changes away without a word. The
        # rejection is held and returned after everything else is applied.
        speaker_err: web.Response | None = None
        media_player = body.get("media_player")
        if isinstance(media_player, str) and media_player:
            # #3153 / #4313: the same speaker checks as starting a game,
            # evaluated against the target provider (after option patching).
            media_player, platform, speaker_err = await _validate_media_player(
                self.hass, media_player, target_provider
            )
            if (
                speaker_err is not None
                and patched_options is not None
                and "provider" in changed_options
                and game_state.platform
                and game_state.platform != "unknown"
            ):
                # Retained speaker must stay compatible with the provider (#4313).
                # Keep #3223 partial-apply semantics for the other fields by
                # reverting only the provider change when the retained speaker
                # cannot play it.
                current_state = (
                    self.hass.states.get(game_state.media_player)
                    if game_state.media_player
                    else None
                )
                speaker_name = (
                    current_state.name
                    if current_state
                    else (game_state.media_player or "")
                )
                if (
                    _check_speaker_platform(
                        game_state.platform,
                        patched_options.provider,
                        speaker_name=speaker_name,
                    )
                    is not None
                ):
                    patched_options = replace(
                        patched_options, provider=game_state.provider
                    )
                    changed_options = [
                        name for name in changed_options if name != "provider"
                    ]
        elif (
            patched_options is not None
            and "provider" in changed_options
            and game_state.platform
            and game_state.platform != "unknown"
        ):
            current_state = (
                self.hass.states.get(game_state.media_player)
                if game_state.media_player
                else None
            )
            speaker_name = (
                current_state.name if current_state else (game_state.media_player or "")
            )
            provider_err = _check_speaker_platform(
                game_state.platform,
                patched_options.provider,
                speaker_name=speaker_name,
            )
            if provider_err is not None:
                return provider_err
        if speaker_err is None and isinstance(media_player, str) and media_player:
            # #4151: the admin sends the speaker with every settings change, so
            # an unchanged one keeps its service.
            switched = (media_player, platform) != (
                game_state.media_player,
                game_state.platform,
            )
            game_state.media_player = media_player
            game_state.platform = platform
            if switched:
                # The lazily-built MediaPlayerService captures entity/platform at
                # construction and recycles itself (see create_game's identical
                # reset + its comment) — without nulling it, playback keeps
                # routing to the OLD device.
                #
                # #2143: released, not nulled. This view permits a switch during
                # PLAYING and REVEAL, so the outgoing service can already hold the
                # old speaker's pre-game volume (#1516) and pre-game queue. Nulling
                # threw both away and left that speaker at party volume with
                # Beatify's track on it.
                game_state.release_media_player_service()
                # Upstream 4.2.0 (#1540) pre-warms the MediaPlayerService during
                # LOBBY. That task was scheduled at create with the OLD entity; if
                # it completes AFTER the null above it can reinstate a service
                # bound to the previous speaker, silently undoing this switch.
                # Cancel it and re-schedule for the new device using upstream's own
                # helpers (absent on older bases -> getattr no-ops).
                cancel_prewarm = getattr(game_state, "_cancel_prewarm", None)
                if callable(cancel_prewarm):
                    with contextlib.suppress(Exception):
                        cancel_prewarm()
                reschedule = getattr(game_state, "schedule_media_player_prewarm", None)
                if callable(reschedule):
                    with contextlib.suppress(Exception):
                        reschedule()
            updated.append("media_player")
            _LOGGER.info(
                "Lobby updated: media_player -> %s (platform %s)",
                media_player,
                platform,
            )

        # TTS + party-light configs are also frozen at creation (same class);
        # apply changes through upstream's own configure_* methods so a
        # settings tweak affects the CURRENT game, not the next one.
        if "tts" in body:
            with contextlib.suppress(Exception):
                applied = await _apply_tts_config(game_state, body.get("tts"))
                updated.append("tts")
                _LOGGER.info(
                    "Lobby/game updated: tts %s",
                    "configured" if applied else "disabled",
                )
        if "party_lights" in body:
            with contextlib.suppress(Exception):
                applied = await _apply_party_lights_config(
                    game_state, body.get("party_lights")
                )
                updated.append("party_lights")
                _LOGGER.info(
                    "Lobby/game updated: party lights %s",
                    "configured" if applied else "disabled",
                )

        # ---- Game options of a lobby that has not started (#2769) ----------
        # The wizard rewrites ``saved_setup`` and walks the host back into a
        # lobby whose game still carries the previous blob. Everything above
        # patches the OUTPUT side (speaker, TTS, lights); the play style, the
        # mode flags and the round count were not in the patch set at all, so
        # re-deciding them did nothing while a lobby game was open — which is
        # the normal state of the admin page.
        #
        # LOBBY only. This view also serves PLAYING and REVEAL so the host can
        # move the music to another speaker mid-game; a round count or a mode
        # flag that changed there would rewrite the rules under the players.
        #
        # #2888: the playlist selection is part of the same wizard run and was
        # missing from the patch set too. The home card renders the new
        # selection from local settings, so the screen showed the new playlists
        # while the game played the old pool. A changed selection is loaded
        # here and handed to the same rebuild as the options, so the provider
        # filter and the round cap apply to the new pool in one step.
        swap_paths: list[str] | None = None
        swap_songs: list[dict[str, Any]] | None = None
        raw_playlists = body.get("playlists")
        if (
            game_state.phase == GamePhase.LOBBY
            and isinstance(raw_playlists, list)
            and raw_playlists
            and all(isinstance(p, str) and p for p in raw_playlists)
            and set(raw_playlists) != set(game_state.playlists or [])
        ):
            loaded, load_warnings = await async_load_songs_from_paths(
                self.hass, raw_playlists
            )
            if loaded:
                swap_paths = list(raw_playlists)
                swap_songs = loaded
            else:
                # Fire-and-forget endpoint: a selection with nothing usable
                # must not take the lobby's working playlist away.
                _LOGGER.warning(
                    "Lobby playlists not changed: no valid songs in %s (%s)",
                    raw_playlists,
                    "; ".join(load_warnings) or "no warnings",
                )

        library_err: web.Response | None = None
        if game_state.phase == GamePhase.LOBBY and (
            patched_options is not None or swap_paths
        ):
            if patched_options is None:
                patched_options, changed_options = GameOptions.patched(game_state, {})
            # #4300: a lobby created for a streaming service holds songs
            # without a library URI. Switched to My Music, the rebuild came out
            # empty and the lobby silently kept the old service, so the game
            # started on a provider the host had just replaced. Draw the songs
            # from the library pool instead, as start-game does.
            from_pool = False
            if patched_options.provider == PROVIDER_MA_LIBRARY != game_state.provider:
                pool = swap_songs if swap_songs is not None else game_state.songs
                library_songs = [s for s in pool if s.get("uri_ma_library")]
                if library_songs:
                    if swap_songs is not None:
                        swap_songs = library_songs
                else:
                    fresh, library_err = await _generate_library_songs(
                        self.hass,
                        {},
                        title_artist_mode=bool(patched_options.title_artist_mode),
                    )
                    if library_err is None:
                        swap_paths, swap_songs, from_pool = [], fresh, True
                    else:
                        # The service stays, the other options still apply;
                        # the reason is answered below.
                        patched_options = replace(
                            patched_options, provider=game_state.provider
                        )
                        changed_options = [
                            name for name in changed_options if name != "provider"
                        ]
            if (changed_options or swap_paths) and game_state.apply_lobby_options(
                patched_options, songs=swap_songs, playlists=swap_paths
            ):
                if from_pool:
                    _arm_library_regen(self.hass, game_state)
                if changed_options:
                    updated.extend(changed_options)
                    _LOGGER.info(
                        "Lobby updated: game options -> %s (total_rounds now %s)",
                        ", ".join(changed_options),
                        game_state.total_rounds,
                    )
                if swap_paths:
                    updated.append("playlists")
                    _LOGGER.info(
                        "Lobby updated: playlists -> %s (%d songs, "
                        "total_rounds now %s)",
                        ", ".join(swap_paths),
                        len(swap_songs or []),
                        game_state.total_rounds,
                    )
            elif swap_paths:
                _LOGGER.warning(
                    "Lobby playlists not changed: %s yield no playable songs "
                    "for provider %s",
                    ", ".join(swap_paths),
                    patched_options.provider,
                )

        # #3056: the host switched the language chip in an open lobby. Only the
        # admin page followed — TTS announcements and the TV kept the language
        # the lobby was created with. LOBBY only, like ``admin_set_language``;
        # the state broadcast below makes TV and phones re-translate.
        language = body.get("language")
        if (
            game_state.phase == GamePhase.LOBBY
            and language in ("en", "de", "es", "fr", "nl", "it")
            and language != game_state.language
        ):
            game_state.language = language
            updated.append("language")
            _LOGGER.info("Lobby updated: language -> %s", language)

        # Only the three output settings belong in the persisted blob; the
        # game options live in ``saved_setup``, which the frontend writes
        # through /beatify/api/setup. Without this guard a pure option patch
        # would call the store with an empty dict.
        if updated and ({"media_player", "tts", "party_lights"} & set(updated)):
            patch: dict[str, Any] = {}
            if "media_player" in updated:
                patch["media_player"] = body.get("media_player")
            if "tts" in updated:
                patch["tts"] = body.get("tts")
            if "party_lights" in updated:
                patch["party_lights"] = body.get("party_lights")
            with contextlib.suppress(Exception):
                await async_save_game_output_settings(self.hass, patch)

        # #4110: TV and phones show the lobby's settings, so every change to
        # them is sent right away, not only the language.
        on_screen = set(updated) - {"media_player", "tts", "party_lights"}
        if game_state.phase == GamePhase.LOBBY and (
            on_screen or _party_lights_state(game_state) != lights_before
        ):
            ws_handler = data.get("ws_handler")
            if ws_handler:
                await ws_handler.broadcast_state()

        if speaker_err is not None:
            return _speaker_rejected_response(
                self.hass, speaker_err, game_state, updated
            )
        if library_err is not None:
            return library_err

        return web.json_response({"updated": bool(updated), "fields": updated})


def _arm_library_regen(hass: HomeAssistant, game_state: Any) -> None:
    """Draw a library game's songs again when its first round starts."""

    async def _regen_library_songs(gs: Any) -> None:
        fresh_songs, regen_err = await _generate_library_songs(
            hass, {}, title_artist_mode=bool(gs.title_artist_mode)
        )
        if regen_err is None and fresh_songs and gs.replace_songs(fresh_songs):
            _LOGGER.info(
                "Library game: songs regenerated at gameplay start "
                "(%d songs, current settings)",
                len(fresh_songs),
            )
        # Re-apply the persisted output settings SERVER-SIDE. The
        # client push proved unreliable on the force-reset path
        # (localStorage wipe + reload + token reset races); the Store
        # holds the last-known values and this hook runs on every
        # start path, so whatever was last saved always wins.

        out = await async_load_game_output_settings(hass)
        if out:
            mp = out.get("media_player")
            if (
                isinstance(mp, str)
                and mp
                and (hass.states.get(mp) or is_browser_target(mp))
            ):
                # #3153: a stored speaker that cannot play this game's
                # provider is skipped, not applied.
                mp, _mp_platform, mp_err = await _validate_media_player(
                    hass, mp, gs.provider
                )
                if mp_err is not None:
                    _LOGGER.warning("Pre-start: stored media_player %s rejected", mp)
                    mp = None
            if isinstance(mp, str) and mp:
                if gs.media_player != mp:
                    gs.media_player = mp
                    # #2693: the speaker and its platform are one fact.
                    # This hook used to move only the entity_id, so a
                    # stored Sonos speaker kept the platform of the one
                    # it replaced. `build_strategy` dispatches on the
                    # platform (#2636) and the factory now derives it
                    # per entity, so playback is safe either way — but
                    # `start_round` and the pre-warm still read
                    # `gs.platform` to decide whether to run the
                    # non-MA responsiveness probe. Keep the pair honest.
                    gs.platform = resolve_entity_platform(hass, mp)
                    # #2143: same release-instead-of-null as the lobby
                    # switch below. This path runs pre-start, so there
                    # is usually nothing captured yet — but a force-
                    # reset can land here mid-game.
                    gs.release_media_player_service()
                    _cp = getattr(gs, "_cancel_prewarm", None)
                    if callable(_cp):
                        with contextlib.suppress(Exception):
                            _cp()
                    _LOGGER.info(
                        "Pre-start: media_player -> %s (platform %s)",
                        mp,
                        gs.platform,
                    )
            if "tts" in out:
                with contextlib.suppress(Exception):
                    applied = await _apply_tts_config(gs, out["tts"])
                    _LOGGER.info(
                        "Pre-start: tts %s",
                        "configured" if applied else "disabled",
                    )
            if "party_lights" in out:
                with contextlib.suppress(Exception):
                    applied = await _apply_party_lights_config(gs, out["party_lights"])
                    _LOGGER.info(
                        "Pre-start: party lights %s",
                        "configured" if applied else "disabled",
                    )

    game_state.pre_start_hook = _regen_library_songs
    # Kept for the whole session so a rematch can re-arm it (#3710).
    game_state.library_regen_hook = _regen_library_songs


def _speaker_rejected_response(
    hass: HomeAssistant,
    err: web.Response,
    game_state: Any,
    updated: list[str],
) -> web.Response:
    """The speaker rejection of an update-lobby call that applied the rest (#3223).

    Keeps the status and the error body of the rejection (``code``,
    ``message_key``, ``speaker``, ``provider``) so the admin can show the same
    text as at game start, and adds what did happen: the fields that were
    applied, and the speaker the game is still on, so the admin can put its
    selection back to the server's.
    """
    payload: dict[str, Any] = json.loads(err.body)
    current = game_state.media_player
    state = hass.states.get(current) if current else None
    payload.update(
        {
            "updated": bool(updated),
            "fields": updated,
            "media_player": current,
            "current_speaker": (state.name if state else None) or current,
        }
    )
    return web.json_response(payload, status=err.status)


class StartGameplayView(BeatifyAdminView):
    """Handle start gameplay requests (transition LOBBY -> PLAYING)."""

    url = "/beatify/api/start-gameplay"
    name = "beatify:api:start-gameplay"
    # rc15 (#1131): see EndGameView above — without this override,
    # Companion-bypass requests get a HA-middleware 401 and the JSON parse
    # fails on the admin client, surfacing as "Network error".
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Start gameplay from lobby."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")

        data = self.hass.data.get(DOMAIN, {})
        game_state = data.get("game")

        if not game_state or not game_state.game_id:
            return _json_error(
                "No active game",
                404,
                code="GAME_NOT_STARTED",
                message_key="NO_ACTIVE_GAME",
            )

        # #2929: the phase check, the minimum-player floor and the sudden-death
        # floor are decisions about *starting a game*, not about this surface,
        # so they live in game/start_gameplay.py and the websocket handler asks
        # the same questions. Only the wording of a refusal stays here.
        refusal = refusal_to_start(game_state)
        if refusal is not None:
            if refusal == REFUSE_ALREADY_STARTED:
                return _json_error(
                    "Game already started",
                    409,
                    code="INVALID_PHASE",
                    message_key="ALREADY_STARTED",
                )
            return _json_error(
                "Need at least one connected player to start",
                409,
                code="NOT_ENOUGH_PLAYERS",
                message_key="NEED_PLAYERS",
                details={"min_players": MIN_PLAYERS},
            )

        # Set round end callback for broadcasting.
        # These three are already wired in __init__.py:186-196 against the same
        # GameState and the same handler, so this block is a re-wire rather than
        # the only wiring — the websocket start path omits it and is none the
        # worse for it (#2929). Left in place because removing it is a separate
        # question from making the two start paths agree.
        ws_handler = data.get("ws_handler")
        if ws_handler:
            game_state.set_round_end_callback(ws_handler.broadcast_round_end)
            # #1753: wire the terminal game-end one-shot so the unattended REVEAL
            # auto-advance final round records stats + runs the podium ceremony
            # through the same claim as the admin sockets.
            game_state.set_game_end_callback(
                functools.partial(finalize_and_end, ws_handler, game_state)
            )
            # Set metadata update callback for fast transitions (Issue #42)
            game_state.set_metadata_update_callback(
                ws_handler.broadcast_metadata_update
            )
            # #3604: slow / failed song-start hint on the REVEAL view.
            game_state.set_song_start_notice_callback(
                ws_handler.broadcast_song_start_notice
            )

        # Start the first round. Lowers the sudden-death floor if needed and
        # announces `game_starting` to the room — both shared with the
        # websocket path since #2929.
        epoch = start_epoch(game_state)
        success, sudden_death_warning = await begin_gameplay(game_state, ws_handler)
        if not success and start_superseded(game_state, epoch):
            # #3890: the host ended the game while this start was pending. The
            # abort is deliberate (#3877), not a server fault: answer 409, no
            # 5xx, no "Failed to start" wording.
            if ws_handler:
                await ws_handler.broadcast_state()
            return _json_error(
                "Game ended before it could start",
                409,
                code="START_ABORTED",
                message_key="START_ABORTED",
            )
        if not success:
            # #3264: every failure used to say "no songs", even when the songs
            # were fine and the speaker or provider could not play them. Read
            # the real reason from the same helper the websocket start uses.
            failure = start_failure(game_state)
            message = failure.pop("message")
            code = failure.pop("code")
            message_key = failure.pop("message_key")
            if ws_handler:
                # #949, as on the websocket path: the failed start paused the
                # game, and without this broadcast the room stays on the loader.
                await ws_handler.broadcast_state()
            return _json_error(
                message,
                500,
                code=code,
                message_key=message_key,
                details=failure or None,
            )

        # Broadcast state to all connected players
        if ws_handler:
            await ws_handler.broadcast_state()

        response: dict[str, Any] = {"success": True, "phase": game_state.phase.value}
        if sudden_death_warning:  # Issue #827
            response["warnings"] = [sudden_death_warning]
            response["sudden_death_disabled"] = True
        return web.json_response(response)


class SetSuddenDeathView(BeatifyAdminView):
    """Toggle Sudden Death mode live during a game (Issue #827).

    The host flips Sudden Death on/off from the reveal-screen control bar.
    Turning it ON arms eliminations from the next round; turning it OFF stops
    further cuts (already-eliminated players stay out).
    """

    url = "/beatify/api/sudden-death"
    name = "beatify:api:sudden-death"
    # Match the other control-bar actions: auth handled in-handler so the
    # Companion-bypass path works (#1131).
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Set the live Sudden Death flag and rebroadcast state."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")

        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            return _json_error("Invalid JSON", 400, code="INVALID_REQUEST")

        enabled = bool(body.get("enabled", False))

        data = self.hass.data.get(DOMAIN, {})
        game_state = data.get("game")
        if not game_state or not game_state.game_id:
            return _json_error(
                "No active game",
                404,
                code="GAME_NOT_FOUND",
                message_key="NO_ACTIVE_GAME",
            )

        new_state = game_state.set_sudden_death(enabled)

        ws_handler = data.get("ws_handler")
        if ws_handler:
            await ws_handler.broadcast_state()

        return web.json_response({"success": True, "sudden_death_mode": new_state})


class GameStatusView(HomeAssistantView):
    """Check game status for player page."""

    url = "/beatify/api/game-status"
    name = "beatify:api:game-status"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        """Get game status."""
        from custom_components.beatify.server.serializers import (
            build_game_status_response,
            get_game_state,
        )

        game_id = request.query.get("game")
        game_state = get_game_state(self.hass)

        # #3794: set by the "Join again" button after the game stopped.
        rejoin = request.query.get("rejoin") == "1"
        return web.json_response(
            build_game_status_response(game_state, game_id, rejoin=rejoin)
        )
