"""Exercise Cast lifecycle without a running Home Assistant or Chromecast."""

import asyncio
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, create_autospec, patch

import pytest


@pytest.fixture
def cast():
    def identity(func):
        return func

    frontend = Mock()
    frontend.async_panel_exists.return_value = False
    ws = Mock(
        websocket_command=lambda schema: identity,
        require_admin=Mock(side_effect=identity),
    )
    stores = {}

    def store(hass, version, key):
        if key not in stores:
            stores[key] = NS(
                async_load=AsyncMock(return_value={}), async_save=AsyncMock()
            )
        return stores[key]

    listeners = {}

    def connect(hass, signal, push):
        listeners[signal] = push
        return lambda: listeners.pop(signal)

    def dispatch(hass, signal, *args):
        if signal in listeners:
            listeners[signal](*args)

    modules = {
        "homeassistant.helpers.storage": NS(Store=store),
        "homeassistant.helpers.dispatcher": NS(
            async_dispatcher_connect=connect, async_dispatcher_send=dispatch
        ),
        "homeassistant.components": NS(frontend=frontend, websocket_api=ws),
        "homeassistant.components.lovelace.const": NS(LOVELACE_DATA="lovelace"),
        "homeassistant.components.lovelace.dashboard": NS(LovelaceYAML=Mock()),
        "homeassistant.components.media_player": NS(
            MediaPlayerEntityFeature=NS(TURN_ON=128, TURN_OFF=256, STOP=4096)
        ),
        "homeassistant.core": NS(Context=NS, callback=identity),
        "homeassistant.helpers": NS(entity_registry=NS(async_get=lambda h: h.registry)),
    }
    with patch.dict(sys.modules, modules):
        api = runpy.run_path(
            str(Path(__file__).parents[2] / "custom_components/beatify/cast.py")
        )
    assert {call.args[0].__name__ for call in ws.require_admin.call_args_list} == {
        "tv_mount",
        "tv_zoom",
        "tv_ready",
    }
    items = []
    ll = NS(dashboards={}, resources=NS(loaded=True, async_items=lambda: items))
    states = {}
    registry = {}
    for name in ("tv", "speaker", "other", "hidden", "offline", "duplicate"):
        key = "media_player." + name
        states[key] = NS(
            entity_id=key,
            name=name,
            attributes={"app_id": "A078F6B0", "supported_features": 128 | 256},
            state="unavailable" if name == "offline" else "idle",
        )
        registry[key] = NS(
            id="registry-" + name,
            platform="other" if name == "other" else "cast",
            hidden_by=name == "hidden",
            device_id="tv" if name == "duplicate" else name,
        )
    states["media_player.speaker"].attributes["device_class"] = "speaker"
    hass = NS(
        data={"lovelace": ll},
        registry=NS(async_get=registry.get),
        services=NS(async_call=AsyncMock()),
        states=NS(async_all=lambda domain: states.values(), get=states.get),
    )
    tv = api["BeatifyTV"](hass)
    tv.launch.__globals__.update(RETRY_SECONDS=0.005, TIMEOUT_SECONDS=0.15)
    return NS(tv=tv, ll=ll, items=items, ws=ws, hass=hass, api=api)


@pytest.mark.parametrize("legacy", [False, True])
def test_hidden_tv_panel_keeps_cast_path(cast, legacy):
    def modern(hass, component, *, show_in_sidebar=True, **kwargs):
        pass

    def older(hass, component, *, sidebar_title=None, **kwargs):
        pass

    register = create_autospec(older if legacy else modern)
    cast.api["frontend"].async_register_built_in_panel = register
    asyncio.run(cast.tv.register("1"))
    panel = register.call_args.kwargs
    assert panel["frontend_url_path"] == "beatify-tv"
    assert cast.api["LovelaceYAML"].call_args.args[2]["show_in_sidebar"] is False
    if legacy:
        assert panel.get("sidebar_title") is None
        assert "show_in_sidebar" not in panel
    else:
        assert panel["show_in_sidebar"] is False


def test_registration_and_reload(cast):
    async def check():
        for _ in range(2):
            tv = cast.api["BeatifyTV"](cast.hass)
            await tv.register("1")
            assert cast.ll.dashboards["beatify-tv"] is tv.dashboard
            assert len(cast.items) == 1
            await tv.unregister()
            assert not cast.items and not cast.ll.dashboards
        assert cast.ws.async_register_command.call_count == 3
        cast.ll.dashboards["beatify-tv"] = "mine"
        await cast.tv.register("1")
        await cast.tv.unregister()
        assert cast.ll.dashboards["beatify-tv"] == "mine"

    asyncio.run(check())


def test_retry_and_real_confirmation(cast):
    async def check():
        tv = cast.tv
        await tv.register("1")
        assert tv.players() == [
            {"name": "tv", "id": "media_player.tv", "zoom": 100, "show_qr": True}
        ]
        assert await tv.launch("media_player.other", "user") == "unavailable"
        call = cast.hass.services.async_call
        task = asyncio.create_task(tv.launch("media_player.tv", "user"))
        await asyncio.sleep(0)
        assert await tv.launch("media_player.tv", "user") == "busy"
        conn = Mock()
        cast.api["tv_mount"](cast.hass, conn, {"id": 1})
        token = conn.send_result.call_args.args[1]["token"]
        cast.api["tv_ready"](cast.hass, conn, {"id": 2, "token": "old"})
        await asyncio.sleep(0.025)
        assert call.await_count == 2 and not task.done()
        assert call.await_args.args == (
            "cast",
            "show_lovelace_view",
            {
                "entity_id": "media_player.tv",
                "dashboard_path": "beatify-tv",
                "view_path": "game",
            },
        )
        cast.api["tv_ready"](cast.hass, conn, {"id": 3, "token": token})
        assert await task == "ready" and tv.token is None

    asyncio.run(check())


def test_switched_app_and_unload(cast):
    async def check():
        tv = cast.tv
        await tv.register("1")
        cast.hass.states.get("media_player.tv").attributes["app_id"] = "another"
        assert await tv.launch("media_player.tv", "user") == "timeout"
        assert cast.hass.services.async_call.await_count == 1
        task = asyncio.create_task(tv.launch("media_player.tv", "user"))
        await asyncio.sleep(0)
        await tv.unregister()
        assert await task == "unavailable"

    asyncio.run(check())


@pytest.mark.parametrize(
    ("action", "service"),
    [("on", "turn_on"), ("off", "turn_off"), ("stop", "turn_off")],
)
def test_cast_controls(cast, action, service):
    player = "media_player.tv"
    assert asyncio.run(cast.tv.control(player, action, "host")) == "sent"
    call = cast.hass.services.async_call
    assert call.await_args.args == ("media_player", service, {"entity_id": player})
    assert call.await_args.kwargs["context"].user_id == "host"


def test_media_stop_and_unsupported_commands(cast):
    async def check():
        player = "media_player.tv"
        attrs = cast.hass.states.get(player).attributes
        attrs["app_id"] = "regular-media"
        assert await cast.tv.control(player, "stop", "host") == "unsupported"
        assert await cast.tv.control(player, "play_media", "host") == "unsupported"
        assert (
            await cast.tv.control("media_player.other", "off", "host") == "unavailable"
        )
        call = cast.hass.services.async_call
        call.assert_not_awaited()
        attrs["supported_features"] |= 4096
        assert await cast.tv.control(player, "stop", "host") == "sent"
        assert call.await_args.args[1] == "media_stop"

    asyncio.run(check())


@pytest.mark.parametrize("action", ["stop", "off"])
def test_interrupt_suppresses_retry(cast, action):
    async def check():
        player = "media_player.tv"
        task = asyncio.create_task(cast.tv.launch(player, "host"))
        await asyncio.sleep(0)
        assert await cast.tv.control(player, action, "host") == "sent"
        assert await task != "ready"
        assert [c.args[1] for c in cast.hass.services.async_call.await_args_list] == [
            "show_lovelace_view",
            "turn_off",
        ]

    asyncio.run(check())


def test_zoom_is_live_per_tv_and_restored_after_reload(cast):
    async def check():
        tv = cast.tv
        await tv.register("1")
        player = "media_player.tv"
        other = "media_player.duplicate"
        cast.hass.registry.async_get(other).device_id = "second-tv"
        assert await tv.set_zoom(player, 90) == "sent"
        task = asyncio.create_task(tv.launch(player, "host"))
        await asyncio.sleep(0)
        conn = Mock(subscriptions={})
        cast.api["tv_mount"](cast.hass, conn, {"id": 1})
        mount = conn.send_result.call_args.args[1]
        assert mount["zoom"] == 90
        cast.api["tv_zoom"](cast.hass, conn, {"id": 2, "display": mount["display"]})
        conn.send_event.assert_called_once_with(2, {"zoom": 90, "show_qr": True})
        cast.api["tv_ready"](cast.hass, conn, {"id": 3, "token": mount["token"]})
        assert await task == "ready"
        assert await tv.set_zoom(other, 110) == "sent"
        assert conn.send_event.call_count == 1
        assert await tv.set_zoom(player, 85) == "sent"
        conn.send_event.assert_called_with(2, {"zoom": 85, "show_qr": True})
        assert tv.set_qr_visible(player, False) == "sent"
        conn.send_event.assert_called_with(2, {"zoom": 85, "show_qr": False})
        assert tv.display_settings("registry-duplicate")["show_qr"]
        assert tv.set_qr_visible(player, True) == "sent"
        conn.send_event.assert_called_with(2, {"zoom": 85, "show_qr": True})
        conn.subscriptions[2]()
        conn.send_event.reset_mock()
        await tv.unregister()
        tv.zoom_store.async_load.return_value = (
            tv.zoom_store.async_save.await_args.args[0]
        )
        restored = cast.api["BeatifyTV"](cast.hass)
        await restored.register("1")
        assert {p["id"]: p["zoom"] for p in restored.players()} == {
            player: 85,
            other: 110,
        }
        assert await restored.set_zoom(player, 100) == "sent"
        conn.send_event.assert_not_called()

    asyncio.run(check())


def test_zoom_rejects_invalid_values_and_failed_writes(cast):
    async def check():
        tv = cast.tv
        assert await tv.set_zoom("media_player.tv", 69) == "unsupported"
        assert await tv.set_zoom("media_player.tv", 121) == "unsupported"
        assert await tv.set_zoom("media_player.other", 100) == "unavailable"
        tv.zoom_store.async_save.assert_not_awaited()
        tv.zoom_store.async_save.side_effect = OSError()
        assert await tv.set_zoom("media_player.tv", 91) == "failed"
        assert tv.players()[0]["zoom"] == 100

    asyncio.run(check())


def test_last_tv_per_host_survives_reload_and_offline_fallback(cast):
    async def check():
        tv = cast.tv
        await tv.register("1")
        first, second = "media_player.tv", "media_player.duplicate"
        cast.hass.registry.async_get(second).device_id = "second-tv"
        assert await tv.select_player("media_player.other", "a") == "unavailable"
        assert await tv.select_player(first, "a") == "sent"
        assert await tv.select_player(second, "b") == "sent"
        await tv.unregister()
        tv.selection_store.async_load.return_value = (
            tv.selection_store.async_save.await_args.args[0]
        )
        restored = cast.api["BeatifyTV"](cast.hass)
        await restored.register("1")

        def selected(user):
            return [p["id"] for p in restored.players(user) if p.get("selected")]

        assert selected("a") == [first]
        assert selected("b") == [second]
        assert selected("c") == []
        cast.hass.states.get(first).state = "unavailable"
        assert selected("a") == []
        assert restored.players("a")[0]["id"] == second
        cast.hass.states.get(first).state = "idle"
        assert selected("a") == [first]
        assert await restored.select_player(second, "a") == "sent"
        assert selected("a") == [second]
        cast.hass.services.async_call.assert_not_awaited()

    asyncio.run(check())


async def test_cast_view_is_admin_only(cast):
    from custom_components.beatify.server.stats_views import CastView

    await cast.tv.register("1")
    cast.hass.services.has_service = Mock(return_value=True)
    view = CastView(cast.hass)
    user = NS(id="host", is_admin=False)
    request = NS(get=lambda key: user, method="GET", headers={}, query={})
    assert view.requires_auth
    assert (await view.get(request)).status == 403
    user.is_admin = True
    request.headers["Sec-Fetch-Site"] = "cross-site"
    assert (await view.get(request)).status == 403
    request.headers.clear()
    assert "media_player.tv" in (await view.get(request)).text
    request.method = "POST"
    request.query = {"entity_id": "media_player.tv", "action": "select"}
    assert "sent" in (await view.post(request)).text
    cast.hass.services.async_call.assert_not_called()
    request.query.update(action="zoom", percent="invalid")
    assert (await view.post(request)).status == 400
    request.query.update(percent="85")
    assert "sent" in (await view.post(request)).text
    assert cast.tv.players("host")[0]["zoom"] == 85
    request.query.update(action="hide_qr")
    user.is_admin = False
    assert (await view.post(request)).status == 403
    assert cast.tv.players("host")[0]["show_qr"]
    user.is_admin = True
    assert "sent" in (await view.post(request)).text
    assert not cast.tv.players("host")[0]["show_qr"]
    request.query.update(action="start")
    cast.tv.launch = AsyncMock(return_value="ready")
    assert "ready" in (await view.post(request)).text
    cast.tv.launch.assert_awaited_once_with("media_player.tv", "host")


async def test_only_cast_dashboard_allows_receiver(monkeypatch):
    from custom_components.beatify.server import stats_views

    monkeypatch.setattr(stats_views, "_get_html", AsyncMock(return_value="page"))
    monkeypatch.setattr(
        stats_views, "async_apply_cache_tokens", AsyncMock(return_value="page")
    )
    monkeypatch.setattr(stats_views, "_apply_html_lang", lambda text, hass: text)
    for query in ({}, {"cast": "1"}):
        response = await stats_views.DashboardView(Mock()).get(NS(query=query))
        policy = response.headers.get("Content-Security-Policy", "")
        assert ("https://cast.home-assistant.io" in policy) == bool(query)
