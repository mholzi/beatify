/**
 * Beatify Dashboard - Spectator Display (Story 10.4)
 * Read-only observer that connects to WebSocket and displays game state
 */
(function() {
    'use strict';

    // Alias BeatifyUtils for convenience
    var utils = window.BeatifyUtils || {};
    var debug = utils.debug || function() {};

    // View elements
    var loadingView = document.getElementById('dashboard-loading');
    var startingView = document.getElementById('dashboard-starting');  // #1287 cold-start vinyl loader
    var noGameView = document.getElementById('dashboard-no-game');
    var lobbyView = document.getElementById('dashboard-lobby');
    var playingView = document.getElementById('dashboard-playing');
    var revealView = document.getElementById('dashboard-reveal');
    var endView = document.getElementById('dashboard-end');
    var pausedView = document.getElementById('dashboard-paused');

    // All views array for showView helper
    var allViews = [loadingView, startingView, noGameView, lobbyView, playingView, revealView, endView, pausedView];

    // WebSocket connection
    var ws = null;
    var reconnectAttempts = 0;
    // #1398: the dashboard is a passive, read-only always-on TV display. It must
    // reconnect FOREVER (capped backoff), never giving up — a router reboot or
    // HA restart longer than the old ~8 min / 20-attempt cap used to brick the
    // screen until someone physically woke the tab (visibilitychange never fires
    // on an always-on TV). There is intentionally no max-attempt cap any more.
    // #1397: guards the pending exponential-backoff reconnect timer. An
    // out-of-band reconnect (visibilitychange) cancels it before opening its
    // own socket — otherwise the backoff timer fires later and opens a second
    // parallel WebSocket (double renders + reconnect storm). Falls back to a
    // tiny inline shim if utils.js failed to load.
    var reconnectGuard = (utils.createReconnectGuard && utils.createReconnectGuard()) || (function() {
        var t = null;
        return {
            schedule: function(fn, d) { if (t !== null) { clearTimeout(t); } t = setTimeout(function() { t = null; fn(); }, d); },
            cancel: function() { if (t !== null) { clearTimeout(t); t = null; } },
            isPending: function() { return t !== null; }
        };
    })();
    var MAX_RECONNECT_DELAY_MS = 30000;

    // State tracking
    var countdownInterval = null;
    var lastQRCodeUrl = {};
    // Issue #827: dedup key for the full-bleed "OUT" takeover so it only fires
    // once per elimination (re-renders / re-broadcasts of the same REVEAL must
    // not re-trigger it). Format: "<round>:<joined names>".
    var sdLastOutKey = null;
    // #2721: same dedup shape as sdLastOutKey — a REVEAL re-broadcast must not
    // replay the halftime takeover.
    var comebackLastKey = null;
    var comebackTimer = null;
    var sdOutTimer = null;

    // #1705: track the countdown's active deadline so the 1Hz timer is torn
    // down + recreated ONLY when the round's deadline actually changes — not on
    // every state broadcast (a submission/score update re-renders the view but
    // the clock is unchanged, so the running timer must be left ticking).
    var lastCountdownDeadline = null;

    // #2554: `song_stopped` is an event, not part of the state payload, so the
    // chip is pinned to the round it arrived in and clears itself once the next
    // round renders.
    var songStoppedRound = null;
    var lastRenderedRound = null;

    // --- #1705: WS-broadcast render coalescing ------------------------------
    // Mirrors admin's createRenderCoalescer (#1584): the dashboard used to push
    // EVERY `state` broadcast straight into a full re-render (leaderboard
    // innerHTML rebuild + countdown restart). A 20-player round fires ~20
    // broadcasts → O(N^2) DOM re-parses + timer churn on the weakest TV hardware
    // (Chromecast / Fire TV). Coalesce a burst into one paint per animation
    // frame (latest payload wins, final state never dropped) and skip the paint
    // entirely when nothing visible changed. Inlined here because dashboard.js
    // ships as a standalone IIFE (not the admin ES-module bundle) so it can't
    // import admin/util.js.
    function _defaultRenderSchedule(cb) {
        if (typeof requestAnimationFrame === 'function') return requestAnimationFrame(cb);
        return setTimeout(cb, 16);
    }
    function createRenderCoalescer(render, options) {
        var opts = options || {};
        var schedule = typeof opts.schedule === 'function' ? opts.schedule : _defaultRenderSchedule;
        var isEqual = typeof opts.isEqual === 'function' ? opts.isEqual : null;
        var pending = false, hasLatest = false, latest, lastRendered, hasRendered = false;
        function flush() {
            pending = false;
            if (!hasLatest) return;
            var data = latest;
            hasLatest = false; latest = undefined;
            lastRendered = data; hasRendered = true;
            render(data);
        }
        function push(data) {
            // Dirty-check: identical to what's on screen and nothing queued → skip.
            if (isEqual && hasRendered && !hasLatest && isEqual(data, lastRendered)) return;
            latest = data; hasLatest = true;   // coalesce: newest payload wins
            if (!pending) { pending = true; schedule(flush); }
        }
        push.flush = flush;
        push.cancel = function() { pending = false; hasLatest = false; latest = undefined; };
        // #3026: drop the queued payload AND forget what was painted. Used when
        // the screen is switched outside the coalescer ("No active game"), so the
        // next state — even one equal to the last painted frame — is rendered.
        push.reset = function() { push.cancel(); lastRendered = undefined; hasRendered = false; };
        return push;
    }

    // #1705: dirty-check that strips the volatile countdown-only fields. A
    // broadcast that differs ONLY by a re-stamped `deadline` / `seconds_remaining`
    // / `reveal_started_at` (the values the local 1Hz tickers already animate
    // from the client clock) must NOT force a repaint. Mirrors admin's
    // adminStateEqual (#1659).
    function _stateRenderKey(data) {
        if (!data) return '';
        var clone = {};
        for (var k in data) {
            if (!Object.prototype.hasOwnProperty.call(data, k)) continue;
            if (k === 'deadline' || k === 'seconds_remaining' || k === 'reveal_started_at' || k === 'reveal_remaining_ms') continue;
            clone[k] = data[k];
        }
        // Also drop the live-vote re-anchor field nested in the TA challenge.
        if (clone.title_artist_challenge && typeof clone.title_artist_challenge === 'object') {
            var ta = {};
            for (var tk in clone.title_artist_challenge) {
                if (!Object.prototype.hasOwnProperty.call(clone.title_artist_challenge, tk)) continue;
                if (tk === 'vote_seconds_remaining') continue;
                ta[tk] = clone.title_artist_challenge[tk];
            }
            clone.title_artist_challenge = ta;
        }
        try { return JSON.stringify(clone); } catch (e) { return null; }
    }
    function _stateRenderEqual(a, b) {
        var ka = _stateRenderKey(a);
        return ka !== null && ka === _stateRenderKey(b);
    }

    // #1705: keyed row reconciler — replaces the full `container.innerHTML = …`
    // leaderboard rebuild on every broadcast. Each desired row carries a stable
    // `key` (player name) and its full outer-HTML string as the signature; rows
    // whose signature is unchanged keep their existing DOM node (no re-parse, no
    // re-triggered CSS animation), changed rows are swapped in place, stale rows
    // are removed, and the child order is synced to `rows`.
    function _reconcileRows(container, rows) {
        // #3557 (from the fork's race batch): one row per key. A key that
        // arrives twice (the same player shipped twice) used to leave two nodes
        // with one data-row-key, and the keyed removal below kept both forever.
        var seenKeys = {};
        rows = (rows || []).filter(function(row) {
            if (seenKeys[row.key]) return false;
            seenKeys[row.key] = true;
            return true;
        });
        var existing = {};
        var child = container.firstElementChild;
        while (child) {
            var ek = child.getAttribute('data-row-key');
            if (ek != null) existing[ek] = child;
            child = child.nextElementSibling;
        }
        var prevSig = container._beatifyRowSigs || {};
        var newSig = {};
        var desired = [];
        rows.forEach(function(row) {
            var el = existing[row.key];
            if (!el || prevSig[row.key] !== row.html) {
                var tmp = document.createElement('div');
                tmp.innerHTML = row.html;
                var fresh = tmp.firstElementChild;
                if (fresh) fresh.setAttribute('data-row-key', row.key);
                // #2820: swap the stale node out. Leaving it in place kept two
                // children with the same key — the cleanup pass below only drops
                // keys that are no longer desired — so every changed row showed
                // up twice on the TV.
                if (el) {
                    if (fresh) container.replaceChild(fresh, el);
                    else container.removeChild(el);
                }
                el = fresh;
            }
            if (el) { newSig[row.key] = row.html; desired.push(el); }
        });
        // Remove every child that is not one of the desired NODES. Matching by
        // node rather than key also prunes a stale duplicate whose key is
        // still desired, so a TV already showing a doubled row heals itself.
        var desiredSet = new Set(desired);
        child = container.firstElementChild;
        while (child) {
            var next = child.nextElementSibling;
            if (!desiredSet.has(child)) container.removeChild(child);
            child = next;
        }
        // Sync order / insert new nodes.
        for (var i = 0; i < desired.length; i++) {
            if (container.children[i] !== desired[i]) {
                container.insertBefore(desired[i], container.children[i] || null);
            }
        }
        container._beatifyRowSigs = newSig;
    }

    // #1712: dim/undim the frozen last frame while the socket is down so the
    // room can tell the connection dropped without the game being wiped.
    function _setDisconnectedDim(on) {
        var root = document.querySelector('.dashboard-container');
        if (root) root.classList.toggle('dashboard-disconnected', !!on);
    }

    // #1705: coalesced entry point — the heavy DOM render runs at most once per
    // frame and only when the visible state changed. Assigned here (both the
    // renderer and the coalescer factory are hoisted function declarations).
    var _scheduleRender = createRenderCoalescer(_applyFrame, { isEqual: _stateRenderEqual });

    // #3365: did this TV live through the moment it is about to animate?
    var _motionGate = utils.createMotionGate
        ? utils.createMotionGate({ reduced: _reducedMotion })
        : null;

    function _reducedMotion() {
        return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    }

    // Utility functions from BeatifyUtils
    // waitForI18n, t, getLocalizedSongField, escapeHtml moved to BeatifyUtils

    // Resize only on a new reveal or a width change. Keep the existing
    // scene zoom, player rankings and animation timing independent.
    function fitRevealText() {
        var reveal = document.getElementById('dashboard-reveal');
        if (!reveal || !reveal.offsetWidth) return;
        reveal.querySelectorAll('.reveal-title, .reveal-artist, .dashboard-ta-answer').forEach(function (row) {
            if (!row.offsetWidth) return;
            var parts = row.classList.contains('dashboard-ta-answer') ? Array.from(row.children) : [row];
            parts.forEach(function (part) { part.style.fontSize = ''; });
            var sizes = parts.map(function (part) { return parseFloat(getComputedStyle(part).fontSize); });
            // The banner wraps its contents. Measuring against its own height
            // would repeatedly shrink even a short answer after each update.
            var budget = row.classList.contains('dashboard-ta-answer')
                ? Math.max(64, window.innerHeight * 0.16)
                : (row.classList.contains('reveal-title') ? 110 : 78);
            for (var step = 1; step <= 12 && (row.scrollHeight > budget ||
                row.scrollWidth > row.clientWidth + 1); step++) {
                parts.forEach(function (part, i) {
                    part.style.fontSize = Math.max(16, sizes[i] * (1 - step * 0.06)) + 'px';
                });
            }
        });
    }

    if (typeof ResizeObserver !== 'undefined' && revealView) {
        new ResizeObserver(fitRevealText).observe(revealView);
        var textObserver = new MutationObserver(fitRevealText);
        revealView.querySelectorAll('.reveal-title, .reveal-artist, .dashboard-ta-answer').forEach(function (row) {
            textObserver.observe(row, {childList: true, subtree: true, characterData: true});
        });
    }

    /**
     * Show a specific view and hide all others
     * @param {string} viewId - ID of view to show
     */
    function showView(viewId) {
        utils.showView(allViews, viewId);
        // #2504: one place decides that the join corner is gone, instead of a
        // hide call in every view that does not want it. The two views that DO
        // want it call renderJoinCorner afterwards and switch it back on — the
        // lobby is deliberately not one of them, it carries its own large code.
        if (viewId !== 'dashboard-playing' && viewId !== 'dashboard-reveal') {
            hideJoinCorner();
        }
        // #3095: the intro wait card belongs to the playing view alone. Its
        // parent is hidden with the view anyway; clearing the class here keeps
        // it from flashing when the next round brings the view back.
        if (viewId !== 'dashboard-playing') {
            hideIntroWaitCard();
        }
    }

    /**
     * #3095: take the "intro round — waiting for host" card off the TV.
     */
    function hideIntroWaitCard() {
        var el = document.getElementById('dashboard-intro-wait');
        if (!el) return;
        el.classList.remove('is-visible');
        el.setAttribute('aria-hidden', 'true');
    }

    /**
     * Get reconnection delay with capped exponential backoff (#1398).
     * Delegates to the shared, unit-tested BeatifyUtils.reconnectBackoffDelay so
     * the policy lives in one place. `reconnectAttempts` is 1-based here (it is
     * incremented before this is called); the helper never overflows for large
     * attempt counts, so an indefinitely-retrying display stays at the 30s cap.
     * @returns {number} Delay in milliseconds
     */
    function getReconnectDelay() {
        if (utils.reconnectBackoffDelay) {
            return utils.reconnectBackoffDelay(reconnectAttempts, { maxDelay: MAX_RECONNECT_DELAY_MS });
        }
        // Fallback if utils failed to load: same capped backoff, 1-based attempt.
        return Math.min(1000 * Math.pow(2, reconnectAttempts - 1), MAX_RECONNECT_DELAY_MS);
    }

    // Reconnect indicator (#1578): a passive always-on TV display can lose its
    // WebSocket overnight and the old code reconnected silently — nothing on the
    // screen showed the connection had dropped. Surface a small, unobtrusive
    // "Reconnecting…" badge while the socket is down so a glance at the display
    // reveals the connection is being re-established; hide it once reconnected.
    // The badge is a fixed corner overlay, so it never blocks the TV content.
    function _showReconnectIndicator() {
        var el = document.getElementById('dashboard-reconnect-indicator');
        if (el) el.classList.remove('hidden');
    }

    function _hideReconnectIndicator() {
        var el = document.getElementById('dashboard-reconnect-indicator');
        if (el) el.classList.add('hidden');
    }

    // #3390: after 30 s without a connection the badge gets one line about the
    // network, so the room knows what to check. The TV keeps retrying forever.
    var TV_LOST_NOTICE_MS = 30000;
    function _setReconnectNotice(visible) {
        var el = document.getElementById('dashboard-reconnect-notice');
        if (el) el.classList.toggle('hidden', !visible);
        var badge = document.getElementById('dashboard-reconnect-indicator');
        if (badge) badge.classList.toggle('dashboard-reconnect-indicator--long', !!visible);
    }
    var _lostNotice = utils.createDelayedNotice
        ? utils.createDelayedNotice({
            delay: TV_LOST_NOTICE_MS,
            show: function() { _setReconnectNotice(true); },
            hide: function() { _setReconnectNotice(false); }
        })
        : { lost: function() {}, back: function() {} };

    // #3390: the phone has had a heartbeat since #967, the TV had none. A Wi-Fi
    // drop without a TCP reset left the socket half open: no onclose, no badge,
    // and the old round on screen as if it were live. Same numbers as the
    // phone: a ping every 15 s, and 40 s without any frame means dead.
    var _heartbeat = utils.createSocketHeartbeat
        ? utils.createSocketHeartbeat({
            isOpen: function() { return !!ws && ws.readyState === WebSocket.OPEN; },
            sendPing: function() { ws.send(JSON.stringify({ type: 'ping' })); },
            onDead: function() {
                debug('[Dashboard] No server frame for 40 s — treating the socket as dead');
                _dropDeadSocket();
            }
        })
        : { start: function() {}, stop: function() {}, activity: function() {} };

    /**
     * A half-open socket may take minutes to report its own close, so the
     * heartbeat cuts it loose and runs the loss path right away (#3390).
     */
    function _dropDeadSocket() {
        if (ws) {
            ws.onopen = ws.onmessage = ws.onclose = ws.onerror = null;
            try { ws.close(); } catch (e) { /* already closed */ }
            ws = null;
        }
        _handleSocketLost();
    }

    /**
     * The connection is gone: dim the last frame, show the badge, stop the
     * clock and schedule the next attempt (#1398, #1712, #3390).
     */
    function _handleSocketLost() {
        _heartbeat.stop();
        // #1398 + #1397: retry FOREVER with capped backoff, scheduled through
        // the dedup guard so a visibilitychange reconnect can cancel the
        // pending timer instead of racing it into a second socket.
        reconnectAttempts++;
        // #1712: a transient mid-game WS drop must NOT wipe the live game.
        // Keep whatever view is currently rendered (leaderboard / round /
        // art / scores) frozen and dimmed, and surface ONLY the reconnect
        // badge. The "No active game" screen is reserved for a
        // server-CONFIRMED no-game state (handleStateUpdate), never a
        // dropped socket — that used to read as a crash to the whole room.
        _setDisconnectedDim(true);
        // #3390: a frozen clock that keeps counting down reads as live. Stop
        // it, and forget the painted frame so the first state after the
        // reconnect repaints and restarts the clock from the server's deadline.
        stopCountdown();
        _scheduleRender.reset();
        // #3365: whatever the next state shows, this TV did not watch it
        // happen, so it gets the final picture.
        if (_motionGate) _motionGate.reset();
        _lastScenePhase = null;
        // #1578: surface the reconnect attempt visibly on the TV display.
        _showReconnectIndicator();
        _lostNotice.lost();
        var delay = getReconnectDelay();
        debug('[Dashboard] Reconnecting in ' + delay + 'ms (attempt ' + reconnectAttempts + ')');
        reconnectGuard.schedule(connectWebSocket, delay);
    }

    /**
     * Connect to WebSocket as read-only observer (AC 10.4.1)
     */
    function connectWebSocket() {
        // #1397: cancel any pending backoff-timer reconnect so it can't fire
        // after this call and open a second parallel socket.
        reconnectGuard.cancel();
        // Detach the previous socket's handlers before replacing it. Without
        // this, an orphaned (still-open or closing) socket keeps rendering
        // broadcasts and re-scheduling reconnects via its onclose. (#1397)
        if (ws) {
            ws.onopen = ws.onmessage = ws.onclose = ws.onerror = null;
            try { ws.close(); } catch (e) { /* already closed */ }
        }

        var wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        var wsUrl = wsProtocol + '//' + window.location.host + '/beatify/ws';

        ws = new WebSocket(wsUrl);

        ws.onopen = function() {
            debug('[Dashboard] WebSocket connected');
            reconnectAttempts = 0;
            // #1578: connection is back — drop the "Reconnecting…" badge.
            _hideReconnectIndicator();
            _lostNotice.back();
            _heartbeat.start();
            // #1712: un-dim the frozen last frame; the server's next `state`
            // broadcast is what decides whether we stay on the live view or
            // switch to the confirmed "No active game" screen.
            _setDisconnectedDim(false);
            // Request current state as read-only observer
            ws.send(JSON.stringify({ type: 'get_state' }));
            // Play without a speaker: offer this screen as the TV speaker.
            _registerForPlayback();
        };

        ws.onmessage = function(event) {
            _heartbeat.activity();
            try {
                var data = JSON.parse(event.data);
                handleServerMessage(data);
            } catch (e) {
                console.error('[Dashboard] Failed to parse message:', e);
            }
        };

        ws.onclose = function() {
            debug('[Dashboard] WebSocket closed');
            _handleSocketLost();
        };

        ws.onerror = function(err) {
            console.error('[Dashboard] WebSocket error:', err);
        };
    }

    // ============================================
    // Screen Wake Lock (#1122)
    // ============================================
    // Dashboard is typically used as an always-on TV / monitor display.
    // Without the wake lock the screen sleeps after the OS idle timer,
    // the tab is backgrounded, and the WebSocket connection drops within
    // ~30s (iOS Safari is especially aggressive). Mirrors the pattern
    // player-core.js uses (#622 / #646).
    //
    // Layer 1: navigator.wakeLock — Safari ≥16.4, Chrome, Edge, Firefox.
    // Layer 2: NoSleep.js silent-video fallback — iOS HA Companion WKWebView,
    //          older Safari, anywhere Layer 1 is unavailable or rejected.
    // NoSleep loaded via /beatify/static/js/vendor/no-sleep.min.js in
    // dashboard.html before this script runs.

    var _wakeLock = null;
    var _noSleep = null;
    var _noSleepActive = false;

    function _ensureNoSleep() {
        if (_noSleep) return _noSleep;
        if (typeof window !== 'undefined' && typeof window.NoSleep === 'function') {
            try { _noSleep = new window.NoSleep(); } catch (err) {
                console.debug('[BeatifyWakeLock] NoSleep instantiation failed:', err);
            }
        }
        return _noSleep;
    }

    // Layer 2a (#1208): a MUTED autoplay inline video. iOS / iPadOS allow
    // muted inline playback to START WITHOUT a user gesture, unlike NoSleep's
    // unmuted clip below (which iOS gates behind a tap). On a passive TV /
    // dashboard display that never receives a touch, this is the only
    // keep-awake path that can engage. Reuses the proven clip from
    // no-sleep.min.js. Android/desktop already hold the lock via Layer 1.
    var _keepAwakeVideo = null;
    var _KEEPAWAKE_MP4 = 'data:video/mp4;base64,AAAAHGZ0eXBNNFYgAAACAGlzb21pc28yYXZjMQAAAAhmcmVlAAAGF21kYXTeBAAAbGliZmFhYyAxLjI4AABCAJMgBDIARwAAArEGBf//rdxF6b3m2Ui3lizYINkj7u94MjY0IC0gY29yZSAxNDIgcjIgOTU2YzhkOCAtIEguMjY0L01QRUctNCBBVkMgY29kZWMgLSBDb3B5bGVmdCAyMDAzLTIwMTQgLSBodHRwOi8vd3d3LnZpZGVvbGFuLm9yZy94MjY0Lmh0bWwgLSBvcHRpb25zOiBjYWJhYz0wIHJlZj0zIGRlYmxvY2s9MTowOjAgYW5hbHlzZT0weDE6MHgxMTEgbWU9aGV4IHN1Ym1lPTcgcHN5PTEgcHN5X3JkPTEuMDA6MC4wMCBtaXhlZF9yZWY9MSBtZV9yYW5nZT0xNiBjaHJvbWFfbWU9MSB0cmVsbGlzPTEgOHg4ZGN0PTAgY3FtPTAgZGVhZHpvbmU9MjEsMTEgZmFzdF9wc2tpcD0xIGNocm9tYV9xcF9vZmZzZXQ9LTIgdGhyZWFkcz02IGxvb2thaGVhZF90aHJlYWRzPTEgc2xpY2VkX3RocmVhZHM9MCBucj0wIGRlY2ltYXRlPTEgaW50ZXJsYWNlZD0wIGJsdXJheV9jb21wYXQ9MCBjb25zdHJhaW5lZF9pbnRyYT0wIGJmcmFtZXM9MCB3ZWlnaHRwPTAga2V5aW50PTI1MCBrZXlpbnRfbWluPTI1IHNjZW5lY3V0PTQwIGludHJhX3JlZnJlc2g9MCByY19sb29rYWhlYWQ9NDAgcmM9Y3JmIG1idHJlZT0xIGNyZj0yMy4wIHFjb21wPTAuNjAgcXBtaW49MCBxcG1heD02OSBxcHN0ZXA9NCB2YnZfbWF4cmF0ZT03NjggdmJ2X2J1ZnNpemU9MzAwMCBjcmZfbWF4PTAuMCBuYWxfaHJkPW5vbmUgZmlsbGVyPTAgaXBfcmF0aW89MS40MCBhcT0xOjEuMDAAgAAAAFZliIQL8mKAAKvMnJycnJycnJycnXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXiEASZACGQAjgCEASZACGQAjgAAAAAdBmjgX4GSAIQBJkAIZACOAAAAAB0GaVAX4GSAhAEmQAhkAI4AhAEmQAhkAI4AAAAAGQZpgL8DJIQBJkAIZACOAIQBJkAIZACOAAAAABkGagC/AySEASZACGQAjgAAAAAZBmqAvwMkhAEmQAhkAI4AhAEmQAhkAI4AAAAAGQZrAL8DJIQBJkAIZACOAAAAABkGa4C/AySEASZACGQAjgCEASZACGQAjgAAAAAZBmwAvwMkhAEmQAhkAI4AAAAAGQZsgL8DJIQBJkAIZACOAIQBJkAIZACOAAAAABkGbQC/AySEASZACGQAjgCEASZACGQAjgAAAAAZBm2AvwMkhAEmQAhkAI4AAAAAGQZuAL8DJIQBJkAIZACOAIQBJkAIZACOAAAAABkGboC/AySEASZACGQAjgAAAAAZBm8AvwMkhAEmQAhkAI4AhAEmQAhkAI4AAAAAGQZvgL8DJIQBJkAIZACOAAAAABkGaAC/AySEASZACGQAjgCEASZACGQAjgAAAAAZBmiAvwMkhAEmQAhkAI4AhAEmQAhkAI4AAAAAGQZpAL8DJIQBJkAIZACOAAAAABkGaYC/AySEASZACGQAjgCEASZACGQAjgAAAAAZBmoAvwMkhAEmQAhkAI4AAAAAGQZqgL8DJIQBJkAIZACOAIQBJkAIZACOAAAAABkGawC/AySEASZACGQAjgAAAAAZBmuAvwMkhAEmQAhkAI4AhAEmQAhkAI4AAAAAGQZsAL8DJIQBJkAIZACOAAAAABkGbIC/AySEASZACGQAjgCEASZACGQAjgAAAAAZBm0AvwMkhAEmQAhkAI4AhAEmQAhkAI4AAAAAGQZtgL8DJIQBJkAIZACOAAAAABkGbgCvAySEASZACGQAjgCEASZACGQAjgAAAAAZBm6AnwMkhAEmQAhkAI4AhAEmQAhkAI4AhAEmQAhkAI4AhAEmQAhkAI4AAAAhubW9vdgAAAGxtdmhkAAAAAAAAAAAAAAAAAAAD6AAABDcAAQAAAQAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAwAAAzB0cmFrAAAAXHRraGQAAAADAAAAAAAAAAAAAAABAAAAAAAAA+kAAAAAAAAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAALAAAACQAAAAAAAkZWR0cwAAABxlbHN0AAAAAAAAAAEAAAPpAAAAAAABAAAAAAKobWRpYQAAACBtZGhkAAAAAAAAAAAAAAAAAAB1MAAAdU5VxAAAAAAALWhkbHIAAAAAAAAAAHZpZGUAAAAAAAAAAAAAAABWaWRlb0hhbmRsZXIAAAACU21pbmYAAAAUdm1oZAAAAAEAAAAAAAAAAAAAACRkaW5mAAAAHGRyZWYAAAAAAAAAAQAAAAx1cmwgAAAAAQAAAhNzdGJsAAAAr3N0c2QAAAAAAAAAAQAAAJ9hdmMxAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAAAALAAkABIAAAASAAAAAAAAAABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGP//AAAALWF2Y0MBQsAN/+EAFWdCwA3ZAsTsBEAAAPpAADqYA8UKkgEABWjLg8sgAAAAHHV1aWRraEDyXyRPxbo5pRvPAyPzAAAAAAAAABhzdHRzAAAAAAAAAAEAAAAeAAAD6QAAABRzdHNzAAAAAAAAAAEAAAABAAAAHHN0c2MAAAAAAAAAAQAAAAEAAAABAAAAAQAAAIxzdHN6AAAAAAAAAAAAAAAeAAADDwAAAAsAAAALAAAACgAAAAoAAAAKAAAACgAAAAoAAAAKAAAACgAAAAoAAAAKAAAACgAAAAoAAAAKAAAACgAAAAoAAAAKAAAACgAAAAoAAAAKAAAACgAAAAoAAAAKAAAACgAAAAoAAAAKAAAACgAAAAoAAAAKAAAAiHN0Y28AAAAAAAAAHgAAAEYAAANnAAADewAAA5gAAAO0AAADxwAAA+MAAAP2AAAEEgAABCUAAARBAAAEXQAABHAAAASMAAAEnwAABLsAAATOAAAE6gAABQYAAAUZAAAFNQAABUgAAAVkAAAFdwAABZMAAAWmAAAFwgAABd4AAAXxAAAGDQAABGh0cmFrAAAAXHRraGQAAAADAAAAAAAAAAAAAAACAAAAAAAABDcAAAAAAAAAAAAAAAEBAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAAAAkZWR0cwAAABxlbHN0AAAAAAAAAAEAAAQkAAADcAABAAAAAAPgbWRpYQAAACBtZGhkAAAAAAAAAAAAAAAAAAC7gAAAykBVxAAAAAAALWhkbHIAAAAAAAAAAHNvdW4AAAAAAAAAAAAAAABTb3VuZEhhbmRsZXIAAAADi21pbmYAAAAQc21oZAAAAAAAAAAAAAAAJGRpbmYAAAAcZHJlZgAAAAAAAAABAAAADHVybCAAAAABAAADT3N0YmwAAABnc3RzZAAAAAAAAAABAAAAV21wNGEAAAAAAAAAAQAAAAAAAAAAAAIAEAAAAAC7gAAAAAAAM2VzZHMAAAAAA4CAgCIAAgAEgICAFEAVBbjYAAu4AAAADcoFgICAAhGQBoCAgAECAAAAIHN0dHMAAAAAAAAAAgAAADIAAAQAAAAAAQAAAkAAAAFUc3RzYwAAAAAAAAAbAAAAAQAAAAEAAAABAAAAAgAAAAIAAAABAAAAAwAAAAEAAAABAAAABAAAAAIAAAABAAAABgAAAAEAAAABAAAABwAAAAIAAAABAAAACAAAAAEAAAABAAAACQAAAAIAAAABAAAACgAAAAEAAAABAAAACwAAAAIAAAABAAAADQAAAAEAAAABAAAADgAAAAIAAAABAAAADwAAAAEAAAABAAAAEAAAAAIAAAABAAAAEQAAAAEAAAABAAAAEgAAAAIAAAABAAAAFAAAAAEAAAABAAAAFQAAAAIAAAABAAAAFgAAAAEAAAABAAAAFwAAAAIAAAABAAAAGAAAAAEAAAABAAAAGQAAAAIAAAABAAAAGgAAAAEAAAABAAAAGwAAAAIAAAABAAAAHQAAAAEAAAABAAAAHgAAAAIAAAABAAAAHwAAAAQAAAABAAAA4HN0c3oAAAAAAAAAAAAAADMAAAAaAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAACMc3RjbwAAAAAAAAAfAAAALAAAA1UAAANyAAADhgAAA6IAAAO+AAAD0QAAA+0AAAQAAAAEHAAABC8AAARLAAAEZwAABHoAAASWAAAEqQAABMUAAATYAAAE9AAABRAAAAUjAAAFPwAABVIAAAVuAAAFgQAABZ0AAAWwAAAFzAAABegAAAX7AAAGFwAAAGJ1ZHRhAAAAWm1ldGEAAAAAAAAAIWhkbHIAAAAAAAAAAG1kaXJhcHBsAAAAAAAAAAAAAAAALWlsc3QAAAAlqXRvbwAAAB1kYXRhAAAAAQAAAABMYXZmNTUuMzMuMTAw';
    function _ensureMutedAutoplayVideo() {
        if (_keepAwakeVideo) return _keepAwakeVideo;
        try {
            var v = document.createElement('video');
            v.muted = true;
            v.setAttribute('muted', '');
            v.setAttribute('autoplay', '');
            v.setAttribute('playsinline', '');
            v.setAttribute('loop', '');
            v.setAttribute('title', 'Beatify keep awake');
            v.style.cssText = 'position:fixed;left:-1px;top:-1px;width:1px;height:1px;opacity:0;pointer-events:none;';
            var src = document.createElement('source');
            src.src = _KEEPAWAKE_MP4;
            src.type = 'video/mp4';
            v.appendChild(src);
            (document.body || document.documentElement).appendChild(v);
            _keepAwakeVideo = v;
        } catch (err) {
            console.debug('[BeatifyWakeLock] Layer 2a video create failed:', err);
        }
        return _keepAwakeVideo;
    }

    // Returns true if a reliable wake lock engaged (native Layer 1), false if
    // we had to fall back to a best-effort path. The #1285 banner uses the
    // false result to offer a one-tap re-try inside a trusted user gesture —
    // iOS blocks navigator.wakeLock.request() on a passive TV/dashboard
    // display that never received a touch, but allows it from a tap handler.
    async function requestWakeLock() {
        if ('wakeLock' in navigator) {
            try {
                _wakeLock = await navigator.wakeLock.request('screen');
                _wakeLock.addEventListener('release', function() {
                    console.debug('[BeatifyWakeLock] Layer 1 released by browser');
                    _wakeLock = null;
                });
                console.debug('[BeatifyWakeLock] Layer 1 (native wakeLock) acquired');
                return true;
            } catch (err) {
                console.debug('[BeatifyWakeLock] Layer 1 request failed:', err, '— trying Layer 2');
            }
        } else {
            console.debug('[BeatifyWakeLock] Layer 1 unavailable — using Layer 2');
        }
        // Layer 2a (#1208): muted autoplay video — engages with no gesture,
        // so a never-touched iOS dashboard display still keeps its screen on.
        var mv = _ensureMutedAutoplayVideo();
        if (mv) {
            try {
                var mp = mv.play();
                if (mp && typeof mp.catch === 'function') {
                    mp.catch(function(err) {
                        console.debug('[BeatifyWakeLock] Layer 2a muted-video play rejected:', err);
                    });
                }
            } catch (err) {
                console.debug('[BeatifyWakeLock] Layer 2a play threw:', err);
            }
        }
        var ns = _ensureNoSleep();
        if (!ns) {
            console.debug('[BeatifyWakeLock] Layer 2 unavailable (NoSleep vendor not loaded)');
            return false;
        }
        if (_noSleepActive) return false;
        try {
            var p = ns.enable();
            _noSleepActive = true;
            if (p && typeof p.catch === 'function') {
                p.catch(function(err) {
                    // Reset the flag so a later banner-tap (#1285) /
                    // visibilitychange retry can re-attempt ns.enable() inside a
                    // trusted gesture — otherwise the one-tap recovery silently
                    // no-ops on iOS where the init() call was gesture-rejected.
                    _noSleepActive = false;
                    console.debug('[BeatifyWakeLock] Layer 2 enable promise rejected:', err);
                });
            }
            console.debug('[BeatifyWakeLock] Layer 2 (NoSleep video) enabled');
        } catch (err) {
            console.debug('[BeatifyWakeLock] Layer 2 enable failed:', err);
            _noSleepActive = false;
        }
        return false;
    }

    // ============================================
    // Wake-Lock activation banner (#1285, design option 2)
    // ============================================
    // On a passive iOS TV/dashboard display the native screen wake lock is
    // rejected without a user gesture, so requestWakeLock() above can only fall
    // back to a best-effort path. The banner surfaces a single tap that re-runs
    // requestWakeLock() inside a trusted gesture context, letting the native
    // lock (and NoSleep video) fully engage. Dismissal is remembered so the
    // banner never nags on a display where the user already chose.
    var _WAKE_BANNER_DISMISS_KEY = 'beatify_wakelock_banner_dismissed';

    function _wakeBannerDismissed() {
        try { return localStorage.getItem(_WAKE_BANNER_DISMISS_KEY) === '1'; }
        catch (e) { return false; }
    }

    function _rememberWakeBannerDismissed() {
        try { localStorage.setItem(_WAKE_BANNER_DISMISS_KEY, '1'); } catch (e) { /* private mode */ }
    }

    function _hideWakeBanner() {
        var banner = document.getElementById('dashboard-wakelock-banner');
        if (banner) banner.classList.add('hidden');
    }

    function _showWakeBanner() {
        if (_wakeBannerDismissed()) return;
        var banner = document.getElementById('dashboard-wakelock-banner');
        if (!banner) return;
        banner.classList.remove('hidden');
        // #3391: a remote control has no pointer to aim with. Put the focus on
        // Activate so the first OK press does the likely thing, and the ring
        // in dashboard.html shows where the focus is.
        var activateBtn = document.getElementById('dashboard-wakelock-activate');
        if (activateBtn && typeof activateBtn.focus === 'function') {
            try { activateBtn.focus({ preventScroll: true }); } catch (e) { /* ignore */ }
        }
    }

    function _initWakeBanner() {
        var banner = document.getElementById('dashboard-wakelock-banner');
        if (!banner) return;
        var activateBtn = document.getElementById('dashboard-wakelock-activate');
        var dismissBtn = document.getElementById('dashboard-wakelock-dismiss');
        if (activateBtn) {
            activateBtn.addEventListener('click', function() {
                // Tap is the trusted gesture iOS requires — re-run the full
                // request so the native lock can engage; remember the choice.
                requestWakeLock();
                _rememberWakeBannerDismissed();
                _hideWakeBanner();
            });
        }
        if (dismissBtn) {
            dismissBtn.addEventListener('click', function() {
                _rememberWakeBannerDismissed();
                _hideWakeBanner();
            });
        }
    }

    // Re-acquire the lock and reconnect the WS when the tab becomes
    // visible again. Mobile browsers release wake locks automatically
    // on tab hide; without this handler the dashboard would freeze on
    // its last frame until the exponential-backoff reconnect catches up,
    // which can take 30 seconds.
    document.addEventListener('visibilitychange', function() {
        if (document.visibilityState === 'visible') {
            requestWakeLock();
            if (!ws || ws.readyState === WebSocket.CLOSING || ws.readyState === WebSocket.CLOSED) {
                debug('[Dashboard] Page visible, WebSocket dead — reconnecting immediately.');
                reconnectAttempts = 0;
                connectWebSocket();
            }
        }
    });

    /**
     * Switch to the server-confirmed "No active game" screen (#3026).
     * A later `state` broadcast (new game's LOBBY) switches the TV back.
     */
    function showNoGameView() {
        _setTvTarget(false);
        setSongStartHint(null);
        _scheduleRender.reset();
        if (_sceneWipeHold) _sceneWipeHold.data = null;
        _lastScenePhase = null;
        stopCountdown();
        showView('dashboard-no-game');
    }

    /**
     * Handle messages from server
     * @param {Object} data - Parsed message data
     */
    function handleServerMessage(data) {
        if (data.type === 'state') {
            // Debug: Log game_performance data (Story 14.4)
            if (data.game_performance) {
                debug('[Dashboard] game_performance:', data.game_performance);
            }
            handleStateUpdate(data);
        } else if (data.type === 'game_ended') {
            // #3026: the host dismissed the game ("Start New Game") or it was
            // ended over REST. No `state` follows once the game is torn down,
            // so without this the TV stayed on the old game's podium.
            showNoGameView();
        } else if (data.type === 'error') {
            debug('[Dashboard] Server error:', data.message);
            // #3026: the answer to our `get_state` when no game is running.
            // Ignoring it left a freshly opened TV on the loading spinner.
            if (data.code === 'GAME_NOT_STARTED') {
                showNoGameView();
            }
            // Dashboard ignores other errors since it's read-only
        } else if (data.type === 'player_reaction') {
            // Live reactions from players (Story 18.9)
            showFloatingReaction(data.player_name, data.emoji);
        } else if (data.type === 'metadata_update') {
            // Issue #42: Handle async metadata update for fast transitions
            handleMetadataUpdate(data.song);
        } else if (data.type === 'game_starting') {
            // #1287: cold-start bridge. The admin pressed start; show the
            // animated vinyl-disc loader while the Music Assistant speaker
            // connects + round 1 loads (~10-15s). The next PLAYING `state`
            // broadcast replaces it.
            stopCountdown();
            showView('dashboard-starting');
        } else if (data.type === 'song_starting' || data.type === 'song_start_failed') {
            // #3604: a round 2+ start is waiting on the music service, or its
            // song failed and the next one is being tried. The reveal stays.
            setSongStartHint(data.type === 'song_start_failed' ? 'failed' : 'loading');
        } else if (data.type === 'song_stopped') {
            // #2554: the dashboard used to ignore this. To the room the music
            // just stopped while the timer kept running, which is
            // indistinguishable from the speaker dying.
            songStoppedRound = lastRenderedRound;
            setSongStoppedChip(true);
        } else if (data.type === 'browser_audio') {
            // The round's preview (or an announcement) for this screen. Only
            // the page that holds the TV role is sent these.
            var player = _ensureTvAudio();
            if (player) player.handle(data);
        } else if (data.type === 'playback_registered') {
            _onPlaybackRegistered(data);
        } else if (data.type === 'playback_released') {
            // Another TV page took over with its own "Sound on".
            _tvHoldsRole = false;
            if (_tvAudio) _tvAudio.release();
            _syncSoundGate();
        } else if (data.type === 'song_skipped') {
            // #3261: a new song in the same round is audible again.
            songStoppedRound = null;
            setSongStoppedChip(false);
        }
        // Dashboard ignores submit_ack and volume_changed since it doesn't interact
    }

    /**
     * Handle async metadata update for fast transitions (Issue #42)
     * Updates album art with fade transition when metadata becomes available
     * @param {Object} song - Song metadata with artist, title, album_art
     */
    function handleMetadataUpdate(song) {
        if (!song) return;

        var albumArt = document.getElementById('dashboard-album-art');
        if (albumArt && song.album_art) {
            var newSrc = song.album_art;

            // Skip if already showing this image
            if (albumArt.src === newSrc) return;

            // Fade transition for smooth update
            albumArt.style.transition = 'opacity 0.3s ease-in-out';
            albumArt.style.opacity = '0.5';

            // Preload and swap
            var preloader = new Image();
            preloader.onload = function() {
                albumArt.src = newSrc;
                albumArt.style.opacity = '1';
            };
            preloader.onerror = function() {
                albumArt.src = '/beatify/static/img/no-artwork.svg';
                albumArt.style.opacity = '1';
            };
            preloader.src = newSrc;
        }

        debug('[Dashboard] Metadata updated:', song.artist, '-', song.title);
    }

    // #3371: newest state seen. A state that waited for a language switch is
    // dropped when a newer one has arrived since: the newer one is the screen.
    var _stateSeq = 0;
    // Upper bound for that wait, so a hung translation fetch cannot freeze the TV.
    var LANGUAGE_WAIT_MS = 3000;

    /**
     * Handle state update from server
     * @param {Object} data - State data
     */
    function handleStateUpdate(data) {
        var seq = ++_stateSeq;
        // #3371: getLanguage() flips to the new code the moment a switch
        // starts, but t() keeps answering in the old locale until the file has
        // loaded. A state arriving in that window passed the check below
        // (same code) and was painted in the previous language, a TV in an
        // English game showing German. Hold it until the switch has settled.
        if (typeof BeatifyI18n !== 'undefined' && BeatifyI18n.isSwitching && BeatifyI18n.isSwitching()) {
            var settle = Promise.race([
                BeatifyI18n.languageReady(),
                new Promise(function(resolve) { setTimeout(resolve, LANGUAGE_WAIT_MS); })
            ]);
            settle.then(function() {
                if (seq !== _stateSeq) return;
                BeatifyI18n.initPageTranslations();
                _handleStateNow(data, seq);
            });
            return;
        }
        _handleStateNow(data, seq);
    }

    function _handleStateNow(data, seq) {
        // Play without a speaker: does this game play on the TV screen?
        _setTvTarget(data.browser_playback === 'tv');
        // Apply language from game state (Story 12.5, 16.3)
        // Must re-render after language loads to update dynamic content
        // Guard: skip if i18n unavailable
        if (typeof BeatifyI18n !== 'undefined' && data.language && data.language !== BeatifyI18n.getLanguage()) {
            // #1402-B8: setLanguage() normalizes an unsupported code to 'en' and
            // resolves with the EFFECTIVELY-APPLIED code. We must re-render only
            // when the applied locale actually differs from what we'd compare on
            // re-entry — otherwise a state carrying an unsupported language (e.g.
            // 'pt') loops forever: getLanguage() can never equal 'pt', so each
            // re-render re-enters this branch. Re-render with applied locale and
            // guard the recursion against the resolved (not requested) code.
            BeatifyI18n.setLanguage(data.language).then(function(appliedLang) {
                BeatifyI18n.initPageTranslations();
                if (appliedLang === BeatifyI18n.getLanguage()) {
                    // Re-render current view with correct language. The branch
                    // above won't re-fire because data.language is now stale vs
                    // the applied locale check below — but to be safe against an
                    // unsupported code (data.language !== appliedLang) we mutate
                    // the local copy so the recursive call's comparison settles.
                    if (data.language !== appliedLang) {
                        data = Object.assign({}, data, { language: appliedLang });
                    }
                    // #3371: a newer state arrived while the file loaded; it
                    // renders itself, this older one must not paint over it.
                    if (seq !== _stateSeq) return;
                    _handleStateNow(data, seq);
                }
            });
            // Don't render yet - wait for language to load
            return;
        }

        // #1705: hand the payload to the coalescer instead of rendering inline.
        // A burst of broadcasts now collapses to one render per frame and an
        // unchanged state skips the render entirely.
        _scheduleRender(data);
    }

    /**
     * Apply a state payload to the DOM (the heavy render). Invoked by the
     * #1705 coalescer at most once per animation frame with the latest payload
     * of a burst — never call this directly from the WS handler.
     * @param {Object} data - State data
     */
    function _applyFrame(data) {
        // #3365: the wipe covers the screen first and the new scene is drawn
        // under it. Frames arriving meanwhile only replace what gets drawn, so
        // the #1705 rule of one paint per change still holds.
        if (_sceneWipeHold) {
            _sceneWipeHold.data = data;
            return;
        }
        var from = _lastScenePhase;
        var noGame = !data.phase || (data.phase === 'END' && !data.game_id);
        _lastScenePhase = noGame ? null : data.phase;
        if (!noGame && shouldWipeScene(from, data.phase, _reducedMotion())) {
            var hold = { data: data };
            _sceneWipeHold = hold;
            var started = playSceneWipe(function() {
                _sceneWipeHold = null;
                if (hold.data) _renderFrame(hold.data);
            });
            if (started) return;
            _sceneWipeHold = null;
        }
        // #3379: leaving a pause, the pause card goes first, then the scene is drawn.
        if (!noGame && from === 'PAUSED' && data.phase !== 'PAUSED' && !_reducedMotion()) {
            var exitHold = { data: data };
            _sceneWipeHold = exitHold;
            var leaving = playPauseExit(function() {
                _sceneWipeHold = null;
                if (exitHold.data) _renderFrame(exitHold.data);
            });
            if (leaving) return;
            _sceneWipeHold = null;
        }
        _renderFrame(data);
        // #3379: a pause the room watched begin gets its entrance. A reload or a
        // reconnect into a pause (no scene before it) shows the final picture.
        if (!noGame && data.phase === 'PAUSED' && !!from && from !== 'PAUSED') playPauseEntrance();
    }

    // #3379: the pause has an entrance. The emoji drops in and settles, the
    // reason rises, then the word Pause and the hint follow. transform and
    // opacity only, like every TV motion.
    var PAUSE_EXIT_MS = 200;
    var PAUSE_ENTRANCE = [
        ['#dashboard-paused .dashboard-centered', [{ opacity: 0 }, { opacity: 1 }], 0, 200, 'linear'],
        ['#dashboard-pause-icon', [
            { transform: 'translateY(-160%)', opacity: 0 },
            { transform: 'translateY(6%)', opacity: 1, offset: 0.6 },
            { transform: 'translateY(-4%)', opacity: 1, offset: 0.82 },
            { transform: 'none', opacity: 1 }
        ], 100, 480, null],
        ['#dashboard-pause-title', [{ transform: 'translateY(24px)', opacity: 0 }, { transform: 'none', opacity: 1 }], 380, 300, null],
        ['#dashboard-pause-state', [{ opacity: 0 }, { opacity: 1 }], 520, 240, 'linear'],
        ['#dashboard-pause-message', [{ transform: 'translateY(10px)', opacity: 0 }, { transform: 'none', opacity: 1 }], 620, 260, null]
    ];

    function playPauseEntrance() {
        if (_reducedMotion()) return;
        PAUSE_ENTRANCE.forEach(function(step) {
            var el = document.querySelector(step[0]);
            if (!el || !el.animate) return;
            el.animate(step[1], {
                delay: step[2], duration: step[3], easing: step[4] || MOTION_EASE, fill: 'backwards'
            });
        });
    }

    /**
     * The pause card leaves in 200 ms, then onGone draws the next scene. Returns
     * false when the browser cannot animate: the caller then draws straight away.
     */
    function playPauseExit(onGone) {
        var card = document.querySelector('#dashboard-paused .dashboard-centered');
        var view = document.getElementById('dashboard-paused');
        if (!card || !card.animate || !view || view.classList.contains('hidden')) return false;
        var out = card.animate(
            [{ transform: 'none', opacity: 1 }, { transform: 'translateY(-16px)', opacity: 0 }],
            { duration: PAUSE_EXIT_MS, easing: 'ease-in', fill: 'forwards' }
        );
        setTimeout(function() {
            try {
                onGone();
            } finally {
                out.cancel();
            }
        }, PAUSE_EXIT_MS);
        return true;
    }

    function _renderFrame(data) {
        // #3365: read before any view draws. The last round frame is also the
        // only record of the order and scores the reveal starts from.
        if (data.phase !== 'REVEAL') cutRevealMotion();
        if (_motionGate && data.phase) _motionGate.enter(data.phase, data.round);
        if (data.phase === 'PLAYING') _boardBefore = snapshotBoard(data);
        // #3379: once per round this TV saw begin, never on a repeated frame.
        var roundStart = data.phase === 'PLAYING' && !!_motionGate && _motionGate.takeRoundStart();
        _applyStateRender(data);
        if (roundStart) playSpecialRoundAnnounce();
    }

    // #3379: the Finale x2 or tiebreaker pill is announced once at the start of
    // its round: it stands large in the middle of the screen, then flies to its
    // place in the chip strip. Same pill, only the way there is new. The round
    // already runs underneath; the content is dimmed with opacity while it flies.
    var ANNOUNCE_AT_MS = 150;
    var ANNOUNCE_MS = 1400;
    var ANNOUNCE_SCALE = 2.3;

    function playSpecialRoundAnnounce() {
        if (_reducedMotion()) return;
        var ids = ['dashboard-playoff-banner-playing', 'dashboard-finale-banner-playing'];
        var pill = null;
        for (var i = 0; i < ids.length && !pill; i++) {
            var el = document.getElementById(ids[i]);
            if (el && !el.classList.contains('hidden')) pill = el;
        }
        if (!pill || !pill.animate || !pill.getBoundingClientRect) return;
        var box = pill.getBoundingClientRect();
        var vw = window.innerWidth || document.documentElement.clientWidth || 0;
        var vh = window.innerHeight || document.documentElement.clientHeight || 0;
        if (!box.width || !vw || !vh) return;
        var big = Math.min(ANNOUNCE_SCALE, (vw * 0.9) / box.width);
        if (big <= 1) return;
        var at = 'translate(' + Math.round(vw / 2 - (box.left + box.width / 2)) + 'px,' +
            Math.round(vh / 2 - (box.top + box.height / 2)) + 'px) ';
        pill.classList.add('is-announcing');
        var fly = pill.animate(
            [
                { transform: at + 'scale(' + (big * 0.7).toFixed(2) + ')', opacity: 0 },
                { transform: at + 'scale(' + big.toFixed(2) + ')', opacity: 1, offset: 0.16 },
                { transform: at + 'scale(' + (big * 0.93).toFixed(2) + ')', opacity: 1, offset: 0.62 },
                { transform: 'none', opacity: 1 }
            ],
            { delay: ANNOUNCE_AT_MS, duration: ANNOUNCE_MS, easing: MOTION_EASE, fill: 'backwards' }
        );
        var done = function() { pill.classList.remove('is-announcing'); };
        fly.onfinish = done;
        fly.oncancel = done;
        var content = document.querySelector('#dashboard-playing .dashboard-playing-content');
        if (content && content.animate) {
            content.animate(
                [{ opacity: 0.35 }, { opacity: 0.35, offset: 0.55 }, { opacity: 1 }],
                { delay: ANNOUNCE_AT_MS, duration: ANNOUNCE_MS, easing: 'linear', fill: 'backwards' }
            );
        }
    }

    // #3365: the colour wipe between the scenes the room actually watches. A
    // first frame, a reconnect and PAUSED are no scene change the room saw.
    var SCENE_WIPE_PHASES = { LOBBY: true, PLAYING: true, REVEAL: true, END: true };
    var SCENE_WIPE_IN_MS = 220;
    var SCENE_WIPE_OUT_MS = 260;
    var _sceneWipeHold = null;
    var _lastScenePhase = null;

    function shouldWipeScene(from, to, reduced) {
        return !reduced && !!from && from !== to && !!SCENE_WIPE_PHASES[from] && !!SCENE_WIPE_PHASES[to];
    }

    /**
     * Cover the screen, run onCovered, uncover. Returns false when the browser
     * cannot animate: the caller then draws straight away.
     */
    function playSceneWipe(onCovered) {
        var el = document.getElementById('dashboard-wipe');
        if (!el || !el.animate) return false;
        el.style.transformOrigin = 'left center';
        var cover = el.animate(
            [{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }],
            { duration: SCENE_WIPE_IN_MS, easing: 'ease-in', fill: 'forwards' }
        );
        setTimeout(function() {
            try {
                onCovered();
            } finally {
                el.style.transformOrigin = 'right center';
                el.animate(
                    [{ transform: 'scaleX(1)' }, { transform: 'scaleX(0)' }],
                    { duration: SCENE_WIPE_OUT_MS, easing: 'ease-out' }
                );
                cover.cancel();
            }
        }, SCENE_WIPE_IN_MS);
        return true;
    }

    function _applyStateRender(data) {
        var phase = data.phase;

        // #1765: re-attach the per-player fields the server no longer duplicates
        // into every slim in-round leaderboard entry (score/connected/eliminated/
        // …) from data.players by name, so the TV rows/podium render unchanged.
        // Hydrate into a shallow COPY so the coalescer's retained payload keeps
        // its on-the-wire (slim) shape for equality checks (#1705).
        if (data.leaderboard) {
            data = Object.assign({}, data, {
                leaderboard: utils.hydrateLeaderboard(data.leaderboard, data.players)
            });
        }

        if (!phase || phase === 'END' && !data.game_id) {
            // No active game (server-CONFIRMED — see #1712: a dropped socket
            // does NOT reach here, so it never shows this screen).
            showView('dashboard-no-game');
            stopCountdown();
            return;
        }

        // #2702: the beats belong to one reveal. Anything that is not REVEAL
        // ends them, which is what lets a fast next round cut the staging.
        // #3604: the song-start hint belongs to the reveal it waits on.
        if (phase !== 'REVEAL') {
            stopRevealStaging();
            setSongStartHint(null);
        }

        // #2958: "Round 7", not "Round 7 of 266", when the game has no cap.
        // Both round chips (PLAYING and REVEAL) follow the same rule.
        if (utils.applyRoundTotal) {
            utils.applyRoundTotal(document.querySelectorAll('.chip-round'), data);
        }

        switch (phase) {
            case 'LOBBY':
                stopCountdown();
                showView('dashboard-lobby');
                renderLobbyView(data);
                break;
            case 'PLAYING':
                showView('dashboard-playing');
                renderPlayingView(data);
                break;
            case 'REVEAL':
                stopCountdown();
                showView('dashboard-reveal');
                renderRevealView(data);
                break;
            case 'END':
                stopCountdown();
                showView('dashboard-end');
                renderEndView(data);
                // After everything is on the screen: chips, awards and the
                // next-step line all take height from the podium. Again once
                // the web font has changed the text sizes.
                fitEndScreen();
                if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitEndScreen);
                break;
            case 'PAUSED':
                stopCountdown();
                renderPausedView(data);
                showView('dashboard-paused');
                break;
            default:
                debug('[Dashboard] Unknown phase:', phase);
        }
    }

    /**
     * #2552: the paused screen names the actual reason.
     *
     * `pause_reason` has been in the state payload all along
     * (game/serializers.py) and the dashboard ignored it, so a speaker failure
     * told the room the host had disconnected — in front of a host standing
     * next to the TV. The guests' phones meanwhile read "check your media
     * player", which is not theirs to check.
     */
    function renderPausedView(state) {
        var el = document.getElementById('dashboard-pause-message');
        if (!el) return;
        var reason = state && state.pause_reason;

        // #2645: a pause the host set is an announcement, and the TV is where
        // it is read. The reason takes the headline and "Pause" drops to the
        // small line, so the room learns *why* the music stopped instead of
        // being told, in the largest type on the wall, only that it did.
        var announce = hostPauseAnnouncement(reason);
        var iconEl = document.getElementById('dashboard-pause-icon');
        if (iconEl) iconEl.textContent = announce ? announce.emoji : '⏸';
        var titleEl = document.getElementById('dashboard-pause-title');
        if (titleEl) {
            titleEl.textContent = announce
                ? announce.headline
                : utils.t('game.paused', 'Game Paused');
            titleEl.classList.toggle('is-announcement', !!(announce && announce.named));
        }
        // Kept in the accent colour rather than grey: the whole cost of this
        // layout is that a glance reads the reason and not the state, and a
        // grey line at this size would not be read at all.
        var stateEl = document.getElementById('dashboard-pause-state');
        if (stateEl) {
            var named = !!(announce && announce.named);
            stateEl.classList.toggle('hidden', !named);
            stateEl.textContent = named ? utils.t('game.pausedLabel', 'Pause') : '';
        }

        if (announce) {
            // The one thing the room needs to know, and the one thing Stop
            // could never promise: the clock is not running.
            el.setAttribute('data-i18n', 'game.pausedGuessesSaved');
            el.textContent = utils.t('game.pausedGuessesSaved', 'Your guesses are saved');
            return;
        }

        var key = 'game.waitingForHost';
        var fallback = 'Waiting for host to reconnect...';
        if (reason === 'media_player_error') {
            key = 'game.pausedSpeaker';
            fallback = 'The music has stopped for a moment — the host is on it';
        } else if (reason === 'no_songs_available') {
            key = 'game.pausedNoSongs';
            fallback = 'No more songs left — the host decides what happens next';
        }
        el.setAttribute('data-i18n', key);
        el.textContent = utils.t(key, fallback);
    }

    /**
     * #2645: the host-pause announcement, for the TV.
     *
     * dashboard.js is a standalone IIFE bundle and cannot import
     * `js/host-pause.js`, which is where the canonical list lives for the two
     * ESM bundles. This is the second copy, and
     * `__tests__/host-pause-2645.test.js` fails the moment the two disagree —
     * a reason added in only one of them would render on the TV as its raw
     * code, in poster size, in front of the whole room.
     */
    var HOST_PAUSE_GENERIC = 'host_pause';
    var HOST_PAUSE_TILES = [
        { code: 'host_pause_food', emoji: '🍕', titleKey: 'game.pauseReasonFood' },
        { code: 'host_pause_door', emoji: '🚪', titleKey: 'game.pauseReasonDoor' },
        { code: 'host_pause_away', emoji: '⏸', titleKey: 'game.pauseReasonAway' },
    ];

    function hostPauseAnnouncement(reason) {
        for (var i = 0; i < HOST_PAUSE_TILES.length; i++) {
            if (HOST_PAUSE_TILES[i].code === reason) {
                return {
                    emoji: HOST_PAUSE_TILES[i].emoji,
                    headline: utils.t(HOST_PAUSE_TILES[i].titleKey),
                    named: true,
                };
            }
        }
        if (reason === HOST_PAUSE_GENERIC) {
            // Paused without picking a tile — the room is told that much.
            return { emoji: '⏸', headline: utils.t('game.paused', 'Game Paused'), named: false };
        }
        return null;
    }

    /**
     * #2554: show or clear the "song stopped" chip in the PLAYING strip.
     *
     * `song_stopped` is an event, not part of the state payload, so the chip is
     * pinned to the round it arrived in and clears itself when the next round
     * renders.
     */
    /**
     * #3604: the "next song is loading" pill over the reveal view.
     * Only a TV that is showing the reveal turns it on, so a notice that races
     * the next PLAYING state cannot linger into a later reveal.
     * @param {?string} mode - 'loading', 'failed', or null to hide it
     */
    function setSongStartHint(mode) {
        var hint = document.getElementById('dashboard-song-hint');
        if (!hint) return;
        if (mode) {
            var reveal = document.getElementById('dashboard-reveal');
            if (!reveal || reveal.classList.contains('hidden')) return;
        }
        hint.classList.toggle('song-hint--failed', mode === 'failed');
        hint.classList.toggle('hidden', !mode);
    }

    function setSongStoppedChip(visible) {
        var chip = document.getElementById('dashboard-song-stopped');
        if (chip) chip.classList.toggle('hidden', !visible);
    }

    // ============================================
    // Lobby View (AC 10.4.2)
    // ============================================

    /**
     * Render lobby view with QR code and player list
     * @param {Object} data - State data
     */
    function renderLobbyView(data) {
        var players = data.players || [];

        // Render QR code
        if (data.join_url) {
            renderQRCode(data.join_url);
        }

        // #1713: always surface the join URL as large, readable text beneath the
        // QR so a guest whose camera can't lock the code (or who prefers to type
        // it) has a fallback — and so there's a real address on screen if the QR
        // library itself fails to load. Single most important join affordance,
        // so it must never be a single point of failure.
        var joinUrlEl = document.getElementById('dashboard-join-url');
        if (joinUrlEl) {
            // #1756: localize the aria-label (was a hardcoded English "Join address").
            joinUrlEl.setAttribute('aria-label', utils.t('dashboard.joinAddressLabel', 'Join address'));
            if (data.join_url) {
                renderJoinUrl(joinUrlEl, data.join_url);
                joinUrlEl.classList.remove('hidden');
            } else {
                joinUrlEl.textContent = '';
                joinUrlEl.classList.add('hidden');
            }
        }

        // Render game settings indicator (top-right corner)
        renderGameSettings(data);

        // #2647: the sentence across the empty middle of the lobby. The room
        // used to find out in round 2, at the first skull, that Sudden Death
        // was on — the server has sent every flag all along, no screen said so.
        // Shared with the guest's phone (player-lobby.js) so both read the same
        // words; utils owns the wording so they cannot drift.
        utils.renderLobbyBrief(document.getElementById('dashboard-lobby-brief'), data);

        // #4009: who won last time. TV only — the guests' phones get the same
        // field in their lobby state and deliberately do not render it.
        renderLastGameLine(document.getElementById('dashboard-last-game'), data.last_game);

        // #2959: the count heads the name wall ("4 players in"). It replaces
        // both the "Players" heading and the "N players joined" line under the
        // QR (#1402-B8), so the number is said once, next to the names.
        renderPlayersIn(document.getElementById('dashboard-players-in'), players.length);

        // Render the name wall
        renderPlayerList(players);
    }

    /**
     * #4009: "Mia & Tom", "Mia, Tom & Lisa". The server stores a tie as one
     * "Mia, Tom" string and splits it; this only joins the names for reading.
     * @param {Array<string>} names
     * @returns {string}
     */
    function joinWinnerNames(names) {
        if (names.length <= 1) return names.join('');
        return names.slice(0, -1).join(', ') + ' & ' + names[names.length - 1];
    }

    /**
     * #4009: when the last game was. The weekday ("Friday") while it is less
     * than a week back, the day and month ("04.12.") after that — a bare
     * weekday a week or more ago would point at the wrong day.
     * @param {string} iso - stored game date (UTC ISO)
     * @param {string} lang - UI language
     * @param {Date} now
     * @returns {string} '' when the date cannot be read
     */
    function lastGameWhen(iso, lang, now) {
        var played = new Date(iso);
        if (isNaN(played.getTime())) return '';
        var dayStart = function(d) { return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); };
        var days = Math.round((dayStart(now) - dayStart(played)) / 86400000);
        try {
            if (days >= 0 && days < 7) {
                return new Intl.DateTimeFormat(lang, { weekday: 'long' }).format(played);
            }
            return new Intl.DateTimeFormat(lang, { day: '2-digit', month: '2-digit' }).format(played);
        } catch (e) {
            return '';
        }
    }

    /**
     * #4009: the lobby line about the last party game, as text segments.
     *
     * "🏆 Last time: Lisa won with 142 points · 80s Hits · Friday". Gold
     * trophy, white name, cyan points, the rest muted (DESIGN.md: gold is the
     * winner's, cyan the numbers'). Segments rather than HTML so a player name
     * can never be markup. Returns null when there is nothing to say: the
     * server leaves `last_game` out for no party game yet, a game older than
     * 30 days or one without a winner.
     *
     * @param {?Object} lastGame - state.last_game: {winners, score, playlist, date}
     * @param {function(string, Object=): string} translate
     * @param {string} lang
     * @param {Date} now
     * @returns {?Array<{text: string, cls: string}>}
     */
    function lastGameSegments(lastGame, translate, lang, now) {
        if (!lastGame || !Array.isArray(lastGame.winners)) return null;
        var names = lastGame.winners.filter(function(n) { return typeof n === 'string' && n; });
        if (!names.length) return null;
        var tied = names.length > 1;
        var template = translate(tied ? 'dashboard.lastGameTied' : 'dashboard.lastGameWon');
        var slots = {
            '{name}': { text: names[0], cls: 'last-game-name' },
            '{names}': { text: joinWinnerNames(names), cls: 'last-game-name' },
            '{score}': { text: String(lastGame.score || 0), cls: 'last-game-score' },
        };
        var segments = [{ text: '🏆', cls: 'last-game-trophy' }, { text: ' ', cls: '' }];
        template.split(/(\{names?\}|\{score\})/).forEach(function(part) {
            if (!part) return;
            segments.push(slots[part] || { text: part, cls: '' });
        });
        var tail = [];
        if (typeof lastGame.playlist === 'string' && lastGame.playlist) tail.push(lastGame.playlist);
        var when = lastGameWhen(lastGame.date, lang, now);
        if (when) tail.push(when);
        if (tail.length) segments.push({ text: ' · ' + tail.join(' · '), cls: '' });
        return segments;
    }

    /**
     * #4009: write the "Last time" line into the lobby, or hide it.
     * @param {?Element} el
     * @param {?Object} lastGame - state.last_game
     */
    function renderLastGameLine(el, lastGame) {
        if (!el) return;
        var lang = (typeof BeatifyI18n !== 'undefined' && BeatifyI18n.getLanguage) ? BeatifyI18n.getLanguage() : 'en';
        var segments = lastGameSegments(lastGame, utils.t, lang, new Date());
        el.textContent = '';
        if (!segments) {
            el.classList.add('hidden');
            return;
        }
        segments.forEach(function(seg) {
            if (!seg.cls) {
                el.appendChild(document.createTextNode(seg.text));
                return;
            }
            var span = document.createElement('span');
            span.className = seg.cls;
            if (seg.cls === 'last-game-trophy') span.setAttribute('aria-hidden', 'true');
            span.textContent = seg.text;
            el.appendChild(span);
        });
        el.classList.remove('hidden');
    }

    /**
     * Render game settings indicator (rounds, difficulty)
     * @param {Object} data - State data with total_rounds and difficulty
     */
    function renderGameSettings(data) {
        var el = document.getElementById('dashboard-game-settings');
        if (!el) return;

        var rounds = data.total_rounds || 10;
        var difficulty = data.difficulty || 'normal';

        // Translate difficulty label
        var difficultyLabel = t('admin.difficulty' + difficulty.charAt(0).toUpperCase() + difficulty.slice(1), difficulty);

        // #2958: an uncapped game has no round count worth printing — the
        // number would only be the size of the song pool.
        var roundsLabel = utils.isOpenEnded && utils.isOpenEnded(data)
            ? utils.t('dashboard.allSongs', 'All songs')
            : rounds + ' ' + utils.t('dashboard.rounds', 'rounds');
        el.textContent = roundsLabel + ' • ' + difficultyLabel;
    }

    /**
     * #2504: keep the way in on screen while the game runs.
     *
     * The corner is shown during PLAYING and REVEAL and hidden on a rule the
     * host cannot argue with, because a judgement call here would be a setting
     * nobody wants to make mid-party:
     *
     *   - Sudden Death is armed — whoever joins now is out in the next round.
     *   - fewer than three songs remain — the average score a latecomer
     *     inherits cannot carry a game across two rounds.
     *
     * Both values ride along in every state broadcast, so this needs no new
     * server field.
     *
     * @param {Object} data - State data
     */
    function renderJoinCorner(data) {
        var el = document.getElementById('dashboard-join-corner');
        if (!el) return;

        var remaining = data.songs_remaining;
        var tooLate = (typeof remaining === 'number') && remaining < 3;
        var show = !!data.join_url && !data.sudden_death_mode && !tooLate;

        el.classList.toggle('hidden', !show);
        el.setAttribute('aria-hidden', show ? 'false' : 'true');
        // #2833/#2834: the corner is fixed and paints over what lies beneath;
        // the stylesheet keeps its footprint free while this class is on.
        if (document.body) document.body.classList.toggle('join-corner-open', show);
        if (!show) return;

        renderQRCode(data.join_url, 'join-corner-qr', 96);

        var urlEl = document.getElementById('join-corner-url');
        if (urlEl) {
            // The full address does not fit next to a 96 px code on a TV seen
            // from the sofa. The path is what a guest types; the host is on the
            // same network and knows the host part.
            urlEl.textContent = String(data.join_url).replace(/^https?:\/\/[^/]*/, '\u2026');
        }
    }

    /**
     * #2504: hide the corner outside the two phases that show it.
     */
    function hideJoinCorner() {
        if (document.body) document.body.classList.remove('join-corner-open');
        var el = document.getElementById('dashboard-join-corner');
        if (!el) return;
        el.classList.add('hidden');
        el.setAttribute('aria-hidden', 'true');
    }

    /**
     * Render QR code for joining game
     * @param {string} joinUrl - URL to encode
     */
    function renderQRCode(joinUrl, containerId, size) {
        var id = containerId || 'dashboard-qr-code';
        var container = document.getElementById(id);
        if (!container) return;

        // Skip re-render if URL hasn't changed (prevents flicker). #2504 added a
        // second, smaller code in the corner during play, so the guard is kept
        // per container — one shared variable made the corner render once and
        // then never again after the lobby had drawn the same URL.
        if (lastQRCodeUrl[id] === joinUrl) return;
        lastQRCodeUrl[id] = joinUrl;

        // Clear previous
        container.innerHTML = '';

        if (typeof QRCode !== 'undefined') {
            new QRCode(container, {
                text: joinUrl,
                width: size || 200,
                height: size || 200,
                colorDark: '#000000',
                colorLight: '#ffffff',
                correctLevel: QRCode.CorrectLevel.M
            });
        } else {
            // #1713: QR library failed to load — don't dead-end on "unavailable".
            // The readable join URL rendered beneath the QR (renderLobbyView) is
            // the fallback, so point the guest at it.
            container.innerHTML = '<p class="dashboard-qr-fallback">' +
                utils.escapeHtml(utils.t('dashboard.qrUnavailable', 'Scan unavailable — enter the web address below')) +
                '</p>';
        }
    }

    /**
     * #2959: how many columns the name wall gets for a player count.
     *
     * A fixed rule instead of a fit-to-width calculation, so the wall looks the
     * same on every TV: three columns hold up to six names in two rows, four
     * columns from seven, five from thirteen. The tiles shrink with each step
     * so the right half stays filled without scrolling for a normal party.
     *
     * @param {number} count - players in the lobby
     * @param {Array<string>} [names] - player names; long ones lower the count (#3398)
     * @returns {number} 2, 3, 4 or 5
     */
    function lobbyWallColumns(count, names) {
        var cols = 3;
        if (count >= 13) cols = 5;
        else if (count >= 7) cols = 4;
        // #3398: a tile is only as wide as its column, so on a wide-but-few wall
        // a name like "QA-Tester" was cut to "QA-Te…" while the screen had
        // room. Step down to fewer, wider columns until the longest name fits.
        // Budgets are characters per column count, kept on the safe side for
        // the wide display font.
        var budget = { 2: 12, 3: 7, 4: 6, 5: 6 };
        var longest = 0;
        (Array.isArray(names) ? names : []).forEach(function(n) {
            longest = Math.max(longest, String(n == null ? '' : n).length);
        });
        // Two columns only while the wall stays short enough not to scroll.
        var minCols = count > 8 ? 3 : 2;
        while (cols > minCols && longest > budget[cols]) cols--;
        return cols;
    }

    /**
     * #2959: split a join URL into the two lines the TV shows.
     *
     * The protocol goes (nobody types "http://" off a TV), and the break sits
     * in front of `game=` — never inside the game ID, which used to wrap
     * wherever the box ran out ("…pjdG4N36 / 2V0") and could not be typed.
     * A URL without `game=` stays one line.
     *
     * @param {string} url - the join URL from the state payload
     * @returns {{head: string, id: string}} `id` is '' when there is no `game=`
     */
    function splitJoinUrl(url) {
        var text = String(url == null ? '' : url).replace(/^[a-z][a-z0-9+.-]*:\/\//i, '');
        var at = text.indexOf('game=');
        if (at <= 0) return { head: text, id: '' };
        return { head: text.slice(0, at), id: text.slice(at) };
    }

    /**
     * Write the two-line join address (#2959). Built from text nodes, never
     * innerHTML: the URL comes off the wire.
     */
    function renderJoinUrl(el, url) {
        var parts = splitJoinUrl(url);
        while (el.firstChild) el.removeChild(el.firstChild);
        var head = document.createElement('span');
        head.className = 'join-url-head';
        head.textContent = parts.head;
        el.appendChild(head);
        if (parts.id) {
            var id = document.createElement('span');
            id.className = 'join-url-id';
            id.textContent = parts.id;
            el.appendChild(id);
        }
    }

    /**
     * The name wall's heading: "{n} players in", with the number in the
     * accent colour (#2959).
     */
    function renderPlayersIn(el, count) {
        if (!el) return;
        var key = count === 1 ? 'lobby.playersInOne' : 'lobby.playersIn';
        var fallback = count === 1 ? '{n} player in' : '{n} players in';
        var template = utils.t(key, fallback);
        var at = template.indexOf('{n}');
        while (el.firstChild) el.removeChild(el.firstChild);
        if (at === -1) {
            el.textContent = template;
            return;
        }
        el.appendChild(document.createTextNode(template.slice(0, at)));
        var num = document.createElement('span');
        num.className = 'players-in-count';
        num.textContent = String(count);
        el.appendChild(num);
        el.appendChild(document.createTextNode(template.slice(at + 3)));
    }

    /**
     * One name tile: avatar initial + name (#2959).
     */
    function buildPlayerTile(player, isNew) {
        var name = String(player.name == null ? '' : player.name);
        var tile = document.createElement('div');
        tile.className = 'dashboard-player-card';
        if (isNew) tile.classList.add('is-new');
        if (player.connected === false) tile.classList.add('dashboard-player-card--disconnected');

        var avatar = document.createElement('span');
        avatar.className = 'dashboard-player-avatar';
        avatar.setAttribute('aria-hidden', 'true');
        avatar.textContent = name.trim().charAt(0).toUpperCase();
        avatar.style.background = endAvatarGradient(name);
        tile.appendChild(avatar);

        var label = document.createElement('span');
        label.className = 'dashboard-player-name';
        label.textContent = name;
        tile.appendChild(label);

        if (player.connected === false) {
            var away = document.createElement('span');
            away.className = 'away-badge';
            away.textContent = '(' + utils.t('lobby.away', 'away') + ')';
            tile.appendChild(away);
        }
        return tile;
    }

    /**
     * Bring an existing tile in line with the player's current state (#2964).
     * Only the away state can change on a tile; the name is its key.
     */
    function syncPlayerTile(tile, player) {
        var away = player.connected === false;
        tile.classList.toggle('dashboard-player-card--disconnected', away);
        var badge = tile.querySelector('.away-badge');
        if (away && !badge) {
            badge = document.createElement('span');
            badge.className = 'away-badge';
            badge.textContent = '(' + utils.t('lobby.away', 'away') + ')';
            tile.appendChild(badge);
        } else if (!away && badge) {
            tile.removeChild(badge);
        }
    }

    /**
     * Render the lobby name wall (#2959): a grid of large name tiles, the
     * newest joiner glowing cyan for a moment, and a dashed "waiting for
     * more…" tile at the end.
     *
     * #2964: the wall is updated in place, keyed by name. It used to be
     * cleared and rebuilt on every render, and a join renders twice (the join
     * broadcast, then the guest's phone finishing or skipping the onboarding
     * tour flips `onboarded`), so every name on the TV vanished and slid back
     * in twice per guest. Now a tile is created once, when its player first
     * appears — only that tile animates — and a render that changes nothing
     * the wall shows (same names, same order, same away state) touches no DOM.
     *
     * @param {Array} players
     */
    function renderPlayerList(players) {
        var listEl = document.getElementById('dashboard-player-list');
        if (!listEl) return;

        // Story 11.4: Sort players - connected first, then disconnected
        var sortedPlayers = players.slice().sort(function(a, b) {
            if (a.connected !== b.connected) {
                return a.connected ? -1 : 1;
            }
            return 0;
        });

        // The waiting tile's words follow the TV language, which can change
        // without the players changing.
        var waitingText = utils.t('lobby.waitingForMore', 'waiting for more…');
        var waitingTile = listEl.querySelector('.dashboard-player-card--waiting');
        if (waitingTile && waitingTile.textContent !== waitingText) waitingTile.textContent = waitingText;

        // #2964: one join, one update. Everything else in the payload (scores,
        // onboarding …) is invisible here.
        var signature = sortedPlayers.map(function(p) {
            return String(p.name) + (p.connected === false ? '\u0000away' : '');
        }).join('\u0001');
        if (listEl.getAttribute('data-wall') === signature) return;
        listEl.setAttribute('data-wall', signature);
        listEl.setAttribute('data-cols', String(lobbyWallColumns(sortedPlayers.length, sortedPlayers.map(function(p) { return p.name; }))));

        // Index the tiles already on screen by player name.
        var existing = {};
        var waiting = null;
        var child = listEl.firstElementChild;
        while (child) {
            var key = child.getAttribute('data-player');
            if (key !== null) existing[key] = child;
            else if (child.classList.contains('dashboard-player-card--waiting')) waiting = child;
            child = child.nextElementSibling;
        }

        var desired = sortedPlayers.map(function(player) {
            var name = String(player.name == null ? '' : player.name);
            var tile = existing[name];
            if (tile) {
                delete existing[name];
                syncPlayerTile(tile, player);
            } else {
                // First appearance: the only tile that animates.
                tile = buildPlayerTile(player, true);
                tile.setAttribute('data-player', name);
                scheduleNewTileFade(tile);
            }
            return tile;
        });

        // Players who left.
        Object.keys(existing).forEach(function(name) {
            listEl.removeChild(existing[name]);
        });

        if (!waiting) {
            waiting = document.createElement('div');
            waiting.className = 'dashboard-player-card dashboard-player-card--waiting';
            waiting.textContent = waitingText;
        }
        desired.push(waiting);

        // Sync the order; nodes already in place are not moved.
        for (var i = 0; i < desired.length; i++) {
            if (listEl.children[i] !== desired[i]) {
                listEl.insertBefore(desired[i], listEl.children[i] || null);
            }
        }
    }

    /** Drop the cyan "just joined" glow after two seconds (#2959). */
    function scheduleNewTileFade(tile) {
        setTimeout(function() {
            tile.classList.remove('is-new');
        }, 2000);
    }

    // ============================================
    // Playing View (AC 10.4.3)
    // ============================================

    /**
     * Render playing view with blurred album art, timer, and leaderboard
     * @param {Object} data - State data
     */
    function renderPlayingView(data) {
        var song = data.song || {};
        var players = data.players || [];

        renderJoinCorner(data);

        // #2554: a stop belongs to the round it happened in.
        lastRenderedRound = data.round;
        if (songStoppedRound !== data.round) {
            songStoppedRound = null;
            setSongStoppedChip(false);
        }

        // Update round indicator
        var currentRound = document.getElementById('dashboard-current-round');
        var totalRounds = document.getElementById('dashboard-total-rounds');
        if (currentRound) currentRound.textContent = data.round || 1;
        if (totalRounds) totalRounds.textContent = data.total_rounds || 10;

        // Issue #23: Show/hide intro round badge
        var introBadge = document.getElementById('dashboard-intro-badge');
        if (introBadge) {
            if (data.is_intro_round) {
                introBadge.classList.remove('hidden');
                introBadge.classList.remove('chip-badge--sample-stopped');
                var badgeText = introBadge.querySelector('[data-i18n]');
                if (data.intro_stopped) {
                    introBadge.classList.add('intro-badge--stopped');
                    if (badgeText) {
                        badgeText.setAttribute('data-i18n', 'game.introStopped');
                        badgeText.textContent = utils.t('game.introStopped') || 'Intro complete!';
                    }
                } else {
                    introBadge.classList.remove('intro-badge--stopped');
                    if (badgeText) {
                        badgeText.setAttribute('data-i18n', 'game.introRound');
                        badgeText.textContent = utils.t('game.introRound') || 'INTRO ROUND';
                    }
                }
            } else if (data.sample_stopped) {
                // #3152: the host set a song length shorter than the answer
                // time and it has run out. The speaker is silent on purpose;
                // the same chip, in its stopped state, says so.
                introBadge.classList.remove('hidden');
                introBadge.classList.add('intro-badge--stopped');
                introBadge.classList.add('chip-badge--sample-stopped');
                var sampleText = introBadge.querySelector('[data-i18n]');
                if (sampleText) {
                    sampleText.setAttribute('data-i18n', 'game.sampleStopped');
                    sampleText.textContent = utils.t('game.sampleStopped') || 'Song over · keep guessing';
                }
            } else {
                introBadge.classList.add('hidden');
                introBadge.classList.remove('intro-badge--stopped');
                introBadge.classList.remove('chip-badge--sample-stopped');
            }
        }

        // Issue #442: Show/hide Closest Wins badge
        var closestBadge = document.getElementById('dashboard-closest-wins-badge');
        if (closestBadge) {
            if (data.closest_wins_mode) {
                closestBadge.classList.remove('hidden');
            } else {
                closestBadge.classList.add('hidden');
            }
        }

        // #2586: the larger notice, for the one round after the host changed
        // timer or difficulty.
        var settingsNotice = document.getElementById('dashboard-round-settings-notice');
        if (settingsNotice) {
            var settingsNoticeText = utils.roundSettingsNoticeText
                ? utils.roundSettingsNoticeText(data.round_settings_notice, true)
                : '';
            settingsNotice.textContent = settingsNoticeText;
            settingsNotice.classList.toggle('hidden', !settingsNoticeText);
        }

        // Update album art (blurred - AC 10.4.3)
        // #1767: unchanged-src short-circuit (mirrors handleMetadataUpdate +
        // player-game.js/player-reveal.js). renderPlayingView runs on EVERY changed
        // PLAYING broadcast (each vote/submission tick passes the #1705 coalescer);
        // reassigning albumArt.src — even to the same URL — re-runs the image load
        // algorithm (re-decode + paint) on weak TV hardware. Track the last
        // requested URL on the element (album_art can be relative, so the resolved
        // .src is unreliable) and skip when unchanged.
        var albumArt = document.getElementById('dashboard-album-art');
        if (albumArt) {
            var newArtSrc = song.album_art || '/beatify/static/img/no-artwork.svg';
            if (albumArt._beatifyRequestedSrc !== newArtSrc) {
                albumArt._beatifyRequestedSrc = newArtSrc;
                albumArt.onerror = function() {
                    // Reset so a later retry with the same URL re-attempts the load.
                    this._beatifyRequestedSrc = null;
                    this.src = '/beatify/static/img/no-artwork.svg';
                };
                albumArt.src = newArtSrc;
            }
        }

        // #3095: say on the TV what the phones say — the intro round is
        // waiting for the host. Follows the flag on every playing frame, so
        // the frame that clears it takes the card away again.
        var introWait = document.getElementById('dashboard-intro-wait');
        if (introWait) {
            var introWaiting = !!data.intro_splash_pending;
            introWait.classList.toggle('is-visible', introWaiting);
            introWait.setAttribute('aria-hidden', introWaiting ? 'false' : 'true');
        }

        // #3027: while the intro splash waits for the host, the deadline in
        // the frame is only a placeholder (round_manager re-stamps it on
        // confirm). Hold the timer full instead of counting it down to a
        // critical-red 0 while no music plays. stopCountdown() also forgets
        // the tracked deadline, so the frame that clears the flag restarts it.
        var songTimer = renderSongTimer(data, players);
        if (songTimer) {
            // #4299: no countdown on the "♪ Song" timer; the round ends when
            // everyone has answered or the song ends.
            stopCountdown();
        } else if (data.intro_splash_pending) {
            stopCountdown();
            showRestingTimer(data.round_duration);
        } else if (data.deadline && data.deadline !== lastCountdownDeadline) {
            // Start countdown — #1705: (re)start ONLY when the round's deadline
            // actually changes. On a plain re-render (a submission/score update
            // that reuses the same deadline) the running 1Hz timer must keep
            // ticking instead of being torn down + recreated on every broadcast.
            lastCountdownDeadline = data.deadline;
            // #1662: pass the server's relative seconds_remaining so the
            // countdown anchors to the client's own clock (skew-immune).
            startCountdown(data.deadline, data.seconds_remaining);
        }

        // Render leaderboard with submission indicators and bet badges
        renderLeaderboard(data.leaderboard || [], players, 'dashboard-leaderboard', true, true, songTimer);
        renderGhostLeague(data.ghost_league, 'ghost-league-playing');

        // Update round statistics (Story 16.4)
        renderRoundStats(data, players);

        // Issue #827: Sudden-Death FINAL banner (2 players left).
        renderSuddenDeathFinalBanner(data, 'sd-final-banner-playing');

        // #2719 / #2722: say why the deciding round is different — doubled
        // points, or an extra song because the top of the table is tied.
        renderFinaleDoubleBanner(data, 'dashboard-finale-banner-playing');
        renderFinalePlayoffBanner(data, 'dashboard-playoff-banner-playing');

        // #3557: Title & Artist race — the room watches the guesses land.
        renderDashboardRacePanel(data);
    }

    /**
     * #3557: the Title & Artist race on the TV during PLAYING — who holds the
     * title and the artist so far, and everyone's guesses, newest first. Hidden
     * outside a race. The server never sends the answer mid-round: a correct
     * guess reaches the TV as "found the title", without its text.
     * @param {Object} data - PLAYING state payload
     */
    function renderDashboardRacePanel(data) {
        var panel = document.getElementById('dashboard-race-panel');
        if (!panel) return;
        var race = (data && data.title_artist_mode && data.title_artist_race_mode
            && data.title_artist_challenge && data.title_artist_challenge.race) || null;
        if (!race) {
            panel.classList.add('hidden');
            return;
        }
        panel.classList.remove('hidden');
        var statusEl = document.getElementById('dashboard-race-status');
        var feedEl = document.getElementById('dashboard-race-feed');
        if (statusEl) statusEl.innerHTML = utils.raceChipsHtml(race);
        if (feedEl) {
            var html = utils.raceFeedHtml(race.feed);
            if (feedEl._raceHtml !== html) {
                feedEl.innerHTML = html;
                feedEl._raceHtml = html;
            }
        }
    }

    /**
     * Render round statistics below leaderboard (Story 16.4)
     * @param {Object} data - State data
     * @param {Array} players - Players array
     */
    function renderRoundStats(data, players) {
        debug('[Dashboard] renderRoundStats called, players:', players);
        debug('[Dashboard] data.players:', data.players);

        // Calculate submission count
        // #3055: count only players still in the round — the same predicate as
        // the phone (player-game.js) and the server (player_registry.py).
        // Eliminated players, playoff spectators and guests the host sat out
        // never submit, so counting them left the TV at e.g. "5/8" forever.
        var submitted = 0;
        var activePlayers = players.filter(function(p) {
            return !p.eliminated && !p.playoff_spectator && !p.sat_out_by_host;
        });
        var total = activePlayers.length;
        activePlayers.forEach(function(p) {
            if (p.submitted) submitted++;
        });

        debug('[Dashboard] Submissions:', submitted, '/', total);

        // #3563: a Title & Artist race has no "submitted" state (unlimited
        // attempts), so the chip would sit at 0/N all round. Same check as the
        // phone (isTitleArtistRaceMode in player-utils.js, #3557). Toggled each
        // render so the chip returns in the next non-race round / game.
        var raceMode = !!(data && data.title_artist_mode && data.title_artist_race_mode);
        var meterEl = document.getElementById('dashboard-submissions-meter');
        if (meterEl) meterEl.classList.toggle('hidden', raceMode);

        var submissionsEl = document.getElementById('dashboard-submissions');
        if (submissionsEl) {
            submissionsEl.textContent = submitted + '/' + total;
            debug('[Dashboard] Updated submissions element');
        } else {
            console.warn('[Dashboard] dashboard-submissions element not found');
        }

        // Time remaining is already shown in the main timer, but we update the stat too
        var timeEl = document.getElementById('dashboard-time-remaining');
        // #3027: a pending intro splash holds the timer (renderPlayingView).
        if (timeEl && data.deadline && !data.intro_splash_pending) {
            // #1662: prefer the server's relative seconds_remaining (skew-immune)
            // over subtracting the server wall-clock deadline from a possibly
            // wrong client clock. Fall back to the absolute deadline if absent.
            var remaining = (typeof data.seconds_remaining === 'number')
                ? Math.max(0, data.seconds_remaining)
                : Math.max(0, Math.ceil((data.deadline - Date.now()) / 1000));
            timeEl.textContent = remaining + 's';
        }
    }

    /**
     * Start countdown timer (AC 10.4.3)
     * @param {number} deadline - Server deadline timestamp in milliseconds
     * @param {number} [secondsRemaining] - Server-computed *relative* seconds
     *   left. #1662: when present, the countdown re-anchors to the CLIENT's own
     *   clock (skew-immune) instead of subtracting the server wall-clock
     *   `deadline` from a possibly-wrong client `Date.now()`. Mirrors the
     *   TA-vote timer (player-reveal.js). Absent → fall back to raw `deadline`.
     */
    function startCountdown(deadline, secondsRemaining) {
        stopCountdown();

        var timerElement = document.getElementById('dashboard-timer');
        var timeStatEl = document.getElementById('dashboard-time-remaining');
        if (!timerElement) return;

        timerElement.classList.remove('timer--warning', 'timer--critical');

        // #1662: derive a CLIENT-LOCAL deadline from the server's relative
        // remaining seconds so a wrong client clock can't skew the countdown.
        var effectiveDeadline =
            (typeof secondsRemaining === 'number' && isFinite(secondsRemaining))
                ? Date.now() + secondsRemaining * 1000
                : deadline;

        function updateCountdown() {
            var now = Date.now();
            var remaining = Math.max(0, Math.ceil((effectiveDeadline - now) / 1000));

            timerElement.textContent = remaining;

            // Also update round stats time (Story 16.4)
            if (timeStatEl) {
                timeStatEl.textContent = remaining + 's';
            }

            // Update timer style based on remaining time (AC 10.4.3)
            if (remaining <= 5) {
                timerElement.classList.remove('timer--warning');
                timerElement.classList.add('timer--critical');
            } else if (remaining <= 10) {
                timerElement.classList.remove('timer--critical');
                timerElement.classList.add('timer--warning');
            } else {
                timerElement.classList.remove('timer--warning', 'timer--critical');
            }

            if (remaining <= 0) {
                stopCountdown();
            }
        }

        updateCountdown();
        countdownInterval = setInterval(updateCountdown, 1000);
    }

    /**
     * #4299: the "♪ Song" timer on the TV. Shows the "♪ Whole song" badge and,
     * in place of the big seconds number, who the round is still waiting for:
     * one name, two or three names, from four on a count. The album ring stays
     * full, nothing drains. Returns whether the song timer is in force, so the
     * caller skips the countdown and the leaderboard marks who is thinking.
     *
     * @param {Object} data - PLAYING state
     * @param {Array} players - `data.players`
     * @returns {boolean}
     */
    function renderSongTimer(data, players) {
        var on = data.song_timer === true;
        var badge = document.getElementById('dashboard-song-badge');
        if (badge) badge.classList.toggle('hidden', !on);
        var timerEl = document.getElementById('dashboard-timer');
        if (timerEl) {
            if (on) timerEl.classList.add('hidden');
            else timerEl.classList.remove('hidden');
        }
        var wait = document.getElementById('dashboard-song-wait');
        var label = '';
        var names = [];
        // #3557: a race has no "answered" state, so nobody is waited for.
        if (on && !data.title_artist_race_mode && utils.songWaitingNames && utils.songWaitLabel) {
            names = utils.songWaitingNames(players);
            label = utils.songWaitLabel(names);
        }
        if (wait) {
            wait.classList.toggle('hidden', !on || !label);
            var namesEl = document.getElementById('dashboard-song-wait-names');
            if (namesEl) renderSongWaitNames(namesEl, label && names.length <= 3 ? names : [label]);
        }
        if (on) {
            var ringFill = document.getElementById('dashboard-album-ring-fill');
            if (ringFill) ringFill.style.strokeDashoffset = '0';
            var timeStatEl = document.getElementById('dashboard-time-remaining');
            if (timeStatEl) timeStatEl.textContent = '♪';
        }
        return on;
    }

    /**
     * #4352: two names share a line. A name that fits in its half stays whole
     * and leaves the rest of the line to its neighbour; only two long names are
     * cut to half each. An odd third name has its own line.
     *
     * @param {Element} el - `#dashboard-song-wait-names`, boxes already appended
     */
    function sizeSongWaitBoxes(el) {
        // 0 while the view is hidden (and without a layout): keep the CSS cap.
        var line = el.getBoundingClientRect ? el.getBoundingClientRect().width : 0;
        if (!line) return;
        var boxes = Array.from(el.children);
        boxes.forEach(function(box) { box.style.maxWidth = 'none'; });
        var widths = boxes.map(function(box) { return box.getBoundingClientRect().width; });
        var half = line / 2;
        for (var i = 0; i + 1 < boxes.length; i += 2) {
            var a = widths[i];
            var b = widths[i + 1];
            if (a + b <= line) continue;
            if (a <= half) {
                boxes[i + 1].style.maxWidth = Math.floor(line - a) + 'px';
            } else if (b <= half) {
                boxes[i].style.maxWidth = Math.floor(line - b) + 'px';
            } else {
                boxes[i].style.maxWidth = boxes[i + 1].style.maxWidth = Math.floor(half) + 'px';
            }
        }
    }

    /**
     * #4341: one box per waiting name, so each long name is ellipsised on its
     * own instead of the first one pushing the others off the line. The text
     * content stays "A, B, C".
     *
     * @param {Element} el - `#dashboard-song-wait-names`
     * @param {Array<string>} items - the names, or the single count label
     */
    function renderSongWaitNames(el, items) {
        el.textContent = '';
        items.forEach(function(item, i) {
            var box = document.createElement('span');
            box.className = 'dashboard-song-wait__item';
            var name = document.createElement('span');
            name.className = 'dashboard-song-wait__name';
            name.textContent = item;
            box.appendChild(name);
            if (i < items.length - 1) {
                var sep = document.createElement('span');
                sep.className = 'dashboard-song-wait__sep';
                sep.textContent = ', ';
                box.appendChild(sep);
            }
            el.appendChild(box);
        });
        // #4352: settle every box's width before any text is cut.
        if (items.length > 1) sizeSongWaitBoxes(el);
        // #4345: a CSS ellipsis cuts at a whole letter but keeps the box at
        // full width, which left a hole before the comma. Shorten the text
        // itself so the box closes up around it.
        Array.prototype.forEach.call(el.children, function(box) {
            var name = box.children[0];
            var letters = Array.from(name.textContent);
            while (name.scrollWidth > name.clientWidth && letters.length > 1) {
                letters.pop();
                name.textContent = letters.join('').trim() + '\u2026';
            }
        });
    }

    /**
     * #3027: show the timer at rest — full round length, no warning colour —
     * without a running countdown.
     * @param {number} [roundDuration] - Round length in seconds
     */
    function showRestingTimer(roundDuration) {
        var timerElement = document.getElementById('dashboard-timer');
        if (!timerElement) return;
        timerElement.classList.remove('timer--warning', 'timer--critical');
        if (typeof roundDuration === 'number' && roundDuration > 0) {
            timerElement.textContent = roundDuration;
            var timeStatEl = document.getElementById('dashboard-time-remaining');
            if (timeStatEl) timeStatEl.textContent = roundDuration + 's';
        }
    }

    /**
     * Stop countdown timer
     */
    function stopCountdown() {
        if (countdownInterval) {
            clearInterval(countdownInterval);
            countdownInterval = null;
        }
        // #1705: forget the tracked deadline so the next PLAYING round always
        // (re)starts its countdown, even if it happens to reuse the same value.
        lastCountdownDeadline = null;
    }

    /**
     * Render leaderboard
     * @param {Array} leaderboard - Leaderboard entries
     * @param {Array} players - Players list (for submission status)
     * @param {string} containerId - Container element ID
     * @param {boolean} showSubmitted - Whether to show submission indicators
     * @param {boolean} showBet - Whether to show bet badges next to names
     */
    /**
     * #2559 Ghost League — die zweite Tabelle unter den Lebenden.
     *
     * Bewusst NICHT in `renderLeaderboard` eingemischt: ein Geist zwischen
     * Lebenden liest sich als Wertung, und genau das soll er nicht sein. Die
     * gewaehlte Variante nimmt die zwei Tabellen auf einem Fernseher in Kauf
     * und bezahlt sie mit der Zeile „eigene Punkte, kein Einfluss auf das
     * Spiel" — deshalb steht die im Kopf und nicht als Fussnote.
     *
     * Blendet sich aus, solange niemand als Geist geraten hat. Ein Spiel ohne
     * Sudden Death sieht damit aus wie vorher.
     */
    function renderGhostLeague(league, containerId) {
        var box = document.getElementById(containerId);
        if (!box) return;
        var rows = league || [];
        box.classList.toggle('hidden', rows.length === 0);
        if (!rows.length) return;
        var list = box.querySelector('.ghost-league-rows');
        if (!list) return;
        list.innerHTML = rows.map(function(g) {
            // „raus in R2 · 5 Runden" — beides, weil die eine Zahl ohne die
            // andere nichts sagt: fruehes Aus heisst viele Runden, und der
            // Award rechnet genau dagegen.
            var meta = [
                utils.t('superlatives.ghostOut', { round: g.eliminated_round || '?' }),
                g.ghost_rounds === 1
                    ? utils.t('superlatives.ghostRound')
                    : utils.t('superlatives.ghostRounds', { n: g.ghost_rounds })
            ].join(' · ');
            return '<div class="ghost-row">'
                + '<span class="ghost-rank">' + g.rank + '</span>'
                + '<span class="ghost-name">' + utils.escapeHtml(g.name) + '</span>'
                + '<span class="ghost-meta">' + utils.escapeHtml(meta) + '</span>'
                + '<span class="ghost-score">' + g.ghost_score + ' gp</span>'
                + '</div>';
        }).join('');
    }

    /**
     * #3019: one TV leaderboard row, shared by the round leaderboard
     * (renderLeaderboard) and the reveal leaderboard (renderRevealLeaderboard).
     *
     * The two used to be hand-copied row builders that drifted: every row
     * feature (#827, #2578, #2584, #2746, #2994) had to be added twice, and the
     * reveal copy never got the finalist and sabotage badges — so both vanished
     * the moment the round flipped to the reveal, when the whole room is
     * looking at the TV.
     *
     * @param {Object} entry - hydrated leaderboard entry
     * @param {Array} leaderboard - the whole board (the finalist badge needs
     *   to know whether a playoff is running at all)
     * @param {Object} [opts]
     * @param {boolean} [opts.revealArrows] - reveal's .entry-change arrows
     * @param {string} [opts.betBadge] - HTML appended after the away badge
     * @param {string} [opts.submittedIndicator] - HTML appended after the score
     * @returns {string} the row's HTML
     */
    function buildLeaderboardRowHtml(entry, leaderboard, opts) {
        opts = opts || {};
        var rankClass = entry.rank <= 3 ? 'is-top-' + entry.rank : '';

        // Rank change animation class
        var animationClass = '';
        if (entry.rank_change > 0) {
            animationClass = 'leaderboard-entry--climbing';
        } else if (entry.rank_change < 0) {
            animationClass = 'leaderboard-entry--falling';
        }

        // Story 11.4: Disconnected player styling
        var disconnectedClass = entry.connected === false ? 'leaderboard-entry--disconnected' : '';
        var awayBadge = entry.connected === false ? '<span class="away-badge">(' + utils.escapeHtml(utils.t('lobby.away', 'away')) + ')</span>' : '';

        // Issue #827: Sudden-Death — eliminated players render dimmed with a
        // 💀 prefix. Reuses .leaderboard-entry--disconnected for the dim.
        var eliminatedClass = entry.eliminated ? 'leaderboard-entry--disconnected' : '';
        var skullPrefix = entry.eliminated ? '💀 ' : '';

        // Rank change indicator (AC 10.4.4 - with arrows)
        // The reveal has always used its own arrow markup (.entry-change);
        // kept as is so neither screen changes its look.
        var changeIndicator = '';
        if (entry.rank_change > 0) {
            changeIndicator = opts.revealArrows
                ? '<span class="entry-change is-positive">▲' + entry.rank_change + '</span>'
                : '<span class="rank-up">▲' + entry.rank_change + '</span>';
        } else if (entry.rank_change < 0) {
            changeIndicator = opts.revealArrows
                ? '<span class="entry-change is-negative">▼' + Math.abs(entry.rank_change) + '</span>'
                : '<span class="rank-down">▼' + Math.abs(entry.rank_change) + '</span>';
        }

        // Streak indicator (AC 10.4.3 - with fire emoji)
        var streakIndicator = '';
        if (entry.streak >= 2) {
            var hotClass = entry.streak >= 5 ? 'streak-indicator--hot' : '';
            streakIndicator = '<span class="streak-indicator ' + hotClass + '">🔥' + entry.streak + '</span>';
        }

        // #2578: Variante B aus dem Design-Entwurf — im Finale-Stechen
        // bekommen die ZWEI Finalisten ein Abzeichen, alle anderen bleiben
        // normal. Vorher trugen die Nicht-Fuehrenden `eliminated` und der
        // Fernseher zeigte bei acht Spielern sechs Totenkoepfe, obwohl
        // niemand rausgeflogen war.
        //
        // Der Bildschirm sagt jetzt, was wahr ist („zwei sind im Stechen"),
        // statt etwas Falsches zu behaupten — und das sind zwei Abzeichen
        // statt sechs Entwertungen.
        var playoffLaeuft = leaderboard.some(function (x) { return x.playoff_spectator; });
        var finalistBadge = (playoffLaeuft && !entry.playoff_spectator)
            ? '<span class="finalist-badge">⚔️ ' + utils.escapeHtml(
                utils.t('reveal.finalePlayoff') || 'Finale') + '</span>'
            : '';

        // #2584: Sabotage sichtbar machen — Variante B aus dem Design-Entwurf
        // vom 05.09.2026. Bis dahin sahen den Treffer nur Taeter und Opfer
        // auf ihren Handys; der halbe Raum schaut aber auf den Fernseher,
        // und genau dort passierte das lauteste soziale Element des Spiels
        // unsichtbar.
        //
        // Das Abzeichen steht in der Zeile des GETROFFENEN, nicht als
        // Einblendung ueber dem Jahr: es beantwortet die Frage, die im Raum
        // gestellt wird („wen hat's erwischt?"), es bleibt den ganzen Reveal
        // lesbar, und zwei Treffer in einer Runde stapeln sich nicht.
        // Der Taeter wird genannt — Sabotage ist ein soziales Element, ohne
        // Namen fehlt ihr die Pointe.
        var sabotageBadge = '';
        if (entry.sabotaged_by) {
            var effektName = utils.t('sabotage.effect.' + (entry.sabotage_effect || ''), '');
            var effektKurz = effektName && effektName.indexOf('sabotage.effect.') !== 0
                ? effektName
                : '';
            sabotageBadge = '<span class="sabotage-badge" title="'
                + utils.escapeHtml(entry.sabotaged_by) + (effektKurz ? ' · ' + utils.escapeHtml(effektKurz) : '')
                + '">❄️ ' + utils.escapeHtml(entry.sabotaged_by)
                + (effektKurz ? ' <small>' + utils.escapeHtml(effektKurz) + '</small>' : '')
                + '</span>';
        }

        // #3722: steals on the TV, same slot as the sabotage badge. Thief row
        // gets a cyan chip, victim row a dashed one; no steal, no markup.
        var stealBadge = '';
        if (entry.stole_from) {
            stealBadge = '<span class="steal-badge steal-badge--thief">🥷 ' + utils.escapeHtml(
                utils.t('steal.stolenFrom', { name: entry.stole_from }) || ('stole ' + entry.stole_from)) + '</span>';
        } else if (Array.isArray(entry.was_stolen_by) && entry.was_stolen_by.length) {
            stealBadge = '<span class="steal-badge steal-badge--victim">🎯 ' + utils.escapeHtml(
                utils.t('steal.stolenBy', { name: entry.was_stolen_by.join(', ') }) || 'stolen') + '</span>';
        }

        // #4284: artist result per row, same slot. artist_penalty is only in
        // the payload when the host turned minus points on.
        var artistBadge = '';
        if (entry.artist_wrong_pick) {
            artistBadge = '<span class="artist-badge artist-badge--minus">🎤 −2</span>';
        } else if (entry.artist_penalty !== undefined && entry.artist_bonus > 0) {
            artistBadge = '<span class="artist-badge artist-badge--plus">🎤 +' + entry.artist_bonus + '</span>';
        }

        // #4299: "♪ Song" timer — the row of a player still answering.
        var thinkingClass = opts.thinking ? 'leaderboard-entry--thinking' : '';
        var thinkingTag = opts.thinking
            ? '<span class="entry-thinking">· ' + utils.escapeHtml(utils.t('dashboard.thinking', 'thinking')) + '</span>'
            : '';

        // #4341: on a thinking row only the name is ellipsised, not the suffix.
        var nameHtml = utils.escapeHtml(entry.name);
        if (opts.thinking) nameHtml = '<span class="entry-name-text">' + nameHtml + '</span>';

        return '<div class="leaderboard-entry ' + rankClass + ' ' + animationClass + ' ' + disconnectedClass + ' ' + eliminatedClass + (thinkingClass ? ' ' + thinkingClass : '') + '">' +
            '<span class="entry-rank">#' + entry.rank + '</span>' +
            '<span class="entry-name">' + skullPrefix + nameHtml + thinkingTag + awayBadge + (opts.betBadge || '') + finalistBadge + sabotageBadge + stealBadge + artistBadge + '</span>' +
            '<span class="entry-meta">' +
                streakIndicator +
                changeIndicator +
            '</span>' +
            '<span class="entry-score">' + entry.score + '</span>' +
            (opts.submittedIndicator || '') +
        '</div>';
    }

    function renderLeaderboard(leaderboard, players, containerId, showSubmitted, showBet, songTimer) {
        var container = document.getElementById(containerId);
        if (!container) return;

        // Build player submission and bet maps
        var submissionMap = {};
        var betMap = {};
        // #4299: on the "♪ Song" timer, who the round is still waiting for.
        var thinkingMap = {};
        if (players) {
            players.forEach(function(p) {
                submissionMap[p.name] = p.submitted;
                betMap[p.name] = p.bet;
            });
            if (songTimer && utils.songWaitingNames) {
                utils.songWaitingNames(players).forEach(function(name) { thinkingMap[name] = true; });
            }
        }

        // #1705: build keyed rows and diff them into the DOM instead of blowing
        // away the whole N-row list with innerHTML on every broadcast.
        var rows = leaderboard.map(function(entry) {
            // Bet badge next to name during playing phase
            var betBadge = '';
            if (showBet && betMap[entry.name]) {
                betBadge = '<span class="bet-badge">BET</span>';
            }

            // Submission indicator (AC 10.4.3)
            var submittedIndicator = '';
            if (showSubmitted) {
                var isSubmitted = submissionMap[entry.name] === true;
                submittedIndicator = '<div class="entry-submitted ' + (isSubmitted ? 'is-submitted' : '') + '"></div>';
            }

            return {
                key: String(entry.name),
                html: buildLeaderboardRowHtml(entry, leaderboard, {
                    betBadge: betBadge,
                    submittedIndicator: submittedIndicator,
                    thinking: showSubmitted && thinkingMap[entry.name] === true
                })
            };
        });

        _reconcileRows(container, rows);
    }

    // ============================================
    // Reveal View (AC 10.4.4)
    // ============================================

    /**
     * Render reveal view with song info and leaderboard
     * @param {Object} data - State data
     */
    /**
     * Fill the reveal view's round chip from the state being rendered (#3002).
     *
     * The chip used to be copied from the PLAYING chip by an observer in
     * dashboard.html, so a TV that reached REVEAL without living through the
     * PLAYING phase (reload, reconnect, switched on mid-game) kept the HTML
     * placeholder "Round 1 of 10". Same values and defaults as the PLAYING
     * chip in renderPlayingView; hiding the total for an uncapped game (#2958)
     * stays with applyRoundTotal in the dispatcher.
     */
    function renderRevealRoundChip(data) {
        var round = data.round || 1;
        var total = data.total_rounds || 10;
        document.querySelectorAll('.reveal-round-num').forEach(function(el) {
            el.textContent = round;
        });
        document.querySelectorAll('.reveal-total-num').forEach(function(el) {
            el.textContent = total;
        });
    }

    function renderRevealView(data) {
        var song = data.song || {};
        var players = data.players || [];

        renderJoinCorner(data);
        renderRevealRoundChip(data);

        // Update album art (clear - no blur)
        // #1767: unchanged-src short-circuit (see renderPlayingView). renderRevealView
        // reruns on every changed REVEAL broadcast during vote-heavy phases; skip the
        // src reassignment (re-decode + paint) when the requested URL is unchanged.
        var albumArt = document.getElementById('reveal-album-art');
        if (albumArt) {
            var newRevealArtSrc = song.album_art || '/beatify/static/img/no-artwork.svg';
            if (albumArt._beatifyRequestedSrc !== newRevealArtSrc) {
                albumArt._beatifyRequestedSrc = newRevealArtSrc;
                albumArt.onerror = function() {
                    // Reset so a later retry with the same URL re-attempts the load.
                    this._beatifyRequestedSrc = null;
                    this.src = '/beatify/static/img/no-artwork.svg';
                };
                albumArt.src = newRevealArtSrc;
            }
        }

        // Update song info
        var artistEl = document.getElementById('reveal-artist');
        var titleEl = document.getElementById('reveal-title');
        var yearEl = document.getElementById('reveal-year');

        if (artistEl) artistEl.textContent = song.artist || utils.t('reveal.unknownArtist', 'Unknown Artist');
        if (titleEl) titleEl.textContent = song.title || utils.t('reveal.unknownSong', 'Unknown Song');
        // #3365: a running reel owns the element until it stops. A re-render
        // must not cut it, unless the answer itself changed (host override).
        if (yearEl) {
            var reelRunning = _revealReel && _revealReel.active();
            if (reelRunning && _revealReel.year !== String(song.year)) {
                _revealReel.finish();
                reelRunning = false;
            }
            if (!reelRunning) yearEl.textContent = song.year || '????';
        }

        // Lower-third announce: the YEAR is the hero in year mode; in Title &
        // Artist mode the year row hides and the TA banner carries the answer.
        var taMode = !!data.title_artist_mode;
        var yearRow = document.getElementById('reveal-year-row');
        // #2646: a voided round hides the year too. "Wrong year" is one of the
        // reasons a host drops a round, so putting the number on the wall as
        // the answer is the last thing this screen should do.
        if (yearRow) yearRow.classList.toggle('hidden', taMode || !!data.round_voided);

        // Title & Artist mode (#1180): show truth banner + voting status on TV.
        renderDashboardTitleArtist(data);

        // Year mode: the guess-the-artist mini-game result (🎤 who got it).
        renderDashboardArtistChallenge(taMode ? null : data.artist_challenge, players);

        // #2720: the movie-quiz result (🎬 who named the film). Not gated on
        // Title & Artist mode the way the artist challenge is — the movie quiz
        // runs independently of it (game/challenges.py), and its answer is
        // never the thing being voted on.
        renderDashboardMovieChallenge(data.movie_challenge);

        // #4001: chart position, certification and awards, as on the phone.
        renderRevealSongFacts(song);

        // Render fun fact (Story 16.4)
        renderFunFact(song);
        // #4003: the cover hint the phone shows above the fun fact (#2588).
        renderCoverHint(song);

        // #2502: in year mode the lower band becomes the guess axis and the
        // top-three strip goes. Title & Artist mode and a voided round keep the
        // layout they had — neither has a year to put guesses against.
        var axisMode = !taMode && !data.round_voided && parseInt(song.year, 10) > 0;
        var revealRoot = document.getElementById('dashboard-reveal');
        if (revealRoot) revealRoot.classList.toggle('reveal-axis-mode', axisMode);
        placeRevealFunFact(axisMode);

        // Render top 3 guesses this round (AC 10.4.4) — hidden by CSS in axis mode
        renderTopGuesses(players, taMode);

        // Render leaderboard with position changes
        renderRevealLeaderboard(data.leaderboard || []);
        var boardLive = _motionGate ? _motionGate.isLive() : false;
        renderStandingsMore((data.leaderboard || []).length, axisMode);
        renderGhostLeague(data.ghost_league, 'ghost-league-reveal');

        // Issue #827: Sudden-Death — full-bleed "OUT" takeover for this round's
        // eliminations + FINAL banner (2 players left).
        renderSuddenDeathOut(data);
        renderSuddenDeathFinalBanner(data, 'sd-final-banner-reveal');

        // #2721: halftime takeover for the Comeback Token.
        renderComebackHalftime(data);

        // #2703: the round stalled and the game is waiting for the host — the
        // countdown ring below hides itself in that case, so without this the
        // TV shows a reveal and no reason for the pause.
        renderIdleHaltBanner(data);

        // #2646: the host dropped this round instead of scoring it. The TV is
        // the one screen the whole room is watching, so it is where "this does
        // not count" has to be said — otherwise the year is up, the leaderboard
        // has not moved, and it looks like the game ate everyone's guess.
        renderRoundVoidedBanner(data);

        // #4002: a new sabotage token every 7 songs (#3881), told to the room.
        renderSabotageRefillBanner(data);

        // #2719 / #2722: keep the finale explained while the scores are read.
        renderFinaleDoubleBanner(data, 'dashboard-finale-banner-reveal');
        renderFinalePlayoffBanner(data, 'dashboard-playoff-banner-reveal');

        // Render motivational message (Story 14.4)
        renderMotivationalMessage(data.idle_halt ? null : data.game_performance);

        // Render song difficulty rating (Story 15.1). Before the axis: the row
        // counts towards the song card's height (#4031).
        renderSongDifficulty(data.song_difficulty);

        // #2502 / #2833: the axis sizes its rows from the band's height, so it
        // is drawn after every banner that can push the band down. Still before
        // the staging below, which picks up its dots as beat two.
        renderGuessAxis(data, axisMode);

        // #1185: Auto-advance countdown ring (Phone reveal already shows one;
        // TV dashboard didn't until @Dtrieb asked for it).
        updateRevealCountdown(data);

        // #2702: run the three beats. Keyed on the round inside, so calling it
        // on every re-broadcast is cheap and does not restart anything.
        if (boardLive && !axisMode) startRevealStaging(data);

        // #3365: in year mode the axis runs its own sequence (guesses, line and
        // reel, glow, standings), which replaces the #2702 beats. Title & Artist
        // and a voided round have no year, so they keep the beats. A TV that did
        // not live through the round gets neither: it shows the final picture.
        if (_motionGate && boardLive) {
            var rowsAt = REVEAL_BEAT_3_MS;
            if (axisMode && _motionGate.once('axis')) rowsAt = playRevealSequence(song.year);
            if (_motionGate.once('rows') && _boardBefore && _boardBefore.round === data.round) {
                playRowTravel(document.getElementById('reveal-leaderboard'), data.leaderboard || [], _boardBefore, rowsAt);
            }
        }

        // Story 14.5 (AC1, AC2, AC7): Trigger celebration confetti on dashboard
        // M1 fix: Prioritize record over exact to avoid duplicate confetti
        var confettiType = null;
        if (data.game_performance && data.game_performance.is_new_record) {
            confettiType = 'record';
        } else if (players.some(function(p) { return p.years_off === 0 && !p.missed_round; })) {
            confettiType = 'exact';
        }
        // #3365: once per reveal, only for a TV that watched it, and only once
        // the reel stands. Checked per frame: a host override can create the
        // exact guess after the first frame.
        if (confettiType && _motionGate && _motionGate.once('confetti')) {
            var confettiWait = Math.max(0, _revealReelEndsAt - Date.now());
            if (confettiWait > 0) {
                _revealStageTimers.push(setTimeout(function() { triggerConfetti(confettiType); }, confettiWait));
            } else {
                triggerConfetti(confettiType);
            }
        }
    }

    // #3365: timings of the year-mode reveal, from the moment the scene is drawn
    // (the wipe has been running for 220 ms by then, which is where the approved
    // 0.4 / 1.5 / 2.7 / 2.9 s of the draft come from).
    var REVEAL_LAND_AT_MS = 180;
    var REVEAL_LAND_TOTAL_MS = 1000;
    var REVEAL_LAND_MS = 420;
    var REVEAL_REEL_AT_MS = 1280;
    var REVEAL_REEL_BASE_MS = 520;
    var REVEAL_REEL_STEP_MS = 200;
    var REVEAL_GLOW_AFTER_REEL_MS = 80;
    var REVEAL_ROWS_AFTER_REEL_MS = 280;
    var ROW_TRAVEL_MS = 620;
    var MOTION_EASE = 'cubic-bezier(.2,.7,.2,1)';
    var _revealReel = null;
    var _revealReelEndsAt = 0;
    var _boardBefore = null;
    var _rowCount = null;

    /** The order and scores a reveal starts from. */
    function snapshotBoard(data) {
        var order = {};
        var score = {};
        utils.hydrateLeaderboard(data.leaderboard || [], data.players).forEach(function(entry, i) {
            order[entry.name] = i;
            score[entry.name] = entry.score;
        });
        return { round: data.round, order: order, score: score };
    }

    /**
     * Year mode: guesses land furthest first, then the line falls and the reel
     * runs, then the closest guess lights up. Colours and the span stay held
     * back until then, since they give the answer away. Everything rests on the
     * final picture, so a cut (next round, re-drawn axis) never leaves a gap.
     * @param {number|string} year
     * @returns {number} ms from now until the standings should move
     */
    function playRevealSequence(year) {
        var plot = document.getElementById('guess-axis-plot');
        var yearEl = document.getElementById('reveal-year');
        var yearRow = document.getElementById('reveal-year-row');
        var dots = plot ? [].slice.call(plot.querySelectorAll('.guess-axis-dot')) : [];

        // Without guesses there is nothing to wait for.
        var reelAt = dots.length ? REVEAL_REEL_AT_MS : REVEAL_LAND_AT_MS;
        var reelMs = REVEAL_REEL_BASE_MS + 3 * REVEAL_REEL_STEP_MS;
        var reelEnd = reelAt + reelMs;
        var glowAt = reelEnd + REVEAL_GLOW_AFTER_REEL_MS;

        if (plot && dots.length) {
            plot.classList.add('guess-axis--hold');
            var offs = dots.map(function(d) { return parseInt(d.getAttribute('data-off'), 10) || 0; });
            utils.guessLandingPlan(offs, REVEAL_LAND_TOTAL_MS, REVEAL_LAND_MS).forEach(function(step) {
                var dot = dots[step.index];
                if (!dot.animate) return;
                dot.animate([
                    { opacity: 0, transform: 'translateY(-80px) scale(.7)' },
                    { opacity: 1, transform: 'translateY(0) scale(1.15)', offset: 0.8 },
                    { opacity: 1, transform: 'none' }
                ], { delay: REVEAL_LAND_AT_MS + step.delay, duration: REVEAL_LAND_MS, easing: MOTION_EASE, fill: 'backwards' });
            });
            [].slice.call(plot.querySelectorAll('.guess-axis-span, .guess-axis-span-label, .guess-axis-span-name')).forEach(function(el) {
                if (el.animate) {
                    el.animate([{ opacity: 0 }, { opacity: 1 }], { delay: glowAt, duration: 300, easing: MOTION_EASE, fill: 'backwards' });
                }
            });
            _revealStageTimers.push(setTimeout(function() {
                plot.classList.remove('guess-axis--hold');
                var closest = Math.min.apply(null, offs);
                dots.forEach(function(dot, i) {
                    if (offs[i] === closest && dot.animate) {
                        dot.animate(
                            [{ transform: 'none' }, { transform: 'scale(1.18)', offset: 0.5 }, { transform: 'none' }],
                            { duration: 300, easing: MOTION_EASE }
                        );
                    }
                });
            }, glowAt));
        }

        var marker = plot ? plot.querySelector('.guess-axis-marker') : null;
        if (marker && marker.animate) {
            marker.style.transformOrigin = 'top';
            marker.animate([{ transform: 'scaleY(0)' }, { transform: 'none' }],
                { delay: reelAt, duration: 300, easing: MOTION_EASE, fill: 'backwards' });
        }
        if (yearRow && yearRow.animate) {
            yearRow.animate([{ opacity: 0 }, { opacity: 1 }], { delay: reelAt, duration: 120, fill: 'backwards' });
        }
        if (yearEl) {
            _revealReel = utils.rollYear(yearEl, year, { delay: reelAt, base: REVEAL_REEL_BASE_MS, step: REVEAL_REEL_STEP_MS });
            _revealReelEndsAt = Date.now() + reelEnd;
        }
        return reelEnd + REVEAL_ROWS_AFTER_REEL_MS;
    }

    /**
     * Rows travel from their old place to the new one while the scores count up.
     * Only transforms, and at most one layout read, at the start of the reveal.
     * @param {HTMLElement} container
     * @param {Array} leaderboard - hydrated board
     * @param {Object} before - snapshotBoard() of the round
     * @param {number} delay - ms until the rows set off
     */
    function playRowTravel(container, leaderboard, before, delay) {
        if (!container) return;
        var place = {};
        var finalScore = {};
        leaderboard.forEach(function(entry, i) {
            place[entry.name] = i;
            finalScore[entry.name] = entry.score;
        });
        // A capped board hides its tail in CSS; those rows have no height.
        var els = [].slice.call(container.children).filter(function(el) { return el.offsetHeight > 0; });
        var rows = els.map(function(el) {
            var key = el.getAttribute('data-row-key');
            return { key: key, index: place[key] };
        });
        var tops = els.map(function(el) { return el.offsetTop; });
        utils.rowTravelPlan(rows, before.order).forEach(function(move) {
            var el = els[move.to];
            if (!el.animate) return;
            if (move.from > move.to) el.classList.add('leaderboard-entry--travelling');
            el.animate(
                [{ transform: 'translateY(' + (tops[move.from] - tops[move.to]) + 'px)' }, { transform: 'none' }],
                { delay: delay, duration: ROW_TRAVEL_MS, easing: MOTION_EASE, fill: 'backwards' }
            );
        });
        var items = [];
        els.forEach(function(el, i) {
            var key = rows[i].key;
            var scoreEl = el.querySelector('.entry-score');
            var from = before.score[key];
            if (scoreEl && typeof from === 'number' && from !== finalScore[key]) {
                scoreEl.textContent = from;
                // #4219: the badge already counts this round, so it waits
                // for the score and never contradicts it.
                var badge = el.querySelector('.streak-indicator');
                if (badge) badge.style.visibility = 'hidden';
                items.push({ el: scoreEl, badge: badge, from: from, to: finalScore[key] });
            }
        });
        if (!items.length) return;
        _rowCount = { items: items, tick: null, wait: null };
        _rowCount.wait = setTimeout(function() {
            var startedAt = Date.now();
            // A stepped count: on a Chromecast 15 writes a second are enough to
            // read as counting, a write every frame costs paint for nothing.
            _rowCount.tick = setInterval(function() {
                var p = Math.min(1, (Date.now() - startedAt) / ROW_TRAVEL_MS);
                if (p >= 1) {
                    finishRowCount();
                    return;
                }
                items.forEach(function(item) {
                    item.el.textContent = Math.round(item.from + (item.to - item.from) * p);
                });
            }, 66);
        }, delay);
    }

    /** A fast next round cuts the sequence, and never halfway. */
    function cutRevealMotion() {
        if (_revealReel) _revealReel.finish();
        _revealReelEndsAt = 0;
        finishRowCount();
        var plot = document.getElementById('guess-axis-plot');
        if (plot && plot.classList) plot.classList.remove('guess-axis--hold');
    }

    /** Put every counting score on its final value and stop. */
    function finishRowCount() {
        if (!_rowCount) return;
        clearTimeout(_rowCount.wait);
        if (_rowCount.tick !== null) clearInterval(_rowCount.tick);
        _rowCount.items.forEach(function(item) {
            item.el.textContent = item.to;
            if (item.badge) item.badge.style.visibility = '';
        });
        _rowCount = null;
    }

    /**
     * Render the Title & Artist reveal banner on the TV (#1180): the truth
     * (correct_title — correct_artist) plus a "voting in progress" status when
     * the vote window is open. The standings leaderboard is rendered by the
     * existing renderRevealLeaderboard path and is unchanged.
     * @param {Object} data - State data (carries title_artist_mode + title_artist_challenge)
     */
    function renderDashboardTitleArtist(data) {
        var banner = document.getElementById('dashboard-ta-banner');
        if (!banner) return;

        var ta = data.title_artist_challenge || null;
        if (!data.title_artist_mode || !ta || !ta.correct_title) {
            banner.classList.add('hidden');
            _stopTaLiveCountdown();
            return;
        }
        banner.classList.remove('hidden');

        var titleEl = document.getElementById('dashboard-ta-title');
        var artistEl = document.getElementById('dashboard-ta-artist');
        if (titleEl) titleEl.textContent = ta.correct_title || '';
        if (artistEl) artistEl.textContent = ta.correct_artist || '';

        // #3557: a race has nothing to vote on — show who won each field under
        // the answer and stop.
        if (ta.race) {
            _stopTaLiveCountdown();
            var raceLiveEl = document.getElementById('dashboard-ta-live');
            var raceVotingEl = document.getElementById('dashboard-ta-voting');
            var raceOutcomesEl = document.getElementById('dashboard-ta-outcomes');
            if (raceLiveEl) { raceLiveEl.innerHTML = ''; raceLiveEl.classList.add('hidden'); }
            if (raceVotingEl) raceVotingEl.classList.add('hidden');
            if (raceOutcomesEl) {
                var nobody = utils.t('titleArtist.raceNobody', 'Nobody');
                var winnerChip = function(icon, label, winner) {
                    return '<div class="dashboard-ta-chip' + (winner ? ' dashboard-ta-chip--accepted' : ' dashboard-ta-chip--rejected') + '">' +
                        '<span class="dashboard-ta-chip-field">' + icon + ' ' + utils.escapeHtml(label) + '</span>' +
                        '<span class="dashboard-ta-chip-who">' + (winner ? '🏆 ' + utils.escapeHtml(winner) : utils.escapeHtml(nobody)) + '</span>' +
                    '</div>';
                };
                raceOutcomesEl.innerHTML = '<div class="dashboard-ta-chips">' +
                    winnerChip('🎵', utils.t('titleArtist.raceTitleLabel', 'Title'), ta.race.title_winner) +
                    (ta.title_only ? '' : winnerChip('🎤', utils.t('titleArtist.raceArtistLabel', 'Artist'), ta.race.artist_winner)) +
                    '</div>';
                raceOutcomesEl.classList.remove('hidden');
            }
            return;
        }

        var votingOpen = !!ta.voting_open;
        var nearMisses = ta.near_misses || [];
        var outcomes = ta.near_miss_outcomes || [];
        var votingEl = document.getElementById('dashboard-ta-voting');
        var liveEl = document.getElementById('dashboard-ta-live');
        var outcomesEl = document.getElementById('dashboard-ta-outcomes');

        var fieldLabel = function(field) {
            return field === 'artist'
                ? utils.t('titleArtist.artistLabel', 'Artist')
                : utils.t('titleArtist.titleLabel', 'Song title');
        };

        // LIVE: while voting is open, show the running vote so the whole room can
        // watch it unfold — near-miss guesses + live 👍/👎 tally + countdown
        // (read-only; spectators vote on their phones) (#1180).
        if (votingOpen && nearMisses.length > 0 && liveEl) {
            if (votingEl) votingEl.classList.add('hidden');
            if (outcomesEl) { outcomesEl.innerHTML = ''; outcomesEl.classList.add('hidden'); }

            var cards = nearMisses.map(function(nm) {
                var pct = utils.taTallyPercents(nm.votes_yes, nm.votes_no);
                return '<div class="dashboard-ta-live-card">' +
                    '<div class="dashboard-ta-live-top">' +
                        '<span class="dashboard-ta-live-who">' + utils.escapeHtml(nm.player) + '</span>' +
                        '<span class="dashboard-ta-live-field">' + utils.escapeHtml(fieldLabel(nm.field)) + '</span>' +
                    '</div>' +
                    '<div class="dashboard-ta-live-guess">“' + utils.escapeHtml(nm.guess || '—') + '”</div>' +
                    '<div class="dashboard-ta-live-tally">' +
                        '<span class="dashboard-ta-live-y">👍 ' + (nm.votes_yes || 0) + '</span>' +
                        '<span class="dashboard-ta-live-track">' +
                            '<span class="dashboard-ta-live-fill dashboard-ta-live-fill--y" style="width:' + pct.yes + '%"></span>' +
                        '</span>' +
                        '<span class="dashboard-ta-live-n">👎 ' + (nm.votes_no || 0) + '</span>' +
                    '</div>' +
                '</div>';
            }).join('');

            liveEl.innerHTML =
                '<div class="dashboard-ta-live-head">' +
                    '<span class="dashboard-ta-deciding">' +
                        utils.escapeHtml(utils.t('titleArtist.dashboardDeciding', 'The room is deciding…')) +
                    '</span>' +
                    '<span id="dashboard-ta-live-cd" class="dashboard-ta-live-cd" aria-hidden="true"></span>' +
                '</div>' +
                '<div class="dashboard-ta-live-cards">' + cards + '</div>';
            liveEl.classList.remove('hidden');
            _startTaLiveCountdown(ta.vote_seconds_remaining);
            return;
        }

        // Not live: stop the ticker and clear the live view.
        _stopTaLiveCountdown();
        if (liveEl) { liveEl.innerHTML = ''; liveEl.classList.add('hidden'); }
        if (votingEl) votingEl.classList.add('hidden');

        // DECIDED: once voting closes, show the resolved verdicts so the room
        // sees what counted (#1180, #1243).
        if (outcomesEl) {
            if (!votingOpen && outcomes.length > 0) {
                var chips = outcomes.map(function(o) {
                    var accepted = !!o.accepted;
                    return '<div class="dashboard-ta-chip dashboard-ta-chip--' +
                            (accepted ? 'accepted' : 'rejected') + '">' +
                        '<span class="dashboard-ta-chip-who">' + utils.escapeHtml(o.player) + '</span>' +
                        '<span class="dashboard-ta-chip-field">' + utils.escapeHtml(fieldLabel(o.field)) + '</span>' +
                        '<span class="dashboard-ta-chip-verdict">' +
                            utils.escapeHtml(utils.taVerdictLabel(accepted, o.points)) +
                        '</span>' +
                    '</div>';
                }).join('');
                outcomesEl.innerHTML = '<div class="dashboard-ta-decided">' +
                    utils.escapeHtml(utils.t('titleArtist.closeCallsDecided', 'Close calls — decided')) +
                    '</div><div class="dashboard-ta-chips">' + chips + '</div>';
                outcomesEl.classList.remove('hidden');
            } else {
                outcomesEl.innerHTML = '';
                outcomesEl.classList.add('hidden');
            }
        }
    }

    /**
     * #2720: movie-quiz result on the TV — the mirror of
     * renderDashboardArtistChallenge above.
     *
     * The quiz ships ON by default (wizard.js) and the server has sent the
     * decided winner since #1723, but "movie" appeared nowhere in dashboard.js
     * or dashboard.html: one guest earned +5 for naming the film and the room
     * saw only a number move. Winner-takes-all, so `results.winners` holds at
     * most one entry (game/challenges.py `_build_results`); index 0 is the
     * fastest correct guesser and later-correct guessers scored 0 and are not
     * shown — the same shape the phone renders.
     *
     * @param {Object|null} mc - data.movie_challenge
     *   { correct_movie, results: { winners: [{name, time, bonus}] } }
     */
    function renderDashboardMovieChallenge(mc) {
        var el = document.getElementById('reveal-movie-challenge');
        if (!el) return;
        if (!mc || !mc.correct_movie) {
            el.classList.add('hidden');
            el.innerHTML = '';
            return;
        }
        var label = utils.t('movieChallenge.theMovieWas', 'The movie was');
        var winners = (mc.results && mc.results.winners) || [];
        var resultHtml;
        if (winners.length && winners[0].name) {
            var pts = winners[0].bonus || 5;
            resultHtml = '<span class="reveal-ac-result reveal-ac-result--won">' +
                utils.escapeHtml(winners[0].name) + ' +' + pts + '</span>';
        } else {
            resultHtml = '<span class="reveal-ac-result reveal-ac-result--none">' +
                utils.escapeHtml(utils.t('movieChallenge.noWinner', 'No one guessed the movie')) +
                '</span>';
        }
        el.innerHTML =
            '<span class="reveal-ac-ic" aria-hidden="true">🎬</span>' +
            '<span class="reveal-ac-label">' + utils.escapeHtml(label) + '</span>' +
            '<span class="reveal-ac-name">' + utils.escapeHtml(mc.correct_movie) + '</span>' +
            resultHtml;
        el.classList.remove('hidden');
    }

    /**
     * #2703: the idle-halt notice on the TV.
     *
     * A round where nobody guessed stops playback and holds the game on REVEAL
     * until the host taps "Next round". The phones have explained that since
     * #1012, and since #2622 they say it in the words that fit the reader.
     * The TV said nothing at all: `updateRevealCountdown` hides the
     * auto-advance ring on `idle_halt`, so the one element that would have
     * hinted at a wait disappeared and the screen just sat there.
     *
     * The TV is a read-only observer — it can never tap "Next round" — so it
     * gets the GUEST sentence, the same one the guests' phones show. The
     * `data-i18n` attribute stays on the element so a mid-game language switch
     * re-renders it (`initPageTranslations`).
     *
     * @param {Object} data - REVEAL state data (reads `idle_halt`, `last_round`)
     */
    function renderIdleHaltBanner(data) {
        var banner = document.getElementById('dashboard-idle-halt');
        if (!banner) return;
        var halted = !!(data && data.idle_halt);
        banner.classList.toggle('hidden', !halted);
        if (!halted) return;
        var textEl = document.getElementById('dashboard-idle-halt-text');
        if (!textEl) return;
        // #4098: on the final round the host shows the results, there is no
        // next round to announce.
        var key = data.last_round
            ? 'reveal.idleHaltBannerGuestFinal'
            : 'reveal.idleHaltBannerGuest';
        textEl.setAttribute('data-i18n', key);
        var text = utils.t(key);
        if (text && text !== key) textEl.textContent = text;
    }

    /**
     * #2646: "this round does not count" on the TV.
     *
     * Twin of renderIdleHaltBanner above. dashboard.js is a classic script
     * outside the module graph, so it carries its own copy of the two lines
     * `round-end-choice.js` exports for the phone and the admin browser.
     *
     * @param {Object} data - REVEAL state data (reads `round_voided`)
     */
    function renderRoundVoidedBanner(data) {
        var banner = document.getElementById('dashboard-round-voided');
        if (!banner) return;
        banner.classList.toggle('hidden', !(data && data.round_voided));
    }

    /**
     * #2719: the Finale ×2 banner on the TV.
     *
     * On the last round with the opt-in finale bonus armed, every score earned
     * is doubled (game/state.py). The player's phone has advertised that since
     * #1725 and the TTS mentions it once if TTS is on; the TV showed a round
     * counter reading "10/10" and then scores jumping by twice the usual step.
     * To a room watching one screen that reads as a scoring bug, in the single
     * round where the result is decided.
     *
     * `finale_double_active` is already `finale_double_enabled and last_round`
     * server-side (game/serializers.py), so this is a straight toggle — the
     * client must not re-derive it from `last_round`.
     *
     * @param {Object} data - State data (reads `finale_double_active`)
     * @param {string} bannerId - id of the banner element for this phase
     */
    function renderFinaleDoubleBanner(data, bannerId) {
        var banner = document.getElementById(bannerId);
        if (!banner) return;
        if (data && data.finale_double_active) {
            banner.textContent = utils.t('game.finaleDouble', 'Finale ×2 — Double Points!');
            banner.classList.remove('hidden');
        } else {
            banner.classList.add('hidden');
        }
    }

    /**
     * #4002 (design variant B): "💣 Sabotage refill · N players" in the reveal
     * header of a refill round (#3881, every 7th song). The phones show their
     * own 💣 coming back; the TV says it happened and to how many, for the
     * whole reveal, without covering the answer. The server names the players
     * in `sabotage_refilled_this_round` only in the reveal of that round, so a
     * reload shows the same picture. When every player still in play got one,
     * the pill says "for everyone" instead of a count.
     * It coexists with the halftime takeover (#2721) when both fall on round 7.
     * @param {Object} data - REVEAL state
     */
    function renderSabotageRefillBanner(data) {
        var banner = document.getElementById('dashboard-sabotage-refill');
        if (!banner) return;
        var label = document.getElementById('dashboard-sabotage-refill-label');
        var count = document.getElementById('dashboard-sabotage-refill-count');
        var names = (data && Array.isArray(data.sabotage_refilled_this_round))
            ? data.sabotage_refilled_this_round.filter(function(n) { return typeof n === 'string' && n; })
            : [];
        if (!names.length) {
            banner.classList.add('hidden');
            if (label) label.textContent = '';
            if (count) count.textContent = '';
            return;
        }
        var inPlay = ((data && data.players) || []).filter(function(p) {
            return p && !p.eliminated && !p.playoff_spectator && !p.sat_out_by_host;
        });
        var everyone = inPlay.length > 1 && names.length >= inPlay.length;
        if (label) {
            label.textContent = everyone
                ? utils.t('dashboard.sabotageRefillAll', 'Sabotage refill for everyone')
                : utils.t('dashboard.sabotageRefill', 'Sabotage refill');
        }
        if (count) {
            count.textContent = everyone ? '' : '· ' + (names.length === 1
                ? utils.t('dashboard.sabotageRefillPlayersOne', '1 player')
                : utils.t('dashboard.sabotageRefillPlayers', { count: names.length }));
        }
        banner.classList.remove('hidden');
    }

    /**
     * #2722: the finale playoff banner on the TV.
     *
     * When the last round ends in a tie for first, the game quietly arms a
     * playoff (game/state.py `_maybe_start_finale_playoff`) and starts another
     * song. Until now the only sign of it was the ⚔️ badge #2578 put next to
     * the tied names in the leaderboard — a badge answers "who?", not "why is
     * this still going?". The scoreboard said the game should have ended, a
     * song started anyway, and nobody in the room had been told.
     *
     * The finalists are the players NOT sitting the round out: the backend
     * marks everyone else `playoff_spectator` (never `eliminated` — that was
     * the #2578 bug), so the same predicate the badge uses picks them here.
     * Falls back to a nameless sentence if the roster hasn't arrived yet,
     * because the banner explaining the extra song matters more than the names
     * in it.
     *
     * @param {Object} data - State data (reads `finale_playoff_active` + leaderboard)
     * @param {string} bannerId - id of the banner element for this phase
     */
    function renderFinalePlayoffBanner(data, bannerId) {
        var banner = document.getElementById(bannerId);
        if (!banner) return;
        if (!data || !data.finale_playoff_active) {
            banner.classList.add('hidden');
            banner.textContent = '';
            return;
        }
        var roster = data.leaderboard || data.players || [];
        var finalists = roster.filter(function(p) {
            return p && !p.playoff_spectator && !p.eliminated && p.name;
        }).map(function(p) { return p.name; });
        var names = finalists.join(' · ');
        var text = names
            ? utils.t('dashboard.finalePlayoffBanner', { players: names })
            : utils.t('dashboard.finalePlayoffBannerAnon');
        banner.textContent = '⚔️ ' + text;
        banner.classList.remove('hidden');
    }

    /**
     * Year-mode artist-challenge result on the TV (the guess-the-artist
     * mini-game). Shows "🎤 The artist: <name>" + who got it (winner +bonus,
     * or a muted "nobody guessed"). Hidden when the challenge isn't active.
     * @param {Object|null} ac - data.artist_challenge { correct_artist, winner, bonus_points }
     * @param {Array} [players] - REVEAL players (#4284: who guessed wrong)
     */
    function renderDashboardArtistChallenge(ac, players) {
        var el = document.getElementById('reveal-artist-challenge');
        if (!el) return;
        if (!ac || !ac.correct_artist) {
            el.classList.add('hidden');
            el.innerHTML = '';
            return;
        }
        var label = utils.t('artistChallenge.theArtistWas', 'The artist');
        var resultHtml;
        if (ac.winner) {
            var pts = ac.bonus_points || 5;
            resultHtml = '<span class="reveal-ac-result reveal-ac-result--won">' +
                utils.escapeHtml(ac.winner) + ' +' + pts + '</span>';
        } else {
            resultHtml = '<span class="reveal-ac-result reveal-ac-result--none">' +
                utils.escapeHtml(utils.t('artistChallenge.noWinner', 'Nobody guessed it')) + '</span>';
        }
        // #4284: a count, not names, so twelve players do not burst the chip.
        // The names are badged in the standings.
        var wrong = (players || []).filter(function(p) { return p && p.artist_wrong_pick; }).length;
        if (wrong) {
            resultHtml += '<span class="reveal-ac-result reveal-ac-result--lost">' +
                utils.escapeHtml(utils.t('artistChallenge.wrongCount', { count: wrong, points: 2 })) + '</span>';
        }
        el.innerHTML =
            '<span class="reveal-ac-ic" aria-hidden="true">🎤</span>' +
            '<span class="reveal-ac-label">' + utils.escapeHtml(label) + '</span>' +
            '<span class="reveal-ac-name">' + utils.escapeHtml(ac.correct_artist) + '</span>' +
            resultHtml;
        el.classList.remove('hidden');
    }

    // Local countdown ticker for the TV live-vote view. Anchored to the server's
    // vote_seconds_remaining (#1180) and re-synced on every broadcast.
    var _taLiveTick = null;
    function _startTaLiveCountdown(secondsRemaining) {
        _stopTaLiveCountdown();
        var el = document.getElementById('dashboard-ta-live-cd');
        if (!el) return;
        var remaining = (typeof secondsRemaining === 'number') ? secondsRemaining : 0;
        var endAt = Date.now() + remaining * 1000;
        function paint() {
            var r = Math.max(0, Math.ceil((endAt - Date.now()) / 1000));
            el.textContent = r + 's';
            if (r <= 0) _stopTaLiveCountdown();
        }
        paint();
        _taLiveTick = setInterval(paint, 500);
    }
    function _stopTaLiveCountdown() {
        if (_taLiveTick) { clearInterval(_taLiveTick); _taLiveTick = null; }
    }

    /**
     * #4001 (design variant A): up to three fact pills under the artist, built
     * by the same `buildFactPills` as the phone (#3982), so the room and the
     * phone say the same thing in the same words. `song.facts` is REVEAL-only
     * and already reaches the TV; no facts, no row.
     * @param {Object} song - REVEAL song with optional `facts`
     */
    function renderRevealSongFacts(song) {
        var row = document.getElementById('reveal-song-facts');
        if (!row) return;
        var pills = typeof utils.buildFactPills === 'function'
            ? utils.buildFactPills(song && song.facts)
            : [];
        row.innerHTML = pills.join('');
        row.classList.toggle('hidden', pills.length === 0);
        // The 350 px song card has no room for a two-line title, the pills and
        // a two-line fun fact. The draft's space rule: the fact gives way first.
        var root = document.getElementById('dashboard-reveal');
        if (root) root.classList.toggle('reveal-has-song-facts', pills.length > 0);
    }

    /**
     * Render fun fact below year in reveal view (Story 16.4, 16.3)
     * @param {Object} song - Song data with optional fun_fact
     */
    function renderFunFact(song) {
        var container = document.getElementById('dashboard-fun-fact');
        var textEl = document.getElementById('dashboard-fun-fact-text');

        // Get localized fun fact (Story 16.3)
        var funFact = utils.getLocalizedSongField(song, 'fun_fact');

        debug('[Dashboard] renderFunFact called with song:', song);
        debug('[Dashboard] fun_fact value:', funFact || 'no fun fact');

        if (!container || !textEl) {
            console.warn('[Dashboard] Fun fact elements not found');
            return;
        }

        // Hide if no fun fact
        if (!funFact || funFact.trim() === '') {
            container.classList.add('hidden');
            debug('[Dashboard] No fun_fact, hiding container');
            return;
        }

        // Show fun fact
        textEl.textContent = funFact;
        container.classList.remove('hidden');
        debug('[Dashboard] Fun fact shown:', funFact);
    }

    /**
     * #4003: the phone's cover hint (#2588) on the TV, from the same field and
     * the same sentence. The server sends `cover_original_year` only when a
     * cover's fun fact names a different year than the answer, so the room is
     * told which version is asked for before it reads the contradiction.
     * @param {Object} song - REVEAL song with optional cover_original_year
     */
    function renderCoverHint(song) {
        var hint = document.getElementById('dashboard-cover-hint');
        if (!hint) return;
        var year = song && song.cover_original_year;
        if (year) {
            hint.textContent = utils.t('reveal.coverHint', { year: year });
            hint.classList.remove('hidden');
        } else {
            hint.textContent = '';
            hint.classList.add('hidden');
        }
    }

    /**
     * #1185: Drive the auto-advance countdown ring in the reveal chip strip.
     * Backend sends reveal_auto_advance (seconds, 0 = off) and reveal_started_at
     * (ms epoch). We render: remaining = max(0, started + duration*1000 - now).
     * Hidden when auto-advance is off OR when the round is idle-halted (no
     * submissions, game holds on REVEAL until manual advance).
     */
    var _countdownTick = null;

    // #2702: the TV ring had the same defect as the phone's — it stopped at
    // zero and sat there for the 5-25 s `start_round()` blocks (longer since
    // #2682 raised MA_PLAYBACK_TIMEOUT), which is what made the room ask the
    // host whether the game had crashed. A stopped clock claims a timer is
    // running; only movement withdraws that claim, so the ring turns instead.
    // Derived here from what the client already knows (the countdown ended, no
    // PLAYING state arrived) rather than from a new server frame.
    var REVEAL_WAIT_GLYPH = '\u2026';

    /**
     * Toggle the TV countdown chip between counting and waiting.
     * @param {Element} chip - #reveal-countdown
     * @param {Element} numEl - the digit inside the ring
     * @param {Element} fgCircle - the drawn arc
     * @param {boolean} waiting - true once the countdown has run out
     * @param {number} circumference - the arc's full length in user units
     * @param {boolean} [isFinal] - #4206: last round, nothing left to "start"
     */
    function setRevealWaiting(chip, numEl, fgCircle, waiting, circumference, isFinal) {
        if (!chip || !numEl || !fgCircle) return;
        var labelEl = chip.querySelector ? chip.querySelector('.chip-countdown-label') : null;
        if (waiting) {
            chip.classList.add('is-waiting');
            // A quarter arc at a fixed offset: with the gauge meaning gone the
            // stroke must not read as "three quarters of the time is left".
            fgCircle.style.transition = 'none';
            fgCircle.style.strokeDasharray = (circumference * 0.25) + ' ' + (circumference * 0.75);
            fgCircle.style.strokeDashoffset = '0';
            numEl.textContent = REVEAL_WAIT_GLYPH;
            if (labelEl && !isFinal) {
                // Keep data-i18n in step so a mid-game language switch
                // re-renders the label that is actually on screen (#2619).
                labelEl.setAttribute('data-i18n', 'game.starting');
                labelEl.textContent = utils.t('game.starting') || 'Starting...';
            }
        } else {
            chip.classList.remove('is-waiting');
            fgCircle.style.transition = '';
            if (labelEl) {
                labelEl.setAttribute('data-i18n', 'dashboard.autoAdvance');
                labelEl.textContent = utils.t('dashboard.autoAdvance') || 'Auto-advance';
            }
        }
    }

    function updateRevealCountdown(data) {
        var chip = document.getElementById('reveal-countdown');
        var numEl = document.getElementById('reveal-countdown-num');
        var fgCircle = chip ? chip.querySelector('.chip-countdown-fg') : null;
        if (!chip || !numEl || !fgCircle) return;

        // Stop any existing tick before re-binding state.
        if (_countdownTick !== null) {
            clearInterval(_countdownTick);
            _countdownTick = null;
        }

        var duration = data.reveal_auto_advance || 0;
        var startedAt = data.reveal_started_at || 0;
        var idleHalt = !!data.idle_halt;
        // #3904: client-local deadline (skew-immune); null when not counting.
        var revealDeadline = utils.revealDeadline ? utils.revealDeadline(data) : null;
        if (revealDeadline === null && startedAt) revealDeadline = startedAt + duration * 1000;

        if (duration <= 0 || !startedAt || idleHalt) {
            chip.classList.add('hidden');
            chip.classList.remove('is-waiting');
            return;
        }

        chip.classList.remove('hidden');
        // SVG circle r=25 → circumference 2πr ≈ 157.08
        var circumference = 157.08;
        // #2702: clear a waiting state left by the previous round BEFORE the
        // gauge geometry is re-applied — the waiting arc is written inline.
        setRevealWaiting(chip, numEl, fgCircle, false, circumference);
        fgCircle.style.strokeDasharray = circumference;

        var waiting = false;

        function paint() {
            var remainingMs = Math.max(0, revealDeadline - Date.now());
            if (remainingMs <= 0) {
                waiting = true;
                if (_countdownTick !== null) {
                    clearInterval(_countdownTick);
                    _countdownTick = null;
                }
                setRevealWaiting(chip, numEl, fgCircle, true, circumference, !!data.last_round);
                return;
            }
            var remaining = Math.ceil(remainingMs / 1000);
            numEl.textContent = remaining;
            // Drained progress: ring is full at start, empties as time elapses.
            var pctRemaining = remainingMs / (duration * 1000);
            fgCircle.style.strokeDashoffset = String(circumference * (1 - pctRemaining));
        }
        paint();
        // A TV that renders straight into the gap needs no ticking interval.
        if (!waiting) _countdownTick = setInterval(paint, 500);
    }

    // #2702: the reveal in three beats — the answer, then who got it right,
    // then the standings. Own clock, deliberately NOT the loading signal: gating
    // the beats on "the next round is late" would make a fast round flash all
    // three at once. If the next round starts first, the phase change cuts it.
    var REVEAL_BEAT_2_MS = 1500;
    var REVEAL_BEAT_3_MS = 3000;
    var _revealStageTimers = [];
    var _revealStageKey = null;

    function _setRevealStage(root, stage) {
        if (root && root.setAttribute) root.setAttribute('data-reveal-stage', String(stage));
    }

    /** Clear the beats and drop the attribute (absent = show everything). */
    function stopRevealStaging() {
        for (var i = 0; i < _revealStageTimers.length; i++) clearTimeout(_revealStageTimers[i]);
        _revealStageTimers = [];
        _revealStageKey = null;
        var root = document.getElementById('dashboard-reveal');
        if (root && root.removeAttribute) root.removeAttribute('data-reveal-stage');
    }

    /**
     * Start the beats for THIS reveal. REVEAL re-broadcasts are constant (live
     * title/artist voting, reactions, host overrides), so the run is keyed on
     * the round + start stamp — a re-render must not rewind beats the room has
     * already watched.
     * @param {Object} data - REVEAL state payload (round + reveal_started_at)
     */
    function startRevealStaging(data) {
        var root = document.getElementById('dashboard-reveal');
        if (!root || !root.setAttribute) return;
        var key = String((data && data.round) || 0) + ':' + String((data && data.reveal_started_at) || 0);
        if (_revealStageKey === key) return;
        for (var i = 0; i < _revealStageTimers.length; i++) clearTimeout(_revealStageTimers[i]);
        _revealStageTimers = [];
        _revealStageKey = key;
        _setRevealStage(root, 1);
        _revealStageTimers.push(setTimeout(function() { _setRevealStage(root, 2); }, REVEAL_BEAT_2_MS));
        _revealStageTimers.push(setTimeout(function() { _setRevealStage(root, 3); }, REVEAL_BEAT_3_MS));
    }

    /**
     * Message types StatsService emits (services/stats.py) mapped onto the
     * translated strings that already exist in every locale. The server sends
     * the type plus the raw numbers; it does not know which language the TV is
     * showing, so the wording is picked here, where the locale is known.
     * @type {Object.<string, string>}
     */
    var MOTIVATIONAL_KEYS = {
        'first': 'stats.firstGame',
        'record': 'stats.newRecord',
        'strong': 'stats.strongGame',
        'above': 'stats.aboveAverage',
        'close': 'stats.closeToAverage'
    };

    /**
     * Translate a motivational message, falling back to the server's English
     * text for an unknown type or a missing key. utils.t() returns the key on
     * a miss and a key is truthy (#1402-B8), so the miss is checked explicitly.
     * @param {Object} message - {type, message} from get_motivational_message
     * @param {number} difference - pts/round vs the all-time average
     * @returns {string} - Text for the chip
     */
    function motivationalText(message, difference) {
        var key = MOTIVATIONAL_KEYS[message.type];
        if (!key) return message.message || '';
        // Every template that interpolates states the direction in words, so
        // the number itself is always unsigned.
        // #4240: always one decimal, so "8.0" does not jump against "6.9".
        var diff = utils.formatNumber(Math.abs(typeof difference === 'number' ? difference : 0), 1, 1);
        var translated = utils.t(key, { diff: diff });
        if (!translated || translated === key) return message.message || '';
        return translated;
    }

    /**
     * Render motivational message during reveal phase (Story 14.4)
     * @param {Object|null} performance - Game performance data from state
     */
    function renderMotivationalMessage(performance) {
        var container = document.getElementById('reveal-motivational');
        if (!container) return;

        // Hide if no performance data or no message
        if (!performance || !performance.message) {
            container.classList.add('hidden');
            return;
        }

        var message = performance.message;
        var iconEl = container.querySelector('.motivational-icon');
        var textEl = container.querySelector('.motivational-text');

        // Set type-based styling and icon
        container.className = 'motivational-message motivational-message--' + message.type;

        // Icons for different message types
        var icons = {
            'first': '🌟',
            'record': '🏆',
            'strong': '🔥',
            'above': '📈',
            'close': '💪'
        };
        if (iconEl) iconEl.textContent = icons[message.type] || '';
        if (textEl) textEl.textContent = motivationalText(message, performance.difference);
    }

    /**
     * Render song difficulty rating (Story 15.1)
     * @param {Object|null} difficulty - Difficulty data with stars, label, accuracy, times_played
     */
    function renderSongDifficulty(difficulty) {
        var el = document.getElementById('song-difficulty');
        if (!el) return;

        // Hide if no difficulty data (AC4: insufficient plays)
        if (!difficulty) {
            el.classList.add('hidden');
            return;
        }

        // Build stars string
        var stars = '';
        for (var i = 0; i < difficulty.stars; i++) {
            stars += '<span class="star">&#9733;</span>';
        }

        // Render difficulty display
        el.innerHTML =
            '<div class="difficulty-stars difficulty-' + difficulty.stars + '">' + stars + '</div>' +
            '<span class="difficulty-label">' + utils.t('difficulty.' + difficulty.label) + '</span>' +
            '<span class="difficulty-sep" aria-hidden="true"> &middot; </span>' +
            '<span class="difficulty-accuracy">' + utils.formatNumber(difficulty.accuracy) + '% ' + utils.t('difficulty.accuracy') + '</span>';

        el.classList.remove('hidden');
    }

    /**
     * Render top 3 guesses this round
     * @param {Array} players - Players with round results
     * @param {boolean} [taMode] - Title & Artist: rank only scorers; hide the list when nobody scored (#3605)
     */
    function renderTopGuesses(players, taMode) {
        var container = document.getElementById('reveal-top-guesses-list');
        if (!container) return;

        // Sort by round total (#4167) descending, take top 3
        var sorted = players
            .filter(function(p) { return !p.missed_round && (!taMode || utils.computeTotalPoints(p) > 0); })
            .sort(function(a, b) {
                return utils.computeTotalPoints(b) - utils.computeTotalPoints(a);
            })
            .slice(0, 3);

        var heading = container.previousElementSibling;
        if (heading && heading.classList.contains('top-guesses-title')) {
            heading.classList.toggle('hidden', taMode && sorted.length === 0);
        }

        var ranks = utils.competitionRanks(sorted, utils.computeTotalPoints);
        var html = '';
        sorted.forEach(function(player, index) {
            // Show guessed year in brackets
            var yearDisplay = player.guess ? '<span class="top-guess-year">(' + player.guess + ')</span>' : '';

            // Show BET badge with outcome
            var betBadge = '';
            if (player.bet) {
                var badgeClass = 'bet-badge';
                if (player.bet_outcome === 'won') badgeClass += ' bet-badge--won';
                else if (player.bet_outcome === 'lost') badgeClass += ' bet-badge--lost';
                betBadge = '<span class="' + badgeClass + '">BET</span>';
            }

            var total = utils.computeTotalPoints(player);
            var toneCls = total > 0 ? '' : (total < 0 ? ' is-negative' : ' is-zero');

            html += '<div class="top-guess-entry">' +
                '<span class="top-guess-rank">#' + ranks[index] + '</span>' +
                '<span class="top-guess-name">' + utils.escapeHtml(player.name) + yearDisplay + '</span>' +
                '<span class="top-guess-points' + toneCls + '">' + (total < 0 ? '' : '+') + total + betBadge + '</span>' +
            '</div>';
        });

        container.innerHTML = html;
    }

    // ============================================
    // #2502: the room's guess spread on the TV
    // ============================================
    //
    // Design Variant A ("the axis as the stage"): in year mode the lower band
    // becomes a full-width year axis, the big year sits above its own position,
    // and every guest is a dot labelled with two-letter initials. It replaces
    // the top-three strip, which showed three guests and hid the one who was
    // twenty years out — the moment the room actually wants to see.
    //
    // The geometry is split into two pure functions (no DOM, no globals) so the
    // decisions — initials, stacking, "+N", range clamping, the farthest span —
    // are unit-tested on the bytes that ship (__tests__/dashboard-guess-axis-2502).

    /**
     * Two-letter initials for every name, unique within the list.
     *
     * First + last word initial for multi-word names ("Anna Berg" → AB), the
     * first two letters otherwise ("Lena" → LE). A collision is resolved in
     * name order, so the result does not depend on payload order: the first
     * name keeps its initials, the next tries its first letter with each later
     * letter ("Michael" after "Mia" → MC), and only then a digit ("MI2").
     * @param {Array<string>} names
     * @returns {Object<string, string>} name → initials
     */
    function guessAxisInitials(names) {
        var LETTER = /[\p{L}\p{N}]/u;
        var taken = {};
        var result = {};
        var order = (names || []).map(function(n) { return String(n == null ? '' : n); })
            .sort(function(a, b) { return a < b ? -1 : (a > b ? 1 : 0); });
        order.forEach(function(name) {
            if (Object.prototype.hasOwnProperty.call(result, name)) return;
            var letters = function(s) {
                return Array.from(s).filter(function(ch) { return LETTER.test(ch); });
            };
            var chars = letters(name);
            if (chars.length === 0) chars = ['?'];
            var words = name.trim().split(/\s+/).map(letters)
                .filter(function(w) { return w.length > 0; });
            var primary = words.length >= 2
                ? words[0][0] + words[words.length - 1][0]
                : chars[0] + (chars[1] || '');
            var candidates = [primary];
            for (var k = 1; k < chars.length; k++) candidates.push(chars[0] + chars[k]);
            var pick = null;
            for (var c = 0; c < candidates.length && pick === null; c++) {
                var up = candidates[c].toUpperCase();
                if (!taken[up]) pick = up;
            }
            for (var d = 2; pick === null; d++) {
                var withDigit = primary.toUpperCase() + d;
                if (!taken[withDigit]) pick = withDigit;
            }
            taken[pick] = true;
            result[name] = pick;
        });
        return result;
    }

    /**
     * Lay out the guess axis in pixels.
     *
     * - Range: the correct year and every guess within ±30 years, padded by a
     *   year and snapped outwards to five-year steps, never narrower than 20
     *   years. A guess further out than 30 years does not stretch the scale —
     *   it sits at a broken edge of the axis instead.
     * - Dots: 64 px up to ten guesses, 52 px above. Each dot sits at its exact
     *   year; where it would touch a neighbour it drops a row (identical years
     *   therefore stack). At most five rows; whatever would need a sixth folds
     *   into the fifth-row dot below it, which becomes "+N".
     * - Span: a dashed line from the correct year to the farthest guess, shown
     *   when it is long enough to carry its label; the full name joins it when
     *   the guess is ten or more years off.
     *
     * @param {Array<{name:string, guess:number, years_off:number, round_score:number}>} guesses
     * @param {number} correctYear
     * @param {number} width - plot width in px
     * @param {{missed?: Array<string>, spanLabelChars?: number}} [opts]
     * @returns {Object} layout
     */
    function layoutGuessAxis(guesses, correctYear, width, opts) {
        opts = opts || {};
        var W = width > 0 ? width : 1620;
        var OUTLIER_YEARS = 30;
        var MIN_SPAN = 20;
        var MAX_ROWS = 5;
        var BREAK_GAP = 90;      // room at a broken edge for the break mark
        var YEAR_HALF = 190;     // half the width of the 150 px year
        var LABEL_CLEAR = 210;   // tick labels this close to the year would sit under it
        var NAME_ROW_LIMIT = MAX_ROWS;
        var ROW0 = 284;          // --guess-axis-row0 in dashboard.css: centre of the first row
        var BOTTOM_CLEAR = 8;    // the last row keeps this much band below it
        var MIN_SIZE = 40;

        var list = (guesses || []).filter(function(g) {
            return g && typeof g.guess === 'number' && isFinite(g.guess);
        });
        var size = opts.size > 0 ? opts.size : (list.length <= 10 ? 64 : 52);
        var minDx = size + 4;
        var missed = opts.missed || [];
        var initials = guessAxisInitials(list.map(function(g) { return g.name; }).concat(missed));

        var lo = correctYear;
        var hi = correctYear;
        var brokenLow = false;
        var brokenHigh = false;
        list.forEach(function(g) {
            var delta = g.guess - correctYear;
            if (delta < -OUTLIER_YEARS) brokenLow = true;
            else if (delta > OUTLIER_YEARS) brokenHigh = true;
            else {
                lo = Math.min(lo, g.guess);
                hi = Math.max(hi, g.guess);
            }
        });
        var min = Math.floor((lo - 1) / 5) * 5;
        var max = Math.ceil((hi + 1) / 5) * 5;
        while (max - min < MIN_SPAN) {
            if (correctYear - min <= max - correctYear) min -= 5;
            else max += 5;
        }
        var x0 = brokenLow ? BREAK_GAP : 0;
        var x1 = brokenHigh ? W - BREAK_GAP : W;
        var xOf = function(year) {
            if (year - correctYear < -OUTLIER_YEARS) return 0;
            if (year - correctYear > OUTLIER_YEARS) return W;
            return x0 + (year - min) / (max - min) * (x1 - x0);
        };

        var correctX = xOf(correctYear);
        var yearX = Math.min(Math.max(correctX, YEAR_HALF - 70), W + 70 - YEAR_HALF);

        var step = (max - min) > 40 ? 10 : 5;
        var ticks = [];
        for (var ty = Math.ceil(min / step) * step; ty <= max; ty += step) {
            var tx = xOf(ty);
            ticks.push({ year: ty, x: tx, label: Math.abs(tx - yearX) >= LABEL_CLEAR });
        }

        var byName = function(a, b) { return a.name < b.name ? -1 : (a.name > b.name ? 1 : 0); };
        var items = list.map(function(g) {
            var off = typeof g.years_off === 'number' ? g.years_off : Math.abs(g.guess - correctYear);
            return {
                name: g.name,
                initials: initials[String(g.name == null ? '' : g.name)],
                guess: g.guess,
                yearsOff: off,
                x: xOf(g.guess),
                kind: off === 0 ? 'exact' : ((g.round_score || 0) > 0 ? 'near' : 'off'),
                row: 0,
                folded: 0
            };
        }).sort(function(a, b) { return (a.x - b.x) || byName(a, b); });

        var rows = [];
        items.forEach(function(it) {
            for (var r = 0; ; r++) {
                if (!rows[r]) rows[r] = [];
                var clear = rows[r].every(function(o) { return Math.abs(o.x - it.x) >= minDx; });
                if (clear) {
                    rows[r].push(it);
                    it.row = r;
                    return;
                }
            }
        });
        // #2833: the rows were sized from the width alone. A 1080 p band is
        // shorter than five 64 px rows once a banner sits above it, and the
        // fifth row is where "+N" counts the hidden guesses. Shrink the dots
        // until the last row fits the band. Smaller dots only ever stack into
        // fewer rows, so one pass is enough.
        var usedRows = Math.min(rows.length, MAX_ROWS);
        if (!(opts.size > 0) && opts.height > 0 && usedRows > 1) {
            var fit = Math.floor((opts.height - ROW0 - BOTTOM_CLEAR - 4 * (usedRows - 1)) / (usedRows - 0.5));
            if (fit < size) {
                var smaller = {};
                Object.keys(opts).forEach(function(k) { smaller[k] = opts[k]; });
                smaller.size = Math.max(MIN_SIZE, fit);
                return layoutGuessAxis(guesses, correctYear, width, smaller);
            }
        }
        items.forEach(function(it) {
            if (it.row < MAX_ROWS) return;
            var host = null;
            rows[MAX_ROWS - 1].forEach(function(o) {
                if (!host || Math.abs(o.x - it.x) < Math.abs(host.x - it.x)) host = o;
            });
            host.folded += 1;
        });
        var visible = items.filter(function(it) { return it.row < MAX_ROWS; });
        var dots = visible.map(function(it) {
            return {
                name: it.name,
                initials: it.initials,
                guess: it.guess,
                yearsOff: it.yearsOff,
                kind: it.kind,
                x: it.x,
                row: it.row,
                plus: it.folded > 0 ? it.folded + 1 : 0
            };
        });

        var span = null;
        var far = null;
        items.forEach(function(it) { if (!far || it.yearsOff > far.yearsOff) far = it; });
        if (far && far.yearsOff > 0) {
            var dir = far.guess > correctYear ? 1 : -1;
            var nearest = null;
            visible.forEach(function(it) {
                if (it === far || it.row !== 0) return;
                if ((far.x - it.x) * dir < minDx) return;          // at or past the far dot
                if ((it.x - correctX) * dir < -size / 2) return;   // on the other side of the answer
                if (!nearest || (it.x - nearest.x) * dir > 0) nearest = it;
            });
            var start = nearest ? nearest.x + dir * (size / 2 + 24) : correctX + dir * 16;
            var end = far.x - dir * (size / 2 + 16);
            var chars = opts.spanLabelChars > 0 ? opts.spanLabelChars : 16;
            if ((end - start) * dir >= chars * 17 + 40) {
                span = {
                    from: Math.min(start, end),
                    to: Math.max(start, end),
                    labelX: (start + end) / 2,
                    years: far.yearsOff,
                    name: null,
                    nameX: null,
                    nameRow: null
                };
                if (far.yearsOff >= 10 && far.row < MAX_ROWS) {
                    var column = 0;
                    visible.forEach(function(it) {
                        if (Math.abs(it.x - far.x) < minDx) column = Math.max(column, it.row);
                    });
                    if (column + 1 < NAME_ROW_LIMIT) {
                        var half = String(far.name).length * 7 + 10;
                        span.name = far.name;
                        span.nameRow = column + 1;
                        span.nameX = Math.min(Math.max(far.x, half - 90), W + 90 - half);
                    }
                }
            }
        }

        return {
            width: W,
            min: min,
            max: max,
            step: step,
            brokenLow: brokenLow,
            brokenHigh: brokenHigh,
            breakGap: BREAK_GAP,
            size: size,
            pitch: size + 4,
            rows: usedRows,
            correctX: correctX,
            yearX: yearX,
            ticks: ticks,
            dots: dots,
            span: span,
            missed: missed.map(function(name) {
                return { name: name, initials: initials[String(name == null ? '' : name)] };
            })
        };
    }

    /**
     * Draw the guess axis into the lower band, or hide it.
     * @param {Object} data - REVEAL state
     * @param {boolean} axisMode - year mode with a year to show
     */
    function renderGuessAxis(data, axisMode) {
        var root = document.getElementById('reveal-guess-axis');
        if (!root) return;
        if (!axisMode) {
            root.classList.add('hidden');
            return;
        }
        var plot = document.getElementById('guess-axis-plot');
        var missedEl = document.getElementById('guess-axis-missed');
        var band = root.parentNode;
        if (!plot) return;

        var guesses = ((data.round_analytics || {}).all_guesses || []).filter(function(g) {
            return g && typeof g.guess === 'number';
        });
        var guessed = {};
        guesses.forEach(function(g) { guessed[g.name] = true; });
        var missed = (data.players || []).filter(function(p) {
            return p && p.missed_round && !p.eliminated && !guessed[p.name];
        }).map(function(p) { return p.name; });

        var farthest = 0;
        guesses.forEach(function(g) { farthest = Math.max(farthest, g.years_off || 0); });
        var spanLabel = farthest === 1
            ? utils.t('dashboard.guessAxisYearsOffOne')
            : utils.t('dashboard.guessAxisYearsOff', { count: farthest });

        root.classList.remove('hidden');
        var correct = parseInt((data.song || {}).year, 10);
        var L = layoutGuessAxis(guesses, correct, plot.clientWidth, {
            missed: missed,
            spanLabelChars: spanLabel.length,
            height: root.clientHeight
        });
        var pct = function(x) { return (x / L.width * 100).toFixed(3) + '%'; };

        root.classList.toggle('guess-axis--compact', L.size < 64);
        if (root.style && root.style.setProperty) {
            root.style.setProperty('--guess-axis-dot', L.size + 'px');
            root.style.setProperty('--guess-axis-pitch', L.pitch + 'px');
        }
        if (band && band.style && band.style.setProperty) {
            band.style.setProperty('--guess-axis-year', (L.yearX / L.width).toFixed(4));
        }

        var html = '<div class="guess-axis-line"></div>';
        L.ticks.forEach(function(tk) {
            html += '<div class="guess-axis-tick" style="left:' + pct(tk.x) + '">' +
                (tk.label
                    ? '<span class="guess-axis-tick-label">’' + String(((tk.year % 100) + 100) % 100).padStart(2, '0') + '</span>'
                    : '') +
                '</div>';
        });
        if (L.brokenLow) html += '<div class="guess-axis-break" style="left:' + pct(L.breakGap / 2) + '"></div>';
        if (L.brokenHigh) html += '<div class="guess-axis-break" style="left:' + pct(L.width - L.breakGap / 2) + '"></div>';
        html += '<div class="guess-axis-marker" style="left:' + pct(L.correctX) + '"></div>';

        // #2702 beat two: the dots land together with the rest of the round result.
        html += '<div class="guess-axis-dots" data-stage="2">';
        if (L.span) {
            html += '<div class="guess-axis-span" style="left:' + pct(L.span.from) + ';width:' + pct(L.span.to - L.span.from) + '"></div>' +
                '<div class="guess-axis-span-label" style="left:' + pct(L.span.labelX) + '">' + utils.escapeHtml(spanLabel) + '</div>';
            if (L.span.name !== null) {
                html += '<div class="guess-axis-span-name" style="left:' + pct(L.span.nameX) + ';--row:' + L.span.nameRow + '">' +
                    utils.escapeHtml(L.span.name) + '</div>';
            }
        }
        L.dots.forEach(function(dot) {
            var label = utils.escapeHtml(dot.name) + ' — ' + dot.guess;
            html += '<div class="guess-axis-dot guess-axis-dot--' + (dot.plus ? 'more' : dot.kind) + '" ' +
                'style="left:' + pct(dot.x) + ';--row:' + dot.row + '" data-off="' + (dot.yearsOff || 0) + '" title="' + label + '" aria-label="' + label + '">' +
                (dot.plus ? '+' + dot.plus : utils.escapeHtml(dot.initials)) +
                '</div>';
        });
        html += '</div>';
        if (plot._beatifyAxisHtml !== html) {
            plot._beatifyAxisHtml = html;
            plot.innerHTML = html;
        }

        if (missedEl) {
            var MAX_MISSED = 4;
            var missedHtml = '';
            if (L.missed.length > 0) {
                missedHtml = '<span class="guess-axis-missed-label">' + utils.escapeHtml(utils.t('dashboard.guessAxisNoGuess')) + '</span>';
                L.missed.slice(0, MAX_MISSED).forEach(function(m) {
                    missedHtml += '<span class="guess-axis-missed-item">' +
                        '<span class="guess-axis-missed-dot">' + utils.escapeHtml(m.initials) + '</span>' +
                        '<span class="guess-axis-missed-name">' + utils.escapeHtml(m.name) + '</span>' +
                        '</span>';
                });
                if (L.missed.length > MAX_MISSED) {
                    missedHtml += '<span class="guess-axis-missed-name">+' + (L.missed.length - MAX_MISSED) + '</span>';
                }
            }
            missedEl.innerHTML = missedHtml;
        }
    }

    /**
     * #2502: the fun fact lived in the results strip, which the axis replaces.
     * In axis mode it moves under the song in the now-revealing card, and back
     * when the round is Title & Artist or voided.
     * @param {boolean} axisMode
     */
    function placeRevealFunFact(axisMode) {
        var fact = document.getElementById('dashboard-fun-fact');
        if (!fact || !document.querySelector) return;
        var home = document.querySelector(axisMode
            ? '#dashboard-reveal .reveal-song-info'
            : '#dashboard-reveal .reveal-results');
        if (!home || fact.parentNode === home) return;
        // #4003: the cover hint travels with the fact and stays in front of it.
        var hint = document.getElementById('dashboard-cover-hint');
        if (hint) home.appendChild(hint);
        home.appendChild(fact);
    }

    /**
     * #2502: the standings card is shorter in axis mode. Past eight rows it
     * shows seven and says how many more there are, instead of shrinking every
     * row below what a room can read.
     * #2821: Title & Artist mode and a voided round get the same treatment
     * with their taller card — past ten rows, nine and "+ N more". The CSS
     * hides rows from the same index (`nth-child(n+8)` / `nth-child(n+10)`).
     * @param {number} count - leaderboard length
     * @param {boolean} axisMode
     */
    function renderStandingsMore(count, axisMode) {
        var root = document.getElementById('dashboard-reveal');
        var more = document.getElementById('reveal-leaderboard-more');
        var cap = axisMode ? 8 : 10;
        var capped = count > cap;
        if (root) root.classList.toggle('reveal-standings-capped', capped);
        if (!more) return;
        if (capped) {
            more.textContent = utils.t('dashboard.standingsMore', { count: count - (cap - 1) });
            more.classList.remove('hidden');
        } else {
            more.textContent = '';
            more.classList.add('hidden');
        }
    }

    /**
     * Render reveal leaderboard with position change indicators (AC 10.4.4)
     * @param {Array} leaderboard - Leaderboard entries
     */
    function renderRevealLeaderboard(leaderboard) {
        var container = document.getElementById('reveal-leaderboard');
        if (!container) return;

        // #1705: keyed row diff (reveal can re-broadcast during live TA voting).
        // #3019: same row builder as the round leaderboard, so the finalist and
        // sabotage badges stay on screen through the reveal.
        var rows = leaderboard.map(function(entry) {
            return {
                key: String(entry.name),
                html: buildLeaderboardRowHtml(entry, leaderboard, { revealArrows: true })
            };
        });

        _reconcileRows(container, rows);
    }

    // ============================================
    // End View (AC 10.4.5)
    // ============================================

    /**
     * Render end view with podium and final leaderboard
     * @param {Object} data - State data
     */
    /* ----------------------------------------------------------------
       #2563 — the closing moment

       The end screen has always shown the result and never the route to it.
       Each final leaderboard entry carries round_totals: per-round deltas with
       every bonus, so a line ends at the player's score (#4177). Three seconds
       of the TV are spent on the single round where the lead last changed
       hands, and then the podium stage resolves as before.
       ---------------------------------------------------------------- */

    // The game_id the moment has already played for. State updates repeat on
    // every reconnect, and a closing shot that replays on a dropped socket is
    // worse than no closing shot.
    var closingMomentPlayedFor = null;
    // #3365: third place, second place, a pause, then the winner.
    var PODIUM_BUILD = [['podium-3', 200], ['podium-2', 800], ['podium-1', 1800]];
    var PODIUM_RISE_MS = 520;
    var PODIUM_BUILD_MS = 1800 + PODIUM_RISE_MS;

    /**
     * Build the podium. It rests in place, so a cut shows the final picture.
     * @param {number} startAt - ms until the stage is uncovered
     */
    function playPodiumBuild(startAt) {
        PODIUM_BUILD.forEach(function(step) {
            var place = document.querySelector('#dashboard-end .' + step[0]);
            if (!place || !place.animate) return;
            place.animate(
                [{ transform: 'translateY(100%)', opacity: 0 }, { transform: 'none', opacity: 1 }],
                { delay: startAt + step[1], duration: PODIUM_RISE_MS, easing: MOTION_EASE, fill: 'backwards' }
            );
        });
    }

    // #3950: the line under the podium comes once the winner stands (the last
    // stand is up at 2.32 s), opacity only.
    var END_NEXT_STEP_AT_MS = 2800;
    var END_NEXT_STEP_FADE_MS = 300;

    /**
     * #3950: who picks the next playlist. Same rule as hostNameOf in
     * player-end.js (an ES module the dashboard bundle cannot import): the
     * leaderboard entry flagged is_admin, or '' when the host runs the game
     * from the admin page and is not on the board.
     * @param {Array} leaderboard
     * @returns {string}
     */
    function endHostName(leaderboard) {
        var entries = Array.isArray(leaderboard) ? leaderboard : [];
        for (var i = 0; i < entries.length; i++) {
            if (entries[i] && entries[i].is_admin && entries[i].name) {
                return String(entries[i].name);
            }
        }
        return '';
    }

    /**
     * #3950: the sentence the guest phones show while the host picks
     * (leaderboard.hostPicking / hostPickingNoName), cut into segments so the
     * name can be set bold. The name goes in as a marker and the translated
     * sentence is split on it, so it lands wherever the language puts it and
     * is never run through String.replace patterns.
     * @param {string} hostName - '' when the host is not on the board
     * @returns {Array<{text: string, name: boolean}>}
     */
    function endNextStepSegments(hostName) {
        if (!hostName) {
            var plain = utils.t('leaderboard.hostPickingNoName');
            if (!plain || plain === 'leaderboard.hostPickingNoName') {
                plain = 'The host is picking the next playlist — stay put';
            }
            return [{ text: String(plain), name: false }];
        }
        var MARK = '\u0001';
        var tpl = utils.t('leaderboard.hostPicking', { name: MARK });
        if (!tpl || String(tpl).indexOf(MARK) === -1) {
            tpl = MARK + ' is picking the next playlist — stay put';
        }
        var segments = [];
        String(tpl).split(MARK).forEach(function(part, i) {
            if (i > 0) segments.push({ text: hostName, name: true });
            if (part) segments.push({ text: part, name: false });
        });
        return segments;
    }

    /**
     * #3950: write the line under the podium. Nodes, not innerHTML: the name
     * is player data.
     * @param {Array} leaderboard
     */
    function renderEndNextStep(leaderboard) {
        var line = document.getElementById('end-next-step');
        if (!line) return;
        line.textContent = '';
        endNextStepSegments(endHostName(leaderboard)).forEach(function(seg) {
            if (seg.name) {
                var b = document.createElement('b');
                b.className = 'end-next-step__name';
                b.textContent = seg.text;
                line.appendChild(b);
            } else {
                line.appendChild(document.createTextNode(seg.text));
            }
        });
    }

    /**
     * #3950: fade the line in after the podium. It rests visible, so a cut,
     * reduced motion or a reload shows it at once.
     * @param {number} startAt - ms until the stage is uncovered
     */
    function playEndNextStep(startAt) {
        var line = document.getElementById('end-next-step');
        if (!line || !line.animate) return;
        line.animate(
            [{ opacity: 0 }, { opacity: 1 }],
            { delay: startAt + END_NEXT_STEP_AT_MS, duration: END_NEXT_STEP_FADE_MS, easing: 'ease-out', fill: 'backwards' }
        );
    }

    // #3117: renderEndView runs on every END frame; the winner confetti is a
    // one-time effect of reaching the podium, so it keys on the game too.
    var endConfettiPlayedFor = null;

    /**
     * Find the round in which the eventual winner took the lead for the last
     * time.
     *
     * Deliberately mechanical: no "biggest swing" scoring, no drama heuristic.
     * The moment is the last round at which the top of the board changed hands
     * AND the new leader is the player who finished first. A winner who led
     * from the first round has no such round, and then there is nothing
     * honest to show — the caller skips the prologue rather than inventing
     * one.
     *
     * @param {Array} leaderboard - final leaderboard entries; each may carry
     *   round_totals, a list of per-round deltas including bonuses (#4177,
     *   NOT a running total).
     * @returns {Object|null} { round, winner, loser } where winner/loser each
     *   hold { name, cum } with cum[0] = 0 and cum[i] = total after round i.
     */
    function findClosingMoment(leaderboard) {
        if (!leaderboard || leaderboard.length < 2) return null;

        var rows = leaderboard.filter(function(entry) {
            return entry && Array.isArray(entry.round_totals) && entry.round_totals.length > 0;
        });
        if (rows.length < 2) return null;

        var rounds = 0;
        rows.forEach(function(entry) {
            if (entry.round_totals.length > rounds) rounds = entry.round_totals.length;
        });
        if (rounds < 2) return null;

        // Cumulative totals, index 0 = before the first round.
        var series = rows.map(function(entry) {
            var cum = [0];
            var sum = 0;
            for (var i = 0; i < rounds; i++) {
                var delta = Number(entry.round_totals[i]);
                sum += isFinite(delta) ? delta : 0;
                cum.push(sum);
            }
            return { name: entry.name, rank: entry.rank, cum: cum };
        });

        var winner = null;
        series.forEach(function(s) { if (s.rank === 1 && !winner) winner = s; });
        if (!winner) return null;

        // Strict leader at a point in time: null while two or more players
        // share the top score. A tie is not a lead, so it can neither be
        // overtaken nor overtake (#3859).
        function leaderAt(i) {
            var best = null;
            var tied = false;
            series.forEach(function(s) {
                if (!best || s.cum[i] > best.cum[i]) { best = s; tied = false; return; }
                if (s.cum[i] === best.cum[i]) tied = true;
            });
            return tied ? null : best;
        }

        // A game that finishes level has no closing overtake to show.
        var finalLeader = leaderAt(rounds);
        if (!finalLeader || finalLeader.name !== winner.name) return null;

        var found = null;
        var lastLeader = null;
        for (var r = 1; r <= rounds; r++) {
            var after = leaderAt(r);
            if (!after) continue;
            // Nobody had scored yet, so nobody was overtaken.
            if (lastLeader && lastLeader.cum[r - 1] > 0 && after.name !== lastLeader.name
                && after.name === winner.name) {
                found = { round: r, winner: after, loser: lastLeader };
            }
            lastLeader = after;
        }
        return found;
    }

    /**
     * Where the closing chart's lines have to stop so that the player names
     * behind them still fit into the 1000-wide viewBox (#4287).
     *
     * An estimate per character, not a measurement: the chart is built while
     * the overlay is still display:none, where SVG text measures as zero. The
     * factors are em widths of a bold sans, rounded up.
     *
     * @param {Array<string>} names - the labels printed at the line ends
     * @returns {number} x of the line ends, never beyond the old 900
     */
    function closingChartLineEnd(names) {
        var widest = 0;
        names.forEach(function(name) {
            var em = 0;
            Array.from(String(name)).forEach(function(c) {
                if (c.codePointAt(0) > 0x2e7f) em += 1.3;          // CJK, emoji
                else if (/[MWmw@%]/.test(c)) em += 1;
                else if (/[ !'()[\]|.,:;Iijl]/.test(c)) em += 0.36;
                else if (c !== c.toLowerCase()) em += 0.78;        // capitals
                else em += 0.62;
            });
            widest = Math.max(widest, em);
        });
        // viewBox width - gap to the line end - label (30px font) - outline
        return Math.min(900, Math.floor(1000 - 18 - widest * 30 - 6));
    }

    /**
     * Draw the two cumulative lines plus the marker on the round in question.
     * Hand-built SVG: the dashboard carries no chart library and this needs
     * two polylines, not a dependency.
     *
     * @param {Object} moment - as returned by findClosingMoment
     */
    function renderClosingMomentChart(moment) {
        var host = document.getElementById('end-moment-chart');
        if (!host) return;

        var NS = 'http://www.w3.org/2000/svg';
        var W = 1000, H = 380;
        var LEFT = 70, TOP = 40, BOTTOM = 300;
        var RIGHT = closingChartLineEnd([moment.winner.name, moment.loser.name]);
        var rounds = moment.winner.cum.length - 1;

        var peak = 0;
        [moment.winner, moment.loser].forEach(function(s) {
            s.cum.forEach(function(v) { if (v > peak) peak = v; });
        });
        if (peak <= 0) peak = 1;

        function px(i) { return LEFT + (RIGHT - LEFT) * (i / rounds); }
        function py(v) { return BOTTOM - (BOTTOM - TOP) * (v / peak); }

        function el(tag, attrs) {
            var node = document.createElementNS(NS, tag);
            Object.keys(attrs).forEach(function(k) { node.setAttribute(k, attrs[k]); });
            return node;
        }

        var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img' });

        svg.appendChild(el('line', {
            x1: LEFT, x2: RIGHT, y1: py(0), y2: py(0),
            stroke: 'rgba(255,255,255,0.22)', 'stroke-width': 2
        }));

        // Round ticks: the decisive one always, plus the first and the last
        // where they do not crowd it. In a game decided in the second-to-last
        // round, "14" and "15" would otherwise be printed on top of each other.
        // The last term only bites when long names have shortened the axis.
        var gap = Math.max(2, Math.round(rounds * 0.08),
            Math.ceil(40 * rounds / (RIGHT - LEFT)));
        var ticks = [moment.round];
        [1, rounds].forEach(function(r) {
            if (ticks.indexOf(r) === -1 && Math.abs(r - moment.round) >= gap) ticks.push(r);
        });
        ticks.forEach(function(r) {
            var label = el('text', {
                x: px(r), y: BOTTOM + 40, fill: 'rgba(255,255,255,0.55)',
                'font-size': '26', 'text-anchor': 'middle',
                'font-family': "var(--font-display, 'Outfit'), sans-serif"
            });
            label.textContent = String(r);
            svg.appendChild(label);
        });

        var lines = [
            { s: moment.loser, color: '#ff6600' },
            { s: moment.winner, color: '#39ff14' }
        ];
        lines.forEach(function(item) {
            var d = '';
            for (var i = 0; i <= rounds; i++) {
                d += (i ? ' L ' : 'M ') + px(i).toFixed(1) + ' ' + py(item.s.cum[i]).toFixed(1);
            }
            var path = el('path', { d: d, stroke: item.color, class: 'end-moment__path' });
            svg.appendChild(path);
            // getTotalLength only answers once the node is in a document.
            item.path = path;
        });

        var mark = el('g', { class: 'end-moment__mark' });
        mark.appendChild(el('line', {
            x1: px(moment.round), x2: px(moment.round), y1: TOP, y2: BOTTOM,
            stroke: 'rgba(255,255,255,0.55)', 'stroke-width': 2, 'stroke-dasharray': '8 8'
        }));
        lines.forEach(function(item) {
            mark.appendChild(el('circle', {
                cx: px(moment.round), cy: py(item.s.cum[moment.round]),
                r: 13, fill: item.color
            }));
        });
        lines.forEach(function(item) {
            var name = el('text', {
                x: RIGHT + 18, y: py(item.s.cum[rounds]) + 10, fill: item.color,
                'font-size': '30', 'font-weight': '700', 'text-anchor': 'start',
                stroke: 'var(--color-bg-primary)', 'stroke-width': '6',
                'paint-order': 'stroke',
                'font-family': "var(--font-display, 'Outfit'), sans-serif"
            });
            name.textContent = item.s.name;
            mark.appendChild(name);
        });
        svg.appendChild(mark);

        host.innerHTML = '';
        host.appendChild(svg);

        lines.forEach(function(item) {
            item.path.style.setProperty('--len', item.path.getTotalLength().toFixed(1));
        });
    }

    /**
     * Play the prologue, if this game has one. Returns true when the end
     * screen is covered and the caller should hold back anything loud.
     *
     * @param {Object} data - END state data
     * @returns {boolean} whether the moment is on screen
     */
    function playClosingMoment(data) {
        var overlay = document.getElementById('end-moment');
        if (!overlay) return false;

        var gameId = data && data.game_id ? String(data.game_id) : 'unknown';
        if (closingMomentPlayedFor === gameId) return false;
        closingMomentPlayedFor = gameId;

        var moment = findClosingMoment(data && data.leaderboard);
        if (!moment) return false;

        var kicker = document.getElementById('end-moment-kicker');
        var line = document.getElementById('end-moment-line');
        if (kicker) {
            kicker.textContent = utils.t('leaderboard.momentKicker', { round: moment.round })
                || ('Round ' + moment.round);
        }
        if (line) {
            line.innerHTML = '<span class="is-winner">' + utils.escapeHtml(moment.winner.name) +
                '</span> ' + utils.escapeHtml(utils.t('leaderboard.momentVerb') || 'goes past') +
                ' <span class="is-loser">' + utils.escapeHtml(moment.loser.name) + '</span>';
        }

        renderClosingMomentChart(moment);

        overlay.classList.remove('hidden', 'is-leaving');
        setTimeout(function() { overlay.classList.add('is-leaving'); }, 3000);
        setTimeout(function() {
            overlay.classList.add('hidden');
            overlay.classList.remove('is-leaving');
        }, 3600);
        return true;
    }

    function renderEndView(data) {
        var leaderboard = data.leaderboard || [];

        // #2563: the prologue covers the stage while the rest of this function
        // builds it underneath. Nothing below waits for it except the confetti.
        var momentOnScreen = playClosingMoment(data);
        var stageAt = momentOnScreen ? 3600 : 0;
        // #3365: once per game, and only for a TV that came here from a round.
        var podiumBuilds = !!(_motionGate && _motionGate.once('podium'));
        if (podiumBuilds) playPodiumBuild(stageAt);

        // #3950: under the podium, what the guest phones say about the next
        // game. Written on every frame; faded in only with the podium build.
        renderEndNextStep(leaderboard);
        if (podiumBuilds) playEndNextStep(stageAt);

        // Issue #827: Sudden-Death "Last One Standing" hero above the podium.
        renderSuddenDeathLastStanding(data);

        // Update podium (AC 10.4.5) — name, score, and a colour-keyed avatar.
        // #2835: stands are filled by position, not by rank value — a tie for
        // first used to leave stand 2 empty and drop the second winner.
        var podium = utils.podiumStands(leaderboard);
        // #4145, #4160: winners size their font by the name length and by the
        // longest part that cannot wrap (spaces and hyphens can).
        var setNameLengths = function(el) {
            var lengthOf = function(s) { return Array.from(s).length; };
            // No lookbehind: older TV browsers cannot parse it.
            var parts = el.textContent.replace(/-/g, '- ').split(/\s+/);
            el.style.setProperty('--name-len', lengthOf(el.textContent));
            el.style.setProperty('--word-len', Math.max.apply(null, parts.map(lengthOf)));
        };
        [1, 2, 3].forEach(function(place) {
            var player = podium.stands[place - 1];
            var nameEl = document.getElementById('end-podium-' + place + '-name');
            var scoreEl = document.getElementById('end-podium-' + place + '-score');
            var avatarEl = document.getElementById('end-podium-' + place + '-avatar');

            // #1402-B8: textContent already neutralizes markup, so feeding it
            // escapeHtml() output double-escapes — a name like "A&B" rendered
            // as "A&amp;B" on the podium. Assign the raw name directly.
            if (nameEl) {
                nameEl.textContent = player ? player.name : '---';
                setNameLengths(nameEl);
            }
            if (scoreEl) scoreEl.textContent = player ? player.score : '0';

            // #2130 (second round): a two-player game showed a third, empty
            // stand with "---" and 0 PTS — reported from the field with a
            // screenshot. Hide the stand when nobody holds the rank. Found via
            // closest() so the markup stays untouched, and toggled with a class
            // rather than `hidden`, which .podium-place's display:flex would
            // override.
            var placeEl = (nameEl || scoreEl || avatarEl);
            placeEl = placeEl && placeEl.closest ? placeEl.closest('.podium-place') : null;
            if (placeEl) placeEl.classList.toggle('podium-place--empty', !player);
            // #3862: a tie for first is drawn as a tie. Whoever holds rank 1 gets
            // the first-place treatment (pedestal height, glow, crown), whichever
            // stand they were placed on.
            if (placeEl) placeEl.classList.toggle('podium-place--first', !!player && player.rank === 1);
            // #4088: the same for second place. A tie for second puts a rank-2
            // player on stand 3, which must stand as high as stand 2.
            if (placeEl) placeEl.classList.toggle('podium-place--second', !!player && player.rank === 2);
            // #2835: a co-winner on stand 2 is still first — the stand's label
            // and medal follow the rank of whoever stands on it.
            var lblEl = placeEl && placeEl.querySelector ? placeEl.querySelector('.podium-place-lbl') : null;
            if (lblEl) lblEl.textContent = player ? player.rank : place;
            var medalEl = placeEl && placeEl.querySelector ? placeEl.querySelector('.podium-medal') : null;
            if (medalEl) medalEl.textContent = utils.podiumMedal(player ? player.rank : place);
            if (avatarEl) {
                var nm = player ? player.name : '';
                avatarEl.textContent = nm ? nm.trim().charAt(0).toUpperCase() : '';
                avatarEl.style.background = nm ? endAvatarGradient(nm) : 'transparent';
            }
        });

        // #4165, #4209: everyone who shares a place in the top three but has no
        // stand gets a card like the three on the stands, as on the phone
        // (#4135) and the admin page (#4144). Places 4+ stay chips.
        var extraPlayers = podium.rest.filter(function(p) { return p.rank <= 3; });
        var rankClasses = { 1: ' podium-place--first', 2: ' podium-place--second' };
        var podiumEl = document.querySelector && document.querySelector('#dashboard-end .dashboard-podium');
        if (podiumEl) {
            // A repeated END frame redraws the extra cards rather than adding to them.
            podiumEl.querySelectorAll('.podium-extra').forEach(function(card) { card.remove(); });
            // One row up to six cards, two rows beyond that; fitEndScreen
            // scales the podium if that gets too tall.
            var cards = 3 + extraPlayers.length;
            podiumEl.style.setProperty('--winner-cols', cards > 6 ? Math.ceil(cards / 2) : cards);
            var pts = utils.escapeHtml(utils.t('reveal.pointsShort') || 'PTS');
            var extraHtml = extraPlayers.map(function(p) {
                var name = String(p.name);
                return '<div class="podium-place podium-3 podium-extra' + (rankClasses[p.rank] || '') + '">' +
                    '<div class="podium-info">' +
                        '<div class="podium-crown" aria-hidden="true">👑</div>' +
                        '<div class="podium-avatar" aria-hidden="true" style="background:' + endAvatarGradient(name) + '">' +
                            utils.escapeHtml(name.trim().charAt(0).toUpperCase()) + '</div>' +
                        '<div class="podium-name">' + utils.escapeHtml(name) + '</div>' +
                        '<div class="podium-score"><span>' + p.score + '</span>' +
                            '<span class="podium-pts" data-i18n="reveal.pointsShort">' + pts + '</span></div>' +
                    '</div>' +
                    '<div class="podium-stand">' +
                        '<span class="podium-medal">' + utils.podiumMedal(p.rank) + '</span>' +
                        '<span class="podium-place-lbl">' + p.rank + '</span>' +
                    '</div>' +
                '</div>';
            }).join('');
            if (extraHtml) {
                podiumEl.insertAdjacentHTML('beforeend', extraHtml);
                podiumEl.querySelectorAll('.podium-extra').forEach(function(card) {
                    setNameLengths(card.querySelector('.podium-name'));
                    // They did not exist when playPodiumBuild ran: they rise
                    // with the third stand.
                    if (podiumBuilds && card.animate) {
                        card.animate(
                            [{ transform: 'translateY(100%)', opacity: 0 }, { transform: 'none', opacity: 1 }],
                            { delay: stageAt + PODIUM_BUILD[0][1], duration: PODIUM_RISE_MS, easing: MOTION_EASE, fill: 'backwards' }
                        );
                    }
                });
            }
        }

        // Header meta — rounds + players (icon-led so it needs no translation).
        var stats = data.game_stats || {};
        var roundsEl = document.getElementById('end-meta-rounds');
        var playersEl = document.getElementById('end-meta-players');
        if (roundsEl) roundsEl.textContent = '🎵 ' + (stats.total_rounds != null ? stats.total_rounds : leaderboard.length && data.round || 0);
        if (playersEl) playersEl.textContent = '👥 ' + (stats.total_players != null ? stats.total_players : leaderboard.length);

        // Render stats comparison (Story 14.4)
        renderStatsComparison(data.game_performance);

        // Render superlatives / fun awards (Story 15.2)
        renderSuperlatives(data.superlatives);

        // Issue #75: Game highlights reel (data was always sent, never shown).
        renderHighlights(data.highlights);

        // Story 14.5 (AC3, AC7): Trigger winner confetti on dashboard
        // H2 fix: Only trigger if there's a valid winner with score > 0
        var winner = leaderboard.find(function(p) { return p.rank === 1; });
        var endGameId = data.game_id ? String(data.game_id) : 'unknown';
        if (winner && winner.score > 0 && endConfettiPlayedFor !== endGameId) {
            endConfettiPlayedFor = endGameId;
            // #2563: fired behind the prologue it would be over before anyone
            // saw it, so it waits for the stage to be uncovered.
            // #3365: and the winner is on the podium before it goes off.
            var confettiAt = stageAt + (podiumBuilds ? PODIUM_BUILD_MS : 0);
            if (confettiAt > 0) {
                setTimeout(function() { triggerConfetti('winner'); }, confettiAt);
            } else {
                triggerConfetti('winner');
            }
        }

        // #2960: places 4+ as small chips right under the podium. The "Full
        // Rankings" box they used to sit in is gone: with four players it
        // spent a third of the screen on one line. The podium already names
        // the top three, so a game of three or fewer shows no chips at all
        // (the old box fell back to repeating the whole board).
        // #2835: `rest` is everyone not on a stand, ties inside the top three
        // included — `rank > 3` used to lose them.
        var container = document.getElementById('end-leaderboard');
        if (container) {
            // #4165, #4209: a tied top-three place has a card above, not a chip.
            var rest = podium.rest.filter(function(p) { return !podiumEl || p.rank > 3; });
            var html = '';
            rest.forEach(function(entry) {
                var classes = ['end-rest-chip'];
                if (entry.connected === false || entry.eliminated) classes.push('end-rest-chip--dim');
                var awayBadge = entry.connected === false ? '<span class="away-badge">(' + utils.escapeHtml(utils.t('lobby.away', 'away')) + ')</span>' : '';

                // Issue #827: Sudden-Death — eliminated players render dimmed
                // with a 💀 prefix.
                var skullPrefix = entry.eliminated ? '💀 ' : '';

                html += '<div class="' + classes.join(' ') + '">' +
                    '<span class="end-rest-rank">#' + entry.rank + '</span>' +
                    '<span class="end-rest-name">' + skullPrefix + utils.escapeHtml(entry.name) + '</span>' + awayBadge +
                    '<span class="end-rest-score">' + entry.score + '</span>' +
                '</div>';
            });

            container.innerHTML = html;
            container.classList.toggle('hidden', rest.length === 0);
            container.classList.toggle('end-rest--dense', rest.length > 10);
        }
    }

    /**
     * Fit the end screen to what this game put on it.
     * #4162: an award card whose names are cut gets the --long layout.
     * #4161: the podium is bottom-aligned, so when it is taller than the room
     * left for it, it sticks out upwards and the crowns cover the statistics
     * line. It is then scaled down by exactly that much; the stands stay level.
     */
    function fitEndScreen() {
        var cards = document.querySelectorAll ? document.querySelectorAll('#superlatives-container .superlative-card') : [];
        Array.prototype.forEach.call(cards, function(card) {
            var player = card.querySelector('.superlative-player');
            if (!player || card.classList.contains('superlative-card--long')) return;
            if (player.scrollWidth <= player.clientWidth && player.scrollHeight <= player.clientHeight + 1) return;
            var text = player.textContent;
            var parts = text.replace(/-/g, '- ').split(/\s+/);
            player.style.setProperty('--name-len', Array.from(text).length);
            player.style.setProperty('--word-len', Math.max.apply(null, parts.map(function(s) { return Array.from(s).length; })));
            card.classList.add('superlative-card--long');
        });

        var wrap = document.querySelector && document.querySelector('#dashboard-end .end-podium-wrap');
        var podium = wrap && wrap.querySelector('.dashboard-podium');
        if (!podium) return;
        podium.style.zoom = '';
        var height = podium.getBoundingClientRect().height;
        var over = wrap.getBoundingClientRect().top - podium.getBoundingClientRect().top;
        if (height > 0 && over > 0.5) podium.style.zoom = String((height - over) / height);
    }

    /**
     * Deterministic avatar gradient from a player name (matches the player
     * reveal standings palette).
     * @param {string} name
     * @returns {string} CSS gradient
     */
    function endAvatarGradient(name) {
        var palettes = [
            ['#ff2d6a', '#ff6600'], ['#00f5ff', '#7a5cff'], ['#39ff14', '#00f5ff'],
            ['#ff6600', '#ff0040'], ['#7a5cff', '#b3b3c2'], ['#ff2d6a', '#7a5cff']
        ];
        var h = 0;
        for (var i = 0; i < name.length; i++) { h = (h * 31 + name.charCodeAt(i)) >>> 0; }
        var p = palettes[h % palettes.length];
        return 'linear-gradient(140deg,' + p[0] + ',' + p[1] + ')';
    }

    /**
     * Render the game highlights reel (Issue #75). The server always sent
     * data.highlights (top ~3 moments) but nothing rendered it on the TV.
     * Each highlight: { type, round, player, emoji, description (i18n key),
     * description_params }. Localised via the "highlights.<description>" key.
     * @param {Array|null} highlights
     */
    function renderHighlights(highlights) {
        var container = document.getElementById('end-highlights');
        if (!container) return;
        if (!highlights || highlights.length === 0) {
            container.innerHTML = '';
            container.classList.add('hidden');
            return;
        }
        // Per-type accent for the card's left border.
        var accents = {
            exact_match: '#00f5ff', streak: '#ff6600', bet_win: '#39ff14',
            heartbreaker: '#ff2d6a', speed_record: '#00f5ff', comeback: '#39ff14',
            photo_finish: '#ffd34d'
        };
        var html = '';
        highlights.forEach(function(h, index) {
            var accent = accents[h.type] || '#ff2d6a';
            var params = Object.assign({}, h.description_params);
            if (params.time !== undefined) params.time = utils.formatNumber(params.time);
            var text = utils.t('highlights.' + h.description, params) || '';
            var roundBadge = h.round
                ? '<div class="hcard-round">' + (utils.t('game.roundLabel') || 'Round') + ' ' + h.round + '</div>'
                : '';
            html += '<div class="hcard" style="border-left-color:' + accent + ';animation-delay:' + (index * 0.12) + 's">' +
                '<div class="hcard-icon" aria-hidden="true">' + (h.emoji || '✨') + '</div>' +
                '<div class="hcard-body">' +
                    '<div class="hcard-text">' + utils.escapeHtml(text) + '</div>' +
                    roundBadge +
                '</div>' +
            '</div>';
        });
        container.innerHTML = html;
        container.classList.remove('hidden');
    }

    /**
     * Render stats comparison for end screen (Story 14.4)
     * @param {Object|null} performance - Game performance data from state
     */
    function renderStatsComparison(performance) {
        var container = document.getElementById('end-stats-comparison');
        if (!container) return;

        // Hide if no performance data
        if (!performance) {
            container.classList.add('hidden');
            return;
        }

        var iconEl = container.querySelector('.stats-comparison-icon');
        var textEl = container.querySelector('.stats-comparison-text');

        // Build comparison text based on performance
        // `cssClass` behaelt seinen Anfangswert — die Zweige haengen nur an.
        // `icon` und `text` werden in jedem Zweig gesetzt, die Kette endet auf
        // `else`; ein Anfangswert waere tot (eslint 10, no-useless-assignment).
        var icon, text;
        var cssClass = 'stats-comparison';

        var avg = utils.formatNumber(performance.current_avg, 1, 1);

        if (performance.is_first_game) {
            icon = '🌟';
            text = utils.t('stats.firstGameRecorded', { avg: avg });
            cssClass += ' stats-comparison--first';
        } else if (performance.is_new_record) {
            icon = '🏆';
            text = utils.t('stats.newRecordEnd', {
                avg: avg,
                prev: utils.formatNumber(performance.all_time_avg, 1, 1)
            });
            cssClass += ' stats-comparison--record';
        } else if (performance.is_above_average) {
            // The '+' sign lives in the template, so pass the bare number.
            icon = '📈';
            text = utils.t('stats.aboveAverageEnd', {
                avg: avg,
                diff: utils.formatNumber(performance.difference, 1, 1)
            });
            cssClass += ' stats-comparison--above';
        } else {
            // difference is <= 0 here, so the number already carries the minus.
            icon = '📊';
            text = utils.t('stats.belowAverageEnd', {
                avg: avg,
                diff: utils.formatNumber(performance.difference, 1, 1)
            });
            cssClass += ' stats-comparison--below';
        }

        container.className = cssClass;
        if (iconEl) iconEl.textContent = icon;
        if (textEl) textEl.textContent = text;
    }

    /**
     * Render superlatives / fun awards (Story 15.2)
     * @param {Array|null} superlatives - Array of award objects from state
     */
    function renderSuperlatives(superlatives) {
        var container = document.getElementById('superlatives-container');
        if (!container) return;

        // Hide if no superlatives
        if (!superlatives || superlatives.length === 0) {
            container.classList.add('hidden');
            return;
        }

        var html = '';
        superlatives.forEach(function(award, index) {
            // #3158: one table in utils.js for TV and phone.
            var valueText = utils.awardValueText(award);

            html += '<div class="superlative-card superlative-card--' + award.id + '" style="animation-delay: ' + (index * 0.2) + 's">' +
                '<div class="superlative-emoji">' + award.emoji + '</div>' +
                '<div class="superlative-title">' + utils.t('superlatives.' + award.title) + '</div>' +
                '<div class="superlative-player' + (award.player_names && award.player_names.length > 1 ? ' superlative-player--joint' : '') + '">' + utils.escapeHtml(award.player_name) + '</div>' +
                '<div class="superlative-value">' + valueText + '</div>' +
            '</div>';
        });

        container.innerHTML = html;
        container.classList.remove('hidden');
    }

    // ============================================
    // Sudden Death (Issue #827)
    // ============================================

    /**
     * Issue #827: full-bleed "OUT" takeover (design S4-C). Called on REVEAL.
     * When sudden_death_mode is on and the state carries a non-empty
     * eliminated_this_round, flash the overlay with the eliminated name(s) for
     * ~2.5s. Deduped per (round, names) so re-renders/re-broadcasts of the same
     * REVEAL don't re-trigger it. This is a TV display — the overlay auto-hides
     * so it never permanently blocks the underlying reveal.
     * @param {Object} data - REVEAL state data
     */
    function renderSuddenDeathOut(data) {
        var overlay = document.getElementById('sd-out-overlay');
        if (!overlay) return;

        var names = data.sudden_death_mode ? (data.eliminated_this_round || []) : [];
        if (!names.length) {
            // No elimination this round — make sure the key resets so a future
            // elimination with the same names (different round) still fires.
            return;
        }

        var key = (data.round || 0) + ':' + names.join(',');
        if (key === sdLastOutKey) return;  // already shown for this elimination
        sdLastOutKey = key;

        // Big word uses the localized game.out (uppercased).
        var wordEl = overlay.querySelector('.sd-out__word');
        if (wordEl) wordEl.textContent = (utils.t('game.out', 'OUT') || 'OUT').toUpperCase();

        var nameEl = document.getElementById('sd-out-name');
        if (nameEl) nameEl.textContent = names.join(', ');

        overlay.classList.add('show');
        if (sdOutTimer) clearTimeout(sdOutTimer);
        sdOutTimer = setTimeout(function() {
            overlay.classList.remove('show');
            sdOutTimer = null;
        }, 2500);
    }

    /**
     * #2721: the halftime takeover for the Comeback Token.
     *
     * The token is granted once per game, at the midpoint, to the trailing
     * third — all in the same second. That is the shape of a game beat, so it
     * gets one: five seconds of full screen, the reason spelled out, and the
     * names as a group.
     *
     * Why a group and not a per-player line: two names together read as a team,
     * one name alone reads as a verdict. The phrasing carries that, and the
     * caller cannot make it say anything else.
     *
     * Deduped per (round, names) exactly like the Sudden Death overlay, and it
     * auto-hides, because this is a TV — nothing here may ever stay on screen
     * waiting for an input that has no keyboard.
     *
     * @param {Object} data - REVEAL state data
     */
    function renderComebackHalftime(data) {
        var overlay = document.getElementById('comeback-overlay');
        if (!overlay) return;

        var names = data.comeback_granted_this_round || [];
        if (!names.length) return;

        var key = (data.round || 0) + ':' + names.join(',');
        if (key === comebackLastKey) return;
        comebackLastKey = key;

        var wordEl = document.getElementById('comeback-word');
        if (wordEl) {
            wordEl.textContent =
                (utils.t('game.halftime', 'HALFTIME') || 'HALFTIME').toUpperCase();
        }

        var roundEl = document.getElementById('comeback-round');
        if (roundEl) {
            // Reuse the existing round line rather than inventing a second
            // one — six locales already carry it.
            roundEl.textContent = utils.t('game.round', {
                current: data.round || 0,
                total: data.total_rounds || 0
            });
        }

        var lineEl = document.getElementById('comeback-line');
        if (lineEl) {
            lineEl.textContent = utils.t(
                'game.comebackFieldClosing',
                'The field is closing up'
            );
        }

        var namesEl = document.getElementById('comeback-names');
        if (namesEl) {
            namesEl.innerHTML = names.map(function(n) {
                return '<span class="comeback__plate">' +
                    '<span class="comeback__plate-icon" aria-hidden="true">🥷</span>' +
                    utils.escapeHtml(n) +
                '</span>';
            }).join('');
        }

        overlay.classList.add('show');
        if (comebackTimer) clearTimeout(comebackTimer);
        comebackTimer = setTimeout(function() {
            overlay.classList.remove('show');
            comebackTimer = null;
        }, 5000);
    }

    /**
     * Issue #827: Sudden-Death FINAL banner (design S5-C). Shown in the
     * PLAYING and REVEAL chip strips when exactly 2 players are still in the
     * game (non-eliminated) AND sudden_death_mode is on. Hidden otherwise.
     * @param {Object} data - State data
     * @param {string} bannerId - id of the banner element for this phase
     */
    function renderSuddenDeathFinalBanner(data, bannerId) {
        var banner = document.getElementById(bannerId);
        if (!banner) return;

        var players = data.players || [];
        var alive = players.filter(function(p) { return !p.eliminated; });

        if (data.sudden_death_mode && alive.length === 2) {
            banner.textContent = '💀 ' + utils.t('game.finalShowdown', 'FINAL — SUDDEN DEATH');
            banner.classList.remove('hidden');
        } else {
            banner.classList.add('hidden');
        }
    }

    /**
     * How a Sudden Death game ended, and who it ended in favour of.
     *
     * Two endings exist, and until #2105 the screen only had words for one:
     *
     * - `sole` — the game ran to its 1v1 conclusion. Exactly one survivor and
     *   at least one eliminated player, the same rule the backend award
     *   `_superlative_last_one_standing` (game/scoring.py) enforces.
     * - `points` — the rounds ran out with two or more players still alive.
     *   `compute_winners` (game/state_serialization.py) then crowns the
     *   top-scoring *survivor*, and the final leaderboard renders survivors
     *   first, so `survivors[0]` is that player.
     *
     * Returns null when neither applies and the hero must stay hidden: Sudden
     * Death off, nobody ever eliminated (including a solo game, where one
     * survivor is not an achievement), or no identifiable name.
     *
     * Both endings are reachable in practice since the selectable round count
     * (#1475). Elimination starts in round 2 and takes one player per round, so
     * N players need N rounds — a cap of 10 leaves 11 players with two
     * survivors. Before #1475 the `points` ending required the playlist to run
     * out.
     *
     * @param {Object} data - END state data
     * @returns {?{kind: string, name: string, survivors: number, rounds: number}}
     */
    function suddenDeathEnding(data) {
        if (!data || !data.sudden_death_mode) return null;

        var stats = data.game_stats || {};
        var rounds = stats.total_rounds != null ? stats.total_rounds : (data.round || 0);
        var leaderboard = data.leaderboard || [];

        if (leaderboard.length) {
            var survivors = leaderboard.filter(function(e) { return !e.eliminated; });
            var eliminated = leaderboard.filter(function(e) { return e.eliminated; });
            // Sudden Death armed but never cut anyone — an ordinary game.
            if (!eliminated.length || !survivors.length) return null;
            var name = survivors[0].name;
            if (!name) return null;
            return {
                kind: survivors.length === 1 ? 'sole' : 'points',
                name: name,
                survivors: survivors.length,
                rounds: rounds
            };
        }

        // No usable leaderboard — fall back to the award. The backend emits it
        // only for a genuine sole survivor, so it needs no re-check here, but
        // it also cannot describe the `points` ending.
        var awards = data.superlatives || [];
        var award = awards.find(function(a) { return a.id === 'last_one_standing'; });
        if (!award || !award.player_name) return null;
        return { kind: 'sole', name: award.player_name, survivors: 1, rounds: rounds };
    }

    /**
     * Issue #827 + #2105: END hero above the podium, in Sudden Death only.
     *
     * A sole survivor gets "Last One Standing". A game whose rounds ran out
     * with several players alive gets its own closing line instead — the win
     * was on points among the survivors, and saying "Last One Standing" there
     * would contradict the leaderboard right below. The sub-line carries the
     * number that explains it: how many were still standing, after how many
     * rounds.
     *
     * @param {Object} data - END state data
     */
    function renderSuddenDeathLastStanding(data) {
        var hero = document.getElementById('sd-last-standing');
        if (!hero) return;

        var ending = suddenDeathEnding(data);
        if (!ending) {
            hero.classList.add('hidden');
            return;
        }

        var sole = ending.kind === 'sole';

        var headlineEl = hero.querySelector('.sd-last-standing__headline');
        if (headlineEl) {
            headlineEl.textContent = sole
                ? utils.t('game.lastOneStanding', 'Last One Standing')
                : utils.t('game.bestOfSurvivors', 'Best of the Survivors');
        }

        var winnerEl = document.getElementById('sd-last-standing-winner');
        if (winnerEl) winnerEl.textContent = ending.name;

        var subEl = document.getElementById('sd-last-standing-sub');
        if (subEl) {
            if (sole) {
                subEl.textContent = '';
                subEl.classList.add('hidden');
            } else {
                subEl.textContent = utils.t('game.survivorsAfterRounds', {
                    count: ending.survivors,
                    rounds: ending.rounds
                });
                subEl.classList.remove('hidden');
            }
        }

        // The trophy belongs to the 1v1 finish; a points win gets the medal, so
        // the two endings are distinguishable before anyone reads the words.
        var trophyEl = hero.querySelector('.sd-last-standing__trophy');
        if (trophyEl) trophyEl.textContent = sole ? '🏆' : '🥇';

        hero.classList.remove('hidden');
    }

    // ============================================
    // Confetti System (Story 14.5 - AC7)
    // ============================================

    // Track active animations for cleanup (M3 fix)
    var confettiAnimationId = null;
    var confettiIntervalId = null;

    /**
     * Trigger confetti celebration animation (Story 14.5)
     * Uses canvas-confetti library for various celebration types
     * @param {string} type - 'exact', 'record', 'winner', or 'perfect'
     */
    function triggerConfetti(type) {
        // AC5: Respect accessibility preference
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
            return;
        }

        // Check if confetti library is loaded
        if (typeof confetti === 'undefined') {
            console.warn('[Dashboard Confetti] Library not loaded');
            return;
        }

        // Stop any existing animation before starting new one (M3 fix)
        stopConfetti();

        type = type || 'exact';

        switch (type) {
            case 'exact':
                // AC1: Gold burst for exact guess, 2 seconds (H1 fix - enforced duration)
                var exactDuration = 2 * 1000;
                var exactEnd = Date.now() + exactDuration;
                (function exactFrame() {
                    confetti({
                        particleCount: 15,
                        spread: 70,
                        origin: { y: 0.6 },
                        colors: ['#FFD700', '#FFA500', '#FFEC8B']
                    });
                    if (Date.now() < exactEnd) {
                        confettiAnimationId = requestAnimationFrame(exactFrame);
                    }
                }());
                break;

            case 'record':
                // AC2: Rainbow shower for new record, 3 seconds (H1 fix - enforced duration)
                var recordDuration = 3 * 1000;
                var recordEnd = Date.now() + recordDuration;
                (function recordFrame() {
                    confetti({
                        particleCount: 10,
                        spread: 180,
                        origin: { y: 0.3, x: Math.random() },
                        colors: ['#ff0000', '#ff7f00', '#ffff00', '#00ff00', '#0000ff', '#8b00ff']
                    });
                    if (Date.now() < recordEnd) {
                        confettiAnimationId = requestAnimationFrame(recordFrame);
                    }
                }());
                break;

            case 'winner':
                // AC3: Dual-side fireworks for winner, 4 seconds
                var winnerDuration = 4 * 1000;
                var winnerEnd = Date.now() + winnerDuration;
                (function winnerFrame() {
                    confetti({
                        particleCount: 10,
                        angle: 60,
                        spread: 55,
                        origin: { x: 0 },
                        colors: ['#ff2d6a', '#00f5ff', '#00ff88', '#ffdd00']
                    });
                    confetti({
                        particleCount: 10,
                        angle: 120,
                        spread: 55,
                        origin: { x: 1 },
                        colors: ['#ff2d6a', '#00f5ff', '#00ff88', '#ffdd00']
                    });
                    if (Date.now() < winnerEnd) {
                        confettiAnimationId = requestAnimationFrame(winnerFrame);
                    }
                }());
                break;

            case 'perfect':
                // AC4: Epic celebration for perfect game, 5 seconds
                var perfectDuration = 5 * 1000;
                var perfectEnd = Date.now() + perfectDuration;

                // M4 fix: Use setInterval for reliable center bursts
                confettiIntervalId = setInterval(function() {
                    confetti({
                        particleCount: 30,
                        spread: 100,
                        origin: { y: 0.6 },
                        colors: ['#FFD700', '#FFA500', '#FFEC8B']
                    });
                }, 500);

                // Clear interval when duration ends
                setTimeout(function() {
                    if (confettiIntervalId) {
                        clearInterval(confettiIntervalId);
                        confettiIntervalId = null;
                    }
                }, perfectDuration);

                (function perfectFrame() {
                    confetti({
                        particleCount: 7,
                        angle: 60,
                        spread: 55,
                        origin: { x: 0 },
                        colors: ['#FFD700', '#ff2d6a', '#00f5ff', '#00ff88']
                    });
                    confetti({
                        particleCount: 7,
                        angle: 120,
                        spread: 55,
                        origin: { x: 1 },
                        colors: ['#FFD700', '#ff2d6a', '#00f5ff', '#00ff88']
                    });
                    if (Date.now() < perfectEnd) {
                        confettiAnimationId = requestAnimationFrame(perfectFrame);
                    }
                }());
                break;

            default:
                console.warn('[Dashboard Confetti] Unknown type:', type);
        }
    }

    /**
     * Stop any ongoing confetti animations (M3 fix - proper cleanup)
     */
    function stopConfetti() {
        if (confettiAnimationId) {
            cancelAnimationFrame(confettiAnimationId);
            confettiAnimationId = null;
        }
        if (confettiIntervalId) {
            clearInterval(confettiIntervalId);
            confettiIntervalId = null;
        }
        if (typeof confetti !== 'undefined' && confetti.reset) {
            confetti.reset();
        }
    }

    // ============================================
    // Live Reactions (Story 18.9)
    // ============================================

    /**
     * Show a floating reaction bubble on the dashboard
     * @param {string} playerName - Name of the player who reacted
     * @param {string} emoji - The emoji reaction
     */
    function showFloatingReaction(playerName, emoji) {
        var container = document.getElementById('reaction-container');
        if (!container) return;

        var bubble = document.createElement('div');
        bubble.className = 'reaction-bubble';
        bubble.textContent = playerName + ' ' + emoji;

        // Random horizontal position (20% to 80% of screen width)
        bubble.style.left = (20 + Math.random() * 60) + '%';

        container.appendChild(bubble);

        // Remove after animation completes (3s)
        setTimeout(function() {
            bubble.remove();
        }, 3000);
    }

    // ============================================
    // Play without a speaker: this TV as the speaker
    // ============================================
    // When the host picks "TV screen" as the speaker, the server sends each
    // round's 30-second preview to one TV page, which plays it through
    // browser-audio.js. A browser only plays sound after one gesture, so the
    // screen shows "Sound on" once; any click, tap or key press then switches
    // it on and also claims the role, which settles which screen plays when
    // several TV pages are open (the last one switched on).
    // #4278: a second page is refused that claim without the host's login
    // (#3939). It then says so, offers to show the game without sound, and
    // keeps only a small pill; a tap or key press there tries again.

    var _browserAudioLib = window.BeatifyBrowserAudio || null;
    var _tvAudio = null;
    var _tvSoundOn = false;      // the host tapped "Sound on" on this page
    var _tvHoldsRole = false;    // the server plays the previews on this page
    var _tvTargetActive = false; // the running game plays on the TV screen
    var _tvClipWaiting = false;  // a clip arrived before the tap
    var _tvHeldElsewhere = false; // the server refused the claim: another page plays
    var _tvMuted = false;        // "Show without sound" (kept per tab)
    var _tvPillRetry = false;    // a claim sent from the pill is unanswered
    var _soundView = 'hidden';   // what soundGateView last said
    var TV_MUTED_KEY = 'beatify_tv_muted';

    /**
     * Whether the "Sound on" prompt shows. Pure, so it is unit-tested.
     * @param {{targetActive: boolean, soundOn: boolean, holdsRole: boolean, clipWaiting: boolean}} s
     */
    function soundGateVisible(s) {
        if (s.clipWaiting) return true;
        if (!s.targetActive) return false;
        return !s.soundOn || !s.holdsRole;
    }

    /**
     * Which of the sound screens shows: none, the "Sound on" prompt, the
     * "another screen" card or the pill. Pure, so it is unit-tested.
     * @returns {'hidden'|'prompt'|'busy'|'pill'}
     */
    function soundGateView(s) {
        if (!soundGateVisible(s)) return 'hidden';
        if (s.muted) return 'pill';
        return s.heldElsewhere ? 'busy' : 'prompt';
    }

    /** Remembered per tab, so a reload does not cover a kitchen screen again. */
    function _setTvMuted(muted) {
        _tvMuted = muted;
        try {
            if (muted) sessionStorage.setItem(TV_MUTED_KEY, '1');
            else sessionStorage.removeItem(TV_MUTED_KEY);
        } catch (e) { /* storage blocked: lasts until a reload */ }
    }

    function _readTvMuted() {
        try { return sessionStorage.getItem(TV_MUTED_KEY) === '1'; } catch (e) { return false; }
    }

    /** The server's answer to this page's playback_register. */
    function _onPlaybackRegistered(data) {
        _tvHoldsRole = !!data.active;
        _tvHeldElsewhere = !!data.held_elsewhere;
        // Playing here, or a try from the pill was refused: back to the card.
        if (_tvHoldsRole || (_tvHeldElsewhere && _tvPillRetry)) _setTvMuted(false);
        _tvPillRetry = false;
        _syncSoundGate();
    }

    function _sendFrame(frame) {
        if (ws && ws.readyState === WebSocket.OPEN) {
            try { ws.send(JSON.stringify(frame)); } catch (e) { /* reconnect resends */ }
        }
    }

    function _ensureTvAudio() {
        if (!_tvAudio && _browserAudioLib) {
            _tvAudio = _browserAudioLib.createBrowserAudio({
                send: _sendFrame,
                onNeedsTap: function(needed) {
                    _tvClipWaiting = needed;
                    _syncSoundGate();
                }
            });
        }
        return _tvAudio;
    }

    function _registerForPlayback() {
        if (!_browserAudioLib) return;
        _sendFrame({ type: 'playback_register', role: 'tv', claim: _tvSoundOn });
    }

    /** Whether the running game plays on the TV screen (from each state). */
    function _setTvTarget(active) {
        _tvTargetActive = !!active;
        _syncSoundGate();
    }

    function _syncSoundGate() {
        var gate = document.getElementById('dashboard-sound-gate');
        if (!gate) return;
        var view = soundGateView({
            targetActive: _tvTargetActive,
            soundOn: _tvSoundOn,
            holdsRole: _tvHoldsRole,
            clipWaiting: _tvClipWaiting,
            heldElsewhere: _tvHeldElsewhere,
            muted: _tvMuted
        });
        var changed = view !== _soundView;
        _soundView = view;
        var busy = view === 'busy';
        gate.classList.toggle('hidden', view !== 'prompt' && !busy);
        gate.classList.toggle('busy', busy);
        document.getElementById('dashboard-sound-prompt').classList.toggle('hidden', busy);
        document.getElementById('dashboard-sound-busy').classList.toggle('hidden', !busy);
        document.getElementById('dashboard-sound-pill').classList.toggle('hidden', view !== 'pill');
        gate.setAttribute('aria-labelledby',
            busy ? 'dashboard-sound-busy-title' : 'dashboard-sound-gate-title');
        // The busy card has two answers, so there "anywhere" is not one of them.
        if (view === 'hidden' || busy) _disarmSoundGestures();
        // #4278: also re-arm a prompt or pill that never went away, so the next
        // click or key after an answered claim counts again.
        else if (!_soundArmed) _armSoundGestures();
        // A remote has no pointer: the first OK press must hit a button.
        if (changed && view === 'prompt') _focusSoundButton('dashboard-sound-gate-btn');
        if (changed && busy) _focusSoundButton('dashboard-sound-retry-btn');
    }

    function _focusSoundButton(id) {
        var btn = document.getElementById(id);
        if (btn && typeof btn.focus === 'function') {
            try { btn.focus({ preventScroll: true }); } catch (e) { /* ignore */ }
        }
    }

    function _showWithoutSound() {
        _setTvMuted(true);
        _syncSoundGate();
    }

    /** Remote and keyboard on the busy card: left/right, Escape, stray OK. */
    function _onBusyKey(event) {
        if (_soundView !== 'busy') return;
        var retry = document.getElementById('dashboard-sound-retry-btn');
        var mute = document.getElementById('dashboard-sound-mute-btn');
        var onButton = event.target === retry || event.target === mute;
        if (event.key === 'Escape') {
            _showWithoutSound();
        } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
            event.preventDefault();
            _focusSoundButton(event.target === retry
                ? 'dashboard-sound-mute-btn' : 'dashboard-sound-retry-btn');
        } else if (!onButton && (event.key === 'Enter' || event.key === ' ')) {
            // A click on the backdrop took the focus away.
            event.preventDefault();
            _unlockTvSound();
        }
    }

    // #4278: a laptop or HDMI screen has no remote, so while the prompt shows
    // the whole page is the button. 'click' covers mouse, touch and the
    // remote's OK; 'pointerdown' is left out because a finger touching down does
    // not yet allow sound.
    var SOUND_GESTURES = ['click', 'keydown'];
    var _soundArmed = false;

    function _armSoundGestures() {
        _soundArmed = true;
        SOUND_GESTURES.forEach(function(type) {
            document.addEventListener(type, _onSoundGesture, true);
        });
    }

    function _disarmSoundGestures() {
        if (!_soundArmed) return;  // runs on every state: only undo what was done
        _soundArmed = false;
        SOUND_GESTURES.forEach(function(type) {
            document.removeEventListener(type, _onSoundGesture, true);
        });
    }

    function _onSoundGesture(event) {
        // Escape is the one key a browser does not count as a gesture.
        if (event.key === 'Escape') return;
        var btn = document.getElementById('dashboard-sound-gate-btn');
        if (btn && event.target === btn) {
            if (event.type === 'click') return;  // the button's own listener
            // OK/Enter on the focused button would also click it: once is enough.
            if (event.key === 'Enter' || event.key === ' ') event.preventDefault();
        }
        if (_soundView === 'pill') _tvPillRetry = true;
        _unlockTvSound();
    }

    function _unlockTvSound() {
        var player = _ensureTvAudio();
        if (player) player.unlock();  // inside the gesture: the browser allows sound now
        _tvSoundOn = true;
        _tvClipWaiting = false;
        _registerForPlayback();
        // The same trusted gesture is a good moment to keep the screen awake.
        requestWakeLock();
        _syncSoundGate();
        // One claim per gesture: stay deaf until the server has answered (or
        // the next state arrives). Arming here would let the click that a key
        // press triggers on another button send a second claim.
        _disarmSoundGestures();
    }

    function _initSoundGate() {
        var btn = document.getElementById('dashboard-sound-gate-btn');
        if (!btn) return;
        // Stays for a retry: a claim can go unanswered.
        btn.addEventListener('click', _unlockTvSound);
        _tvMuted = _readTvMuted();
        document.getElementById('dashboard-sound-retry-btn')
            .addEventListener('click', _unlockTvSound);
        document.getElementById('dashboard-sound-mute-btn')
            .addEventListener('click', _showWithoutSound);
        document.addEventListener('keydown', _onBusyKey);
    }

    // ============================================
    // Initialization
    // ============================================

    /**
     * #3949: the language this household set up, when the page knows one.
     * The server writes the active game's language (else the Home Assistant
     * language) into <html lang> before the page leaves the integration, so it
     * is known before the first WebSocket frame. Returns undefined when there is
     * none, which makes BeatifyI18n.init() fall back to the TV browser's
     * language, the only thing left to go on.
     */
    function _knownLanguage() {
        var tag = typeof document !== 'undefined' && document.documentElement
            ? document.documentElement.lang : '';
        return (BeatifyI18n.normalizeLanguage(tag)) || undefined;
    }

    /**
     * Initialize dashboard
     */
    async function init() {
        debug('[Dashboard] Initializing...');
        // Initialize i18n (Story 12.5)
        // Guard clause: wait for BeatifyI18n in case fallback script is loading
        var i18nAvailable = await utils.waitForI18n();
        if (!i18nAvailable) {
            console.error('[Dashboard] BeatifyI18n module failed to load - UI will use fallback text');
        } else {
            await BeatifyI18n.init(_knownLanguage());
            BeatifyI18n.initPageTranslations();
        }
        connectWebSocket();
        _initWakeBanner();  // #1285: wire the activation banner's tap handlers
        _initSoundGate();  // play without a speaker: the one-time "Sound on"
        // #1122: keep TV/monitor display awake. On a passive iOS display the
        // native lock is gesture-gated and won't engage here, so surface the
        // #1285 banner that offers a one-tap re-try inside a trusted gesture.
        var locked = await requestWakeLock();
        if (!locked) _showWakeBanner();
    }

    // Start when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    // ============================================
    // Service Worker Registration (Story 18.5)
    // ============================================

    /**
     * Register service worker for asset caching
     */
    if ('serviceWorker' in navigator) {
        window.addEventListener('load', function() {
            navigator.serviceWorker.register('/beatify/sw.js', {
                scope: '/beatify/'
            }).then(function(registration) {
                debug('[Dashboard] SW registered:', registration.scope);
            }).catch(function(error) {
                console.warn('[Dashboard] SW registration failed:', error);
            });
        });
    }

})();
