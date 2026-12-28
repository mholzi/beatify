(function () {
    'use strict';

    var _t = window.t;

    // Serialize writes so a slow response cannot undo a later slider position.
    var zoomWrites = Promise.resolve();
    var selectionWrites = Promise.resolve();
    var flushZoom = function () {};

    async function initCastPicker() {
        var box = document.getElementById('native-cast');
        if (!box || box.dataset.busy) return;
        var list = document.getElementById('cast-display');
        var controls = document.getElementById('cast-controls');
        var buttons = controls.querySelectorAll('[data-cast]');
        var status = document.getElementById('cast-status');
        var previous = list.value;
        box.hidden = true;
        box.dataset.busy = '1';
        var zoomPanel = document.getElementById('cast-zoom');
        async function request(player, action, percent) {
            var token = await window.BeatifyAuth.getAccessToken();
            if (!token) return {status: 'signin'};
            var url = '/beatify/api/cast' + (player ? '?entity_id=' + encodeURIComponent(player) : '');
            if (player) url += '&action=' + encodeURIComponent(action);
            if (action === 'zoom') url += '&percent=' + percent;
            var response;
            try {
                response = await fetch(url, {
                    method: player ? 'POST' : 'GET',
                    keepalive: action === 'select',
                    headers: {Authorization: 'Bearer ' + token},
                    cache: 'no-store'
                });
            } catch {
                return {status: 'connection'};
            }
            if (response.status === 401 || response.status === 403) return {status: 'signin'};
            // HA serves its frontend with 200 for unregistered panel paths.
            // Static files can already be new while Python is still running
            // the previous release. Never try to parse that shell as JSON.
            var type = response.headers.get('Content-Type') || '';
            if (response.status === 404 || response.status === 405 ||
                (response.ok && type.toLowerCase().startsWith('text/html'))) {
                return {status: 'restart'};
            }
            if (!response.ok) return {status: 'failed'};
            try {
                return await response.json();
            } catch {
                return {status: 'connection'};
            }
        }
        var castMessages = {
            busy: 'dashboard.cast_busy',
            restart: 'dashboard.cast_restart',
            connection: 'dashboard.cast_connection',
            failed: 'dashboard.cast_failed',
            ready: 'dashboard.cast_ready',
            selectionFailed: 'dashboard.cast_selectionFailed',
            sending: 'dashboard.cast_sending',
            sent: 'dashboard.cast_sent',
            signin: 'dashboard.cast_signin',
            timeout: 'dashboard.cast_timeout',
            unavailable: 'dashboard.cast_unavailable',
            unsupported: 'dashboard.cast_unsupported',
            waiting: 'dashboard.cast_waiting',
        };
        function report(key) {
            status.textContent = _t(castMessages[key] || castMessages.failed);
        }
        list.hidden = controls.hidden = zoomPanel.hidden = true;
        try {
            flushZoom();
            await Promise.all([zoomWrites, selectionWrites]);
            var data = await request();
            box.hidden = false;
            if (!data.players || !data.players.length) {
                report(data.status || 'unavailable');
                return;
            }
            list.replaceChildren();
            var preferred = data.players.find(function (player) { return player.selected; });
            if (preferred) previous = preferred.id;
            data.players.forEach(function (player) {
                list.add(new Option(player.name, player.id, false, previous === player.id));
            });
            status.textContent = '';
            list.hidden = controls.hidden = false;
            function rememberSelection(id) {
                selectionWrites = selectionWrites.then(async function () {
                    try {
                        var result = await request(id, 'select');
                        if (result.status === 'sent') return;
                    } catch { /* The current selection still works locally. */ }
                    if (list.value === id && !box.dataset.busy) report('selectionFailed');
                });
            }
            var slider = document.getElementById('cast-zoom-range');
            var reset = document.getElementById('cast-zoom-reset');
            var zoomError = document.getElementById('cast-zoom-error');
            var qr = document.getElementById('cast-show-qr');
            var zoomTimer;
            var dirty;
            function renderZoom(value) {
                slider.value = value;
                slider.setAttribute('aria-valuetext', value + '%');
                document.getElementById('cast-zoom-value').textContent = value + '%';
                document.getElementById('cast-zoom-hint').hidden = value <= 100;
                reset.disabled = value === 100;
            }
            function showZoom() {
                var player = data.players.find(function (item) { return item.id === list.value; });
                qr.parentElement.hidden = !player || typeof player.show_qr !== 'boolean';
                qr.checked = !!player && player.show_qr;
                zoomPanel.hidden = !player || !Number.isInteger(player.zoom);
                if (!zoomPanel.hidden) {
                    renderZoom(player.zoom);
                    zoomError.hidden = !player.zoomFailed;
                }
            }
            flushZoom = function () {
                clearTimeout(zoomTimer);
                if (!dirty) return;
                var player = dirty;
                var value = player.zoom;
                dirty = null;
                zoomWrites = zoomWrites.then(async function () {
                    var saved = false;
                    try {
                        saved = (await request(player.id, 'zoom', value)).status === 'sent';
                    } catch { /* Report a failed save beside the slider. */ }
                    if (player.zoom !== value) return;
                    player.zoomFailed = !saved;
                    if (list.value === player.id) zoomError.hidden = saved;
                });
            };
            slider.oninput = function () {
                dirty = data.players.find(function (item) { return item.id === list.value; });
                dirty.zoom = Number(slider.value);
                renderZoom(dirty.zoom);
                zoomError.hidden = true;
                clearTimeout(zoomTimer);
                zoomTimer = setTimeout(flushZoom, 180);
            };
            slider.onchange = flushZoom;
            reset.onclick = function () {
                slider.value = 100;
                slider.oninput();
                flushZoom();
            };
            list.onchange = function () {
                flushZoom();
                rememberSelection(list.value);
                status.textContent = '';
                showZoom();
            };
            showZoom();
            var pending = new Set();
            var latest = 0;
            function updateControls() {
                list.disabled = pending.size > 0;
                qr.disabled = list.disabled;
                if (list.disabled) box.dataset.busy = '1';
                else delete box.dataset.busy;
                buttons.forEach(function (button) {
                    var interrupt = ['stop', 'off'].includes(button.dataset.cast);
                    button.disabled = list.disabled &&
                        !(interrupt && pending.size === 1 && pending.has('start'));
                });
            }
            async function runAction() {
                var action = this.dataset.cast;
                var sequence = ++latest;
                pending.add(action);
                updateControls();
                report(action === 'start' ? 'waiting' : 'sending');
                try {
                    if (action === 'start') {
                        // Starting with the initially highlighted TV also counts as choosing it.
                        rememberSelection(list.value);
                        flushZoom();
                        await zoomWrites;
                        if (sequence !== latest) return;
                    }
                    var result = await request(list.value, action);
                    if (sequence === latest) report(result.status || 'failed');
                } catch {
                    if (sequence === latest) report('failed');
                } finally {
                    pending.delete(action);
                    updateControls();
                }
            }
            qr.onchange = async function () {
                var player = data.players.find(function (item) { return item.id === list.value; });
                var visible = qr.checked;
                pending.add('qr');
                updateControls();
                var result;
                try {
                    result = await request(player.id, visible ? 'show_qr' : 'hide_qr');
                    if (result.status === 'sent') player.show_qr = visible;
                    report(result.status);
                } catch {
                    report('connection');
                } finally {
                    qr.checked = player.show_qr;
                    qr.disabled = false;
                    pending.delete('qr');
                    updateControls();
                }
            };
            buttons.forEach(function (button) { button.onclick = runAction; });
        } catch {
            box.hidden = false;
            report('failed');
        } finally {
            delete box.dataset.busy;
        }
    }

    // Keep the existing links usable without dialog support and for modified clicks.
    if (!window.HTMLDialogElement) return;
    var dialog = document.createElement('dialog');
    dialog.id = 'cast-tv-modal';
    dialog.setAttribute('aria-labelledby', 'cast-tv-modal-title');
    dialog.innerHTML = `<h2 id="cast-tv-modal-title" data-i18n="dashboard.castModalTitle">Get Beatify onto the TV</h2>
            <div id="native-cast" hidden>
                <select id="cast-display" aria-label="TV or display" data-i18n-aria-label="dashboard.castDisplay"></select>
                <div id="cast-zoom" hidden>
                    <label for="cast-zoom-range" data-i18n="dashboard.zoom">Zoom</label>
                    <output for="cast-zoom-range" id="cast-zoom-value">100%</output>
                    <button type="button" class="btn btn-secondary" id="cast-zoom-reset" data-i18n="dashboard.zoomReset">Reset</button>
                    <input type="range" min="70" max="120" step="1" value="100" id="cast-zoom-range" aria-describedby="cast-zoom-hint">
                    <small id="cast-zoom-hint" hidden data-i18n="dashboard.zoomHint">Above 100%, the edges may be cropped.</small>
                    <small id="cast-zoom-error" role="alert" hidden data-i18n="dashboard.zoomError">Could not save TV zoom.</small>
                </div>
                <label class="cast-qr-option" hidden>
                    <input type="checkbox" id="cast-show-qr">
                    <span data-i18n="dashboard.cast_showQr">Show QR code on TV</span>
                </label>
                <div id="cast-controls" hidden>
                    <button type="button" class="btn btn-primary" id="cast-start" data-cast="start" data-i18n="dashboard.cast_start">Start</button>
                    <button type="button" class="btn btn-secondary" data-cast="stop" data-i18n="dashboard.cast_stop">Stop</button>
                    <button type="button" class="btn btn-secondary" data-cast="on" data-i18n="dashboard.cast_on">On</button>
                    <button type="button" class="btn btn-secondary" data-cast="off" data-i18n="dashboard.cast_off">Off</button>
                </div>
                <p id="cast-status" role="status"></p>
            </div>
            <p data-i18n="dashboard.castModalBody">Open this address in the browser on your TV.</p>
            <div id="cast-tv-url" class="cast-tv-url"></div>
            <div class="cast-actions">
                <a class="btn btn-secondary" href="/beatify/dashboard" target="_blank" rel="noopener" data-i18n="dashboard.castOpenHere">Open here instead</a>
                <button type="button" class="btn btn-secondary" id="cast-tv-cancel-btn" data-i18n="common.cancel">Cancel</button>
            </div>`;
    document.body.appendChild(dialog);
    var opener;
    function closePicker() {
        dialog.close();
        if (opener) opener.focus({preventScroll: true});
    }
    dialog.querySelector('#cast-tv-cancel-btn').onclick = closePicker;
    dialog.addEventListener('cancel', function (event) {
        event.preventDefault();
        closePicker();
    });
    dialog.addEventListener('close', function () { flushZoom(); });
    function openPicker(event) {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        var url = event.currentTarget.href || window.location.origin + '/beatify/dashboard';
        dialog.querySelector('a').href = url;
        dialog.querySelector('#cast-tv-url').textContent = url;
        dialog.querySelectorAll('[data-i18n]').forEach(function (el) {
            el.textContent = _t(el.dataset.i18n);
        });
        dialog.querySelector('#cast-display').setAttribute('aria-label', _t('dashboard.castDisplay'));
        opener = event.currentTarget;
        dialog.showModal();
        initCastPicker();
    }
    ['host-tv-btn', 'home-dashboard-url', 'player-dashboard-url'].forEach(function (id) {
        var trigger = document.getElementById(id);
        if (trigger) trigger.addEventListener('click', openPicker);
    });
})();
