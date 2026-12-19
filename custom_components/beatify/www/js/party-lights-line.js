/**
 * Beatify — the in-game party-lights control, shared by the host's phone and
 * the admin page (#2649, #3947).
 *
 * The phone drew the status line ("6 lights flash on every reveal") and the
 * three-step switch (Off · Subtle · Full show) inline in player-game.js. #3947
 * puts the same line and switch on the admin page while a round runs, so the
 * wording, the step rule and the WebSocket message live here once. Data in,
 * strings out: the callers own their elements and their socket.
 *
 * Nothing here is drawn for a game whose lights were never configured. A
 * three-way control for a feature the host never set up would be an advert,
 * not a control — the setup stays in the wizard.
 */

import { tr } from './translate.js';

function _esc(text) {
    if (text === null || text === undefined) return '';
    // Byte-identical to player-utils.js / utils.js (#2505).
    return String(text)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

/**
 * The WebSocket message for one party-light step (#2649).
 *
 * The interesting part is not the click, it is that the two "on" steps carry
 * the entity list back to the server. Turning the lights off drops the service
 * and with it the entities; without re-sending them, "off" would be a one-way
 * door and the host could not get the lights back mid-game.
 *
 * @param {'off'|'subtle'|'party'} step
 * @param {{entity_ids?: string[]}} lights - the server's party_lights block
 */
export function partyLightPayload(step, lights) {
    if (step === 'off') {
        return {
            type: 'admin',
            action: 'set_party_lights',
            enabled: false
        };
    }
    return {
        type: 'admin',
        action: 'set_party_lights',
        enabled: true,
        entity_ids: (lights && lights.entity_ids) || [],
        // Anything that is not the middle step is the full show — a typo in a
        // step name must not silently produce a third, undefined intensity.
        intensity: step === 'subtle' ? 'subtle' : 'party'
    };
}

/**
 * `light.wohnzimmer_decke` → `Wohnzimmer decke`.
 *
 * Deliberately not a friendly-name lookup: that would mean a second request
 * for a line that is read once an evening. The object id is what the host
 * named the lamp, so it is close enough to recognise — and where it is not,
 * the count line takes over anyway.
 */
export function prettifyEntityId(entityId) {
    var raw = String(entityId || '').split('.').pop().replace(/_/g, ' ').trim();
    return raw ? raw.charAt(0).toUpperCase() + raw.slice(1) : '';
}

/** The step the lights are on right now: 'off', 'subtle' or 'party'. */
export function partyLightStep(lights) {
    if (!lights || !lights.active) return 'off';
    return lights.intensity === 'subtle' ? 'subtle' : 'party';
}

/** The sentence under the switch that says what the current step does. */
export function partyLightSubText(lights) {
    var step = partyLightStep(lights);
    if (step === 'off') return tr('admin.lightsOffSub', 'Lights stay as they were');
    if (step === 'subtle') return tr('admin.lightsSubtleSub', 'Only on the reveal, at half brightness');
    return tr('admin.lightsFullSub', 'Every beat, full brightness');
}

/**
 * The three step buttons (Off · Subtle · Full show), current one marked.
 * Each carries `data-light-step` for the caller's click handler.
 */
export function partyLightSegmentHtml(lights) {
    var current = partyLightStep(lights);
    var steps = [
        { key: 'off', label: tr('admin.lightsOff', 'Off') },
        { key: 'subtle', label: tr('admin.lightsSubtle', 'Subtle') },
        { key: 'party', label: tr('admin.lightsFull', 'Full show') }
    ];
    return '<span class="host-drawer__seg">' +
        steps.map(function(st) {
            return '<button type="button" class="host-drawer__seg-btn' +
                (st.key === current ? ' is-on' : '') +
                '" data-light-step="' + st.key + '"' +
                ' aria-pressed="' + (st.key === current ? 'true' : 'false') + '">' +
                _esc(st.label) + '</button>';
        }).join('') +
    '</span>';
}

/**
 * The status line's text as HTML: the rooms by name while they still fit on a
 * line (three or fewer), otherwise the count; or that the lights are off.
 */
export function partyLightsLineHtml(lights) {
    if (!lights || !lights.active) {
        return _esc(tr('admin.lightsLineOff', 'Lights are off for the rest of the game'));
    }
    var names = (lights.entity_ids || []).map(prettifyEntityId);
    if (names.length && names.length <= 3) {
        return '<b>' + _esc(names.join(', ')) + '</b> ' +
            _esc(tr('admin.lightsLineOnRooms', 'flash on every reveal'));
    }
    return _esc(tr('admin.lightsLineOnCount', names.length + ' lights flash on every reveal',
        { count: names.length }));
}

/**
 * The block after a step was sent, so the switch answers the tap at once.
 * `set_party_lights` does not broadcast a new state; without this the old step
 * stays lit until the next round's frame.
 */
export function partyLightsAfterStep(lights, step) {
    var next = Object.assign({}, lights || {});
    next.active = step !== 'off';
    if (step !== 'off') next.intensity = step === 'subtle' ? 'subtle' : 'party';
    return next;
}
