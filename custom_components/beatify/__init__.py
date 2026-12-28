"""
Custom integration to integrate Beatify with Home Assistant.

Beatify is a party game integration that works with Music Assistant
to play music guessing games.
"""

from __future__ import annotations

import functools
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from homeassistant.components.frontend import (
    async_register_built_in_panel,
    async_remove_panel,
)
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .analytics import AnalyticsStorage
from .const import (
    CONF_ALLOW_NON_ADMIN_HOST,
    CONF_ENABLE_COMPANION_AUTH_BYPASS,
    DEFAULT_ALLOW_NON_ADMIN_HOST,
    DEFAULT_ENABLE_COMPANION_AUTH_BYPASS,
    DOMAIN,
    ROUND_SUPERVISOR_INTERVAL_SECONDS,
)
from .game.playlist import (
    async_discover_playlists,
    async_ensure_playlist_directory,
)
from .game.state import GameState
from .ha_services import async_register_services, async_unregister_services
from .server import async_register_static_paths
from .server.views import (
    AdminView,
    AlbumArtView,
    AnalyticsPageView,
    AnalyticsView,
    BeatifyAuthCallbackView,
    BeatifyAuthRefreshView,
    CapabilitiesView,
    CastView,
    DashboardView,
    EndGameView,
    ForceResetView,
    GameStatusView,
    LauncherView,
    LightsView,
    PreviewLightsView,
    TtsEntitiesView,
    TtsTestView,
    NextPlaylistsView,
    PlayerView,
    PlaylistRequestsView,
    MixPlaylistView,
    SavePlaylistView,
    SwJsView,
    RematchGameView,
    SetSuddenDeathView,
    SongStatsView,
    StartGameplayView,
    UpdateLobbyView,
    StartGameView,
    StatsView,
    StatusView,
    BrowserTargetsView,
    SetupView,
    SpeakerVisibilityView,
    UsageView,
)
from .server.library_views import (
    LIBRARY_GAME_OUTPUT_STORE_KEY,
    LIBRARY_SETTINGS_STORE_KEY,
    LIBRARY_STORE_VERSION,
    LibraryPoolStatusView,
    LibraryPoolBuildView,
    LibraryPoolExportView,
    LibraryPoolRefreshView,
    LibraryPoolBackupView,
    LibraryRecentSongsView,
    LibrarySongCorrectView,
    LibrarySongLookupView,
    LibraryPoolRestoreView,
    LibrarySettingsView,
    LibraryPoolPreviewView,
    LibraryPlaylistResolveView,
    LibraryPlaylistGenerateView,
    LibraryMaPlaylistsView,
    LibraryMaPlaylistCheckView,
)
from .server.setup_state import clear_setup
from .server.websocket import BeatifyWebSocketHandler
from .server.ws_handlers._helpers import finalize_and_end
from .services.factories import ha_service_factories
from .services.playback import BrowserClientRegistry
from .services.stats import StatsService

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

# hass.data key (outside DOMAIN, so it survives async_unload_entry popping
# hass.data[DOMAIN]) guarding one-time HTTP route registration. aiohttp routes
# cannot be unregistered, so views/WS/static paths must be registered exactly
# once per HA run — re-registering on a config-entry reload would shadow the
# new handlers with stale duplicates (#1364).
_ROUTES_REGISTERED = f"{DOMAIN}_routes_registered"


def _read_manifest_version() -> str:
    """Read the integration version from manifest.json (executor-safe).

    Single source of truth for the version label shown in the admin footer
    and reported via /beatify/api/status. Replaces the previously-hardcoded
    `_VERSION` constant in server/base.py that drifted out of sync whenever
    the version-bump.yml workflow failed to run (#784).
    """
    manifest_path = Path(__file__).parent / "manifest.json"
    try:
        return json.loads(manifest_path.read_text(encoding="utf-8")).get(
            "version", "unknown"
        )
    except (OSError, ValueError):
        # Defensive: a malformed install shouldn't crash setup. The fallback
        # value is also what _get_version() returns when hass.data isn't yet
        # populated, so this stays consistent.
        return "unknown"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Beatify from a config entry."""
    _LOGGER.debug("Setting up Beatify integration")

    # hass.data[DOMAIN] is assigned wholesale below once discovery + game
    # infrastructure are built, so an early setdefault here is redundant (#1402
    # B6). The only reader before that assignment is _read_manifest_version,
    # which doesn't touch hass.data.

    # Read version from manifest.json once at setup (#784). Done in executor
    # because HA 2026.2+ flags blocking I/O at module level — but doing it
    # here at setup time, off the event loop, keeps things clean.
    version = await hass.async_add_executor_job(_read_manifest_version)
    _LOGGER.debug("Beatify version: %s", version)

    # Ensure playlist directory exists
    playlist_dir = await async_ensure_playlist_directory(hass)

    # Warm the playlist discovery memo (#2716). The result is deliberately not
    # stored in hass.data: every consumer rediscovers from scratch — the status
    # view calls async_discover_playlists itself on each request — so a stored
    # copy would only go stale. The memo this call fills is the real effect.
    # The companion async_get_media_players call that used to sit here fed
    # nothing but the log line and was dropped with it.
    playlists = await async_discover_playlists(hass)

    _LOGGER.info("Found %d playlists", len(playlists))

    # Initialize game state. #2638: this is the composition root — the only
    # place that decides the game's outputs are Home-Assistant-backed. The
    # domain package itself never names a concrete service class, which is what
    # makes GameState constructible (and testable) without hass.
    # The pages that play audio when a browser is the speaker. Shared by the
    # WebSocket handler (which registers them) and the factories (which play
    # on them), so it is built before either.
    browser_clients = BrowserClientRegistry()
    game_state = GameState(
        service_factories=ha_service_factories(hass, browser_clients=browser_clients)
    )
    game_state.set_hass(hass)

    # Initialize stats service (Story 14.4)
    stats_service = StatsService(hass)
    await stats_service.load()
    _LOGGER.debug(
        "Stats service initialized: %d games played", stats_service.games_played
    )

    # Initialize analytics storage (Story 19.1)
    analytics = AnalyticsStorage(hass)
    await analytics.load()
    _LOGGER.debug("Analytics initialized: %d games recorded", analytics.total_games)

    # Connect analytics to stats service for unified data collection
    stats_service.set_analytics(analytics)

    # Connect stats service to game state for performance tracking (Story 14.4)
    game_state.set_stats_service(stats_service)

    # Initialize WebSocket handler
    ws_handler = BeatifyWebSocketHandler(hass, browser_clients=browser_clients)

    # Set up round end callback for timer expiry (Story 4.5)
    # #3306: broadcast_round_end also fires ``beatify_round_revealed``.
    game_state.set_round_end_callback(ws_handler.broadcast_round_end)

    # #1753: wire the terminal game-end one-shot so the unattended REVEAL
    # auto-advance final round records stats + runs the podium ceremony through
    # the same claim as the admin sockets (no double record / double podium TTS).
    game_state.set_game_end_callback(
        functools.partial(finalize_and_end, ws_handler, game_state)
    )

    # Set up metadata update callback for fast transitions (Issue #42)
    game_state.set_metadata_update_callback(ws_handler.broadcast_metadata_update)
    # #3604: slow / failed song-start hint on the REVEAL view.
    game_state.set_song_start_notice_callback(ws_handler.broadcast_song_start_notice)

    # Connect analytics to websocket handler for error recording (Story 19.1)
    ws_handler.set_analytics(analytics)

    # #2638: the admin spectator socket belongs to the WebSocket handler now.
    # A game teardown/rebuild used to null it inside _reset_game_internals; the
    # reset callback fires at that same point so the timing is unchanged.
    game_state.register_reset_callback(ws_handler.clear_admin_socket)

    # #1357: Companion auth-bypass opt-in. Read once at setup; the auth helper
    # in server/companion_auth.py reads this live from hass.data per request,
    # so the options-update listener below can flip it without a full reload.
    companion_auth_bypass_enabled = entry.options.get(
        CONF_ENABLE_COMPANION_AUTH_BYPASS, DEFAULT_ENABLE_COMPANION_AUTH_BYPASS
    )
    # #3723: host-permission opt-in, same live-read pattern as the bypass.
    allow_non_admin_host = entry.options.get(
        CONF_ALLOW_NON_ADMIN_HOST, DEFAULT_ALLOW_NON_ADMIN_HOST
    )

    # Store game infrastructure. #2716 dropped "entry_id", "media_players" and
    # "playlists" from this dict: nothing ever read them. build_status_response
    # is the only consumer of such lists and takes them as parameters from a
    # fresh discovery in the status view, not from here.
    hass.data[DOMAIN] = {
        "version": version,  # #784 — single source of truth from manifest.json
        "playlist_dir": str(playlist_dir),
        "game": game_state,
        "ws_handler": ws_handler,
        "browser_clients": browser_clients,
        "stats": stats_service,
        "analytics": analytics,
        "companion_auth_bypass_enabled": companion_auth_bypass_enabled,
        "allow_non_admin_host": allow_non_admin_host,
    }

    # #1357: refresh the bypass flag in place when the options change. No full
    # reload is needed — companion_auth.py reads hass.data live per request.
    entry.async_on_unload(entry.add_update_listener(_async_update_options))

    # #1865: server-side round backstop. The round timer is a single asyncio
    # task owned by the round; if it is cancelled, raises, or blocks in the
    # time-up announcement, nothing on the server notices and the game sits on
    # PLAYING. The only rescue was a countdown running in a player's browser,
    # which a TV-only setup or a locked phone does not provide.
    #
    # This tick is deliberately owned by the config entry rather than by the
    # game: it must outlive whatever went wrong inside the round. It runs for
    # the life of the entry and costs a phase comparison when no round is in
    # flight, which is cheaper than starting and stopping it around games —
    # and the start/stop wiring would itself be something that can fail to run.
    entry.async_on_unload(
        async_track_time_interval(
            hass,
            functools.partial(_async_supervise_round, hass),
            timedelta(seconds=ROUND_SUPERVISOR_INTERVAL_SECONDS),
        )
    )

    # Issue #441: Forward sensor and binary_sensor platforms
    await hass.config_entries.async_forward_entry_setups(
        entry, ["sensor", "binary_sensor"]
    )

    # Register HTTP views, the WebSocket route, and static paths exactly ONCE
    # per HA run (#1364). aiohttp's router cannot unregister resources, and its
    # dispatcher resolves to the FIRST matching resource — so re-registering on
    # a config-entry reload (unload + setup) would leave stale handlers serving
    # while the freshly-wired game state's callbacks point at the new, empty
    # handler. All views resolve their state from hass.data at request time, and
    # the WS route below dispatches to the *current* handler in hass.data, so a
    # single registration keeps working across reloads.
    if not hass.data.get(_ROUTES_REGISTERED):
        hass.http.register_view(AdminView(hass))
        hass.http.register_view(LauncherView(hass))
        # Safari 18 /auth/token workaround — server-side OAuth handling, the
        # frontend never POSTs to auth endpoints (rc15+).
        hass.http.register_view(BeatifyAuthCallbackView(hass))
        hass.http.register_view(BeatifyAuthRefreshView(hass))
        hass.http.register_view(StatusView(hass))
        hass.http.register_view(BrowserTargetsView(hass))
        hass.http.register_view(CapabilitiesView(hass))
        hass.http.register_view(SetupView(hass))  # #1663 — server-side setup flag
        hass.http.register_view(SpeakerVisibilityView(hass))  # #3537
        hass.http.register_view(LightsView(hass))  # Issue #331
        hass.http.register_view(AlbumArtView(hass))  # Issue #933 — remote album art
        hass.http.register_view(PreviewLightsView(hass))  # Issue #408
        hass.http.register_view(TtsEntitiesView(hass))  # Issue #1073
        hass.http.register_view(TtsTestView(hass))
        hass.http.register_view(StartGameView(hass))
        hass.http.register_view(StartGameplayView(hass))
        hass.http.register_view(UpdateLobbyView(hass))
        # Crate Digger endpoints
        hass.http.register_view(LibraryPoolStatusView(hass))
        hass.http.register_view(LibraryPoolBuildView(hass))
        hass.http.register_view(LibraryPoolExportView(hass))
        hass.http.register_view(LibraryPoolRefreshView(hass))
        hass.http.register_view(LibraryPoolBackupView(hass))
        hass.http.register_view(LibraryRecentSongsView(hass))
        hass.http.register_view(LibrarySongLookupView(hass))
        hass.http.register_view(LibrarySongCorrectView(hass))
        hass.http.register_view(LibraryPoolRestoreView(hass))
        hass.http.register_view(LibrarySettingsView(hass))
        hass.http.register_view(LibraryPoolPreviewView(hass))
        hass.http.register_view(LibraryPlaylistResolveView(hass))
        hass.http.register_view(LibraryPlaylistGenerateView(hass))
        hass.http.register_view(LibraryMaPlaylistsView(hass))  # #2939
        hass.http.register_view(LibraryMaPlaylistCheckView(hass))  # #2939
        hass.http.register_view(SetSuddenDeathView(hass))  # Issue #827
        hass.http.register_view(EndGameView(hass))
        hass.http.register_view(
            ForceResetView(hass)
        )  # #777 follow-up — stuck-state escape hatch
        hass.http.register_view(RematchGameView(hass))  # Issue #108
        hass.http.register_view(PlayerView(hass))
        hass.http.register_view(
            SwJsView(hass)
        )  # #780 — SW at /beatify/sw.js for /beatify/ scope
        hass.http.register_view(GameStatusView(hass))
        hass.http.register_view(DashboardView(hass))
        hass.http.register_view(CastView(hass))
        hass.http.register_view(StatsView(hass))
        hass.http.register_view(AnalyticsView(hass))
        hass.http.register_view(AnalyticsPageView(hass))
        hass.http.register_view(SongStatsView(hass))  # Story 19.7
        hass.http.register_view(PlaylistRequestsView(hass))  # Story 44
        hass.http.register_view(SavePlaylistView(hass))  # #1057
        hass.http.register_view(NextPlaylistsView(hass))  # #2648
        hass.http.register_view(MixPlaylistView(hass))  # #1538 — Smart Playlist Mixer
        hass.http.register_view(UsageView(hass))  # v3.3 Playlist Hub local stats

        # Register WebSocket endpoint via a stable dispatch closure that
        # resolves the *current* handler from hass.data at call time (#1364).
        # Binding ws_handler.handle directly would pin the route to the handler
        # created in THIS setup; after a reload the new game state's callbacks
        # would target a new handler while clients kept landing in the old one's
        # (now empty) connection set, freezing round-end broadcasts.
        async def _ws_dispatch(request):
            handler = hass.data.get(DOMAIN, {}).get("ws_handler")
            if handler is None:
                from aiohttp import web  # noqa: PLC0415

                return web.Response(status=503, text="Beatify not ready")
            return await handler.handle(request)

        hass.http.app.router.add_get("/beatify/ws", _ws_dispatch)

        # Register static file paths
        await async_register_static_paths(hass)

        hass.data[_ROUTES_REGISTERED] = True
        _LOGGER.debug("Beatify HTTP routes registered (once per HA run)")
    else:
        _LOGGER.debug(
            "Beatify HTTP routes already registered this HA run — skipping "
            "re-registration on reload (#1364)"
        )

    # #3306: pause / resume / next round / end game as Home Assistant actions,
    # so an automation (the doorbell) can drive the game. Admin-only for user
    # calls; see ha_services.py for the rule.
    async_register_services(hass)

    # Cast is optional. A missing Lovelace installation must not block hosting.
    try:
        from .cast import BeatifyTV

        tv = BeatifyTV(hass)
        entry.async_on_unload(tv.unregister)
        await tv.register(version)
    except Exception:
        _LOGGER.warning(
            "Beatify TV unavailable. Browser dashboard still enabled", exc_info=True
        )

    # Register sidebar panel (Story 10.3)
    # Points to launcher page which opens game in a new tab (fullscreen, no HA chrome)
    async_register_built_in_panel(
        hass,
        component_name="iframe",
        sidebar_title="Beatify",
        sidebar_icon="mdi:music-circle",
        frontend_url_path="beatify",
        config={"url": "/beatify/launcher"},
        require_admin=False,
    )
    _LOGGER.debug("Beatify sidebar panel registered")

    _LOGGER.info("Beatify integration setup complete")
    return True


async def _async_supervise_round(
    hass: HomeAssistant, _now: datetime | None = None
) -> None:
    """Periodic tick: end a round whose own timer failed to end it (#1865).

    Resolves the game from ``hass.data`` on every tick rather than closing over
    it, so a config-entry reload that swaps in a fresh ``GameState`` cannot
    leave this driving the old one.

    Errors are swallowed with a log. ``async_track_time_interval`` keeps firing
    after a raising callback, but a round that is already stuck should not also
    be producing an unhandled-exception traceback every two seconds.
    """
    domain_data = hass.data.get(DOMAIN)
    if not isinstance(domain_data, dict):
        return
    game_state = domain_data.get("game")
    if game_state is None:
        return
    try:
        await game_state.force_end_round_if_overdue()
    except Exception:  # noqa: BLE001
        _LOGGER.warning("Round backstop failed to end an overdue round", exc_info=True)


async def _async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Refresh in-place state when the integration options change (#1357).

    Mirrors the ``enable_companion_auth_bypass`` and ``allow_non_admin_host``
    (#3723) toggles into ``hass.data[DOMAIN]``. The auth helpers read those
    values live per request, so flipping an option takes effect immediately
    without reloading the entry.
    """
    domain_data = hass.data.get(DOMAIN)
    if not isinstance(domain_data, dict):
        return
    domain_data["companion_auth_bypass_enabled"] = entry.options.get(
        CONF_ENABLE_COMPANION_AUTH_BYPASS, DEFAULT_ENABLE_COMPANION_AUTH_BYPASS
    )
    domain_data["allow_non_admin_host"] = entry.options.get(
        CONF_ALLOW_NON_ADMIN_HOST, DEFAULT_ALLOW_NON_ADMIN_HOST
    )
    _LOGGER.debug(
        "Beatify options updated: companion_auth_bypass_enabled=%s "
        "allow_non_admin_host=%s",
        domain_data["companion_auth_bypass_enabled"],
        domain_data["allow_non_admin_host"],
    )


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    _LOGGER.debug("Unloading Beatify integration")

    # Issue #441: Unload sensor and binary_sensor platforms.
    # Issue #1392: gate cleanup on the platform-unload result and propagate it.
    # If a platform unload fails, leave the panel and hass.data[DOMAIN] in place
    # so HA does not treat the entry as fully unloaded while entities (and their
    # _game_state callbacks) still exist.
    unload_ok = await hass.config_entries.async_unload_platforms(
        entry, ["sensor", "binary_sensor"]
    )

    if unload_ok:
        # #3306: the actions resolve the game from hass.data, which is popped
        # below — remove them with it rather than leave them answering
        # "no active game" for an unloaded integration.
        async_unregister_services(hass)

        # Remove sidebar panel (Story 10.3)
        try:
            async_remove_panel(hass, "beatify")
            _LOGGER.debug("Beatify sidebar panel removed")
        except KeyError:
            _LOGGER.debug("Beatify sidebar panel was not registered, skipping removal")

        # #1391: tear down the live game infrastructure BEFORE popping hass.data,
        # otherwise running game tasks/timers and open WebSockets keep operating on
        # an orphaned GameState/handler (and race a fresh GameState after reload —
        # two timers driving one media player). Best-effort so a teardown error here
        # never blocks the unload.
        domain_data = hass.data.get(DOMAIN, {})
        game_state = domain_data.get("game")
        if game_state is not None:
            try:
                game_state.async_shutdown()
            except Exception:  # noqa: BLE001
                _LOGGER.warning(
                    "Error shutting down game state on unload", exc_info=True
                )
        ws_handler = domain_data.get("ws_handler")
        if ws_handler is not None:
            try:
                await ws_handler.async_close_all()
            except Exception:  # noqa: BLE001
                _LOGGER.warning(
                    "Error closing WebSocket connections on unload", exc_info=True
                )

        # Clean up domain data
        if DOMAIN in hass.data:
            domain_data = hass.data.pop(DOMAIN)
            # Flush any pending debounced analytics error save before teardown (#1388)
            analytics = domain_data.get("analytics")
            if analytics is not None:
                await analytics.async_shutdown()
            # Flush any pending debounced per-round stats save before teardown (#1708)
            stats = domain_data.get("stats")
            if stats is not None:
                await stats.async_shutdown()

        _LOGGER.info("Beatify integration unloaded")
    else:
        _LOGGER.warning(
            "Beatify platform unload failed; leaving panel and domain data in place"
        )

    return unload_ok


def _remove_persisted_files(hass: HomeAssistant) -> list[str]:
    """Delete Beatify's files under ``config/beatify`` (blocking I/O).

    Returns the names that existed and were removed, for the log line.
    """
    removed: list[str] = []
    if clear_setup(hass):
        removed.append("setup.json")
    reports = Path(hass.config.path("beatify")) / "data_quality_reports.json"
    try:
        if reports.exists():
            reports.unlink()
            removed.append("data_quality_reports.json")
    except OSError:
        _LOGGER.warning("Could not delete %s during removal", reports, exc_info=True)
    return removed


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop everything Beatify persisted outside the config entry (#2263).

    Home Assistant deletes the config entry itself, but anything an integration
    wrote elsewhere is its own responsibility. Beatify persists in three places:

    * ``config/beatify/setup.json`` — the host's speaker and game-mode picks
      (#1663), so a second device can re-hydrate a finished setup.
    * ``config/beatify/data_quality_reports.json`` — player-reported wrong years.
    * two HA ``Store`` keys holding the Crate Digger library settings.

    None of it was cleaned up before, so removing and re-adding the integration
    handed the fresh install the old speaker entity ids. @proffalken hit exactly
    that: speakers he had since deleted were still assigned, the game refused to
    start, and the in-app reset that clears the blob is unreachable when no game
    can start. Reported in #2263.

    Deliberately best-effort: a failure here must not leave the entry
    half-removed, so every step logs and continues.
    """
    _LOGGER.info("Removing Beatify integration, clearing persisted state")

    try:
        removed = await hass.async_add_executor_job(_remove_persisted_files, hass)
        if removed:
            _LOGGER.info("Removed persisted files: %s", ", ".join(removed))
    except Exception:  # noqa: BLE001
        _LOGGER.warning("Could not clear persisted files on removal", exc_info=True)

    for key in (
        LIBRARY_SETTINGS_STORE_KEY,
        LIBRARY_GAME_OUTPUT_STORE_KEY,
        "beatify.tv_zoom",
        "beatify.last_display",
    ):
        try:
            await Store(hass, LIBRARY_STORE_VERSION, key).async_remove()
        except Exception:  # noqa: BLE001
            _LOGGER.warning("Could not remove Store %s on removal", key, exc_info=True)
