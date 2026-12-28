"""Home Assistant Cast support for Beatify's read-only TV screen."""

from __future__ import annotations

import asyncio
import inspect
import logging
import secrets

from homeassistant.components import frontend, websocket_api
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceYAML
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.core import Context, callback
from homeassistant.helpers import entity_registry
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)
PATH = "beatify-tv"
MODULE = "/beatify/static/cards/beatify-tv.js"
KEY = "beatify_cast"
RETRY_SECONDS = 8
TIMEOUT_SECONDS = 30
HA_RECEIVER = "A078F6B0"
ZOOM_SIGNAL = "beatify_tv_zoom_"


@websocket_api.websocket_command({"type": "beatify/tv_mount"})
@websocket_api.require_admin
@callback
def tv_mount(hass, connection, msg):
    """Only newly mounted cards can acknowledge the pending attempt."""
    tv = hass.data.get(KEY)
    result = {"token": tv.token if tv else None}
    if tv and tv.launching:
        entry = entity_registry.async_get(hass).async_get(tv.launching)
        if entry:
            result.update(display=entry.id, **tv.display_settings(entry.id))
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({"type": "beatify/tv_zoom", "display": str})
@websocket_api.require_admin
@callback
def tv_zoom(hass, connection, msg):
    """Keep a mounted receiver on its original display across later launches."""
    tv = hass.data.get(KEY)
    if not tv:
        connection.send_error(msg["id"], "unavailable", "Beatify is unavailable")
        return
    display = msg["display"]

    @callback
    def push():
        connection.send_event(msg["id"], tv.display_settings(display))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, ZOOM_SIGNAL + display, push
    )
    connection.send_result(msg["id"])
    push()


@websocket_api.websocket_command({"type": "beatify/tv_ready", "token": str})
@websocket_api.require_admin
@callback
def tv_ready(hass, connection, msg):
    tv = hass.data.get(KEY)
    if tv and tv.token == msg["token"]:
        tv.ready.set()
    connection.send_result(msg["id"])


class BeatifyTV:
    """One dashboard per integration, with at most one pending launch."""

    def __init__(self, hass):
        self.hass = hass
        self.dashboard = self.resource = self.token = None
        self.ready = asyncio.Event()
        self.closed = False
        self.launching = None
        # Session preference per display. Reloading Beatify restores the join code.
        self.hidden_qr = set()
        self.zoom = {}
        self.zoom_store = Store(hass, 1, "beatify.tv_zoom")
        self.zoom_lock = asyncio.Lock()
        self.last_display = {}
        self.selection_store = Store(hass, 1, "beatify.last_display")
        self.selection_lock = asyncio.Lock()

    async def register(self, version):
        hass = self.hass
        lovelace = hass.data[LOVELACE_DATA]
        if PATH in lovelace.dashboards or frontend.async_panel_exists(hass, PATH):
            _LOGGER.warning(
                "Dashboard path %s already in use, skipping Beatify TV", PATH
            )
            return
        try:
            saved = await self.zoom_store.async_load() or {}
            self.zoom = {
                key: value
                for key, value in saved.items()
                if type(value) is int and 70 <= value <= 120
            }
        except Exception:
            _LOGGER.warning("Unable to load TV zoom settings", exc_info=True)
        try:
            selections = await self.selection_store.async_load()
            if isinstance(selections, dict):
                self.last_display = selections
        except Exception:
            _LOGGER.warning("Unable to load previous TV selections", exc_info=True)
        resources = lovelace.resources
        if not resources.loaded:
            await resources.async_load()
            resources.loaded = True
        url = f"{MODULE}?source=beatify&v={version}&controls=2"
        existing = next(
            (r for r in resources.async_items() if r["url"].split("?")[0] == MODULE),
            None,
        )
        if existing is None:
            if hasattr(resources, "async_create_item"):
                self.resource = await resources.async_create_item(
                    {"res_type": "module", "url": url}
                )
            else:
                self.resource = {"type": "module", "url": url}
                resources.async_items().append(self.resource)
        elif existing["url"].startswith(MODULE + "?source=beatify&"):
            self.resource = existing
            if existing["url"] != url and hasattr(resources, "async_update_item"):
                self.resource = await resources.async_update_item(
                    existing["id"], {"url": url}
                )

        if KEY not in hass.data:
            websocket_api.async_register_command(hass, tv_mount)
            websocket_api.async_register_command(hass, tv_ready)
            websocket_api.async_register_command(hass, tv_zoom)
        config = {
            "mode": "yaml",
            "icon": "mdi:television-play",
            "title": "Beatify TV",
            "show_in_sidebar": False,
            "require_admin": False,
            "filename": "custom_components/beatify/tv.yaml",
        }
        self.dashboard = LovelaceYAML(hass, PATH, config)
        lovelace.dashboards[PATH] = self.dashboard
        # Older frontends hide panels by omitting the sidebar title.
        register_panel = frontend.async_register_built_in_panel
        sidebar = {}
        if "show_in_sidebar" in inspect.signature(register_panel).parameters:
            sidebar = {
                "sidebar_title": config["title"],
                "show_in_sidebar": config["show_in_sidebar"],
            }
        register_panel(
            hass,
            "lovelace",
            frontend_url_path=PATH,
            **sidebar,
            sidebar_icon=config["icon"],
            require_admin=False,
            config={"mode": "yaml"},
        )
        hass.data[KEY] = self

    async def unregister(self):
        self.closed = True
        self.ready.set()
        if self.hass.data.get(KEY) is self:
            self.hass.data[KEY] = None  # WebSocket commands persist across reloads.
        lovelace = self.hass.data.get(LOVELACE_DATA)
        if not lovelace:
            return
        if (
            self.dashboard is not None
            and lovelace.dashboards.get(PATH) is self.dashboard
        ):
            del lovelace.dashboards[PATH]
            frontend.async_remove_panel(self.hass, PATH)
        resources = lovelace.resources
        if self.resource and self.resource in resources.async_items():
            if hasattr(resources, "async_delete_item"):
                await resources.async_delete_item(self.resource["id"])
            else:
                resources.async_items().remove(self.resource)
        self.resource = None

    def display_settings(self, display):
        """Send a complete snapshot on mount, reconnect and either control change."""
        return {
            "zoom": self.zoom.get(display, 100),
            "show_qr": display not in self.hidden_qr,
        }

    def set_qr_visible(self, player, visible):
        if self.closed or player not in [p["id"] for p in self.players()]:
            return "unavailable"
        display = entity_registry.async_get(self.hass).async_get(player).id
        if visible:
            self.hidden_qr.discard(display)
        else:
            self.hidden_qr.add(display)
        async_dispatcher_send(self.hass, ZOOM_SIGNAL + display)
        return "sent"

    def players(self, user_id=None):
        registry = entity_registry.async_get(self.hass)
        devices = {}
        for state in self.hass.states.async_all("media_player"):
            entry = registry.async_get(state.entity_id)
            if (
                not entry
                or entry.platform != "cast"
                or entry.hidden_by
                or state.state in ("unknown", "unavailable")
                or state.attributes.get("device_class") in ("speaker", "receiver")
            ):
                continue
            player = devices.setdefault(
                entry.device_id or state.entity_id,
                {
                    "id": state.entity_id,
                    "name": state.name,
                    **self.display_settings(entry.id),
                },
            )
            if user_id and self.last_display.get(user_id) == entry.id:
                player["selected"] = True
        return sorted(devices.values(), key=lambda item: item["name"].casefold())

    async def select_player(self, player, user_id):
        """Remember a host's choice without sending any command to the TV."""
        async with self.selection_lock:
            if self.closed or player not in [p["id"] for p in self.players()]:
                return "unavailable"
            display = entity_registry.async_get(self.hass).async_get(player).id
            if self.last_display.get(user_id) != display:
                updated = {**self.last_display, user_id: display}
                try:
                    await self.selection_store.async_save(updated)
                except Exception:
                    _LOGGER.exception("Unable to remember Beatify TV selection")
                    return "failed"
                self.last_display = updated
            return "sent"

    async def set_zoom(self, player, percent):
        """Store by registry ID so renaming a TV preserves its setting."""
        if not 70 <= percent <= 120:
            return "unsupported"
        async with self.zoom_lock:
            if self.closed or player not in [p["id"] for p in self.players()]:
                return "unavailable"
            display = entity_registry.async_get(self.hass).async_get(player).id
            updated = {**self.zoom, display: percent}
            try:
                await self.zoom_store.async_save(updated)
            except Exception:
                _LOGGER.exception("Unable to save Beatify TV zoom")
                return "failed"
            self.zoom = updated
            async_dispatcher_send(self.hass, ZOOM_SIGNAL + display)
            return "sent"

    async def control(self, player, action, user_id):
        """Only issue supported media commands to a selectable Cast display."""
        if self.closed or player not in [p["id"] for p in self.players()]:
            return "unavailable"
        state = self.hass.states.get(player)
        if not state:
            return "unavailable"
        commands = {
            "on": ("turn_on", MediaPlayerEntityFeature.TURN_ON),
            "off": ("turn_off", MediaPlayerEntityFeature.TURN_OFF),
            "stop": ("media_stop", MediaPlayerEntityFeature.STOP),
        }
        if action not in commands:
            return "unsupported"
        # A Lovelace receiver is an app, not a media stream. Quitting the
        # receiver is the Cast integration's supported way to stop it.
        if action == "stop" and state.attributes.get("app_id") == HA_RECEIVER:
            action = "off"
        service, feature = commands[action]
        if not (state.attributes.get("supported_features", 0) & feature):
            return "unsupported"
        if self.launching == player and action in ("stop", "off"):
            self.launching = None
            self.ready.set()  # Suppress the delayed show_lovelace_view retry.
        try:
            async with asyncio.timeout(10):
                await self.hass.services.async_call(
                    "media_player",
                    service,
                    {"entity_id": player},
                    blocking=True,
                    context=Context(user_id=user_id),
                )
        except Exception:
            _LOGGER.exception("Beatify could not run %s on %s", service, player)
            return "failed"
        return "sent"

    async def launch(self, player, user_id):
        if self.closed or player not in [p["id"] for p in self.players()]:
            return "unavailable"
        if self.token:
            return "busy"
        self.token = secrets.token_urlsafe()
        self.launching = player
        self.ready.clear()

        async def show():
            await self.hass.services.async_call(
                "cast",
                "show_lovelace_view",
                {"entity_id": player, "dashboard_path": PATH, "view_path": "game"},
                blocking=True,
                context=Context(user_id=user_id),
            )

        try:
            async with asyncio.timeout(TIMEOUT_SECONDS):
                await show()
                try:
                    await asyncio.wait_for(self.ready.wait(), RETRY_SECONDS)
                except TimeoutError:
                    state = self.hass.states.get(player)
                    # Never wake a stopped TV or interrupt a different app.
                    if (
                        not self.closed
                        and not self.ready.is_set()
                        and state
                        and state.state
                        in ("on", "idle", "playing", "paused", "buffering")
                        and state.attributes.get("app_id") == HA_RECEIVER
                    ):
                        await show()
                    await self.ready.wait()
                if self.closed:
                    return "unavailable"
                return "ready" if self.launching else "sent"
        except TimeoutError:
            return "timeout"
        except Exception:
            _LOGGER.exception("Could not cast Beatify to %s", player)
            return "failed"
        finally:
            self.launching = None
            self.token = None
