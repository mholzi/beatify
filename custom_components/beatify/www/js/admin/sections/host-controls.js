/**
 * #3947: the three host controls the phone had and the admin page did not.
 *
 * Design option A ("every control at its moment"): each control appears where
 * the host's phone shows the same decision, and the markup comes from the
 * phone's own shared renderers.
 *
 *  - A1 Reveal, Title & Artist: the close-call cards with their tally and
 *    "Host decides · Accept · Reject", plus the countdown ring
 *    (../../title-artist-vote.js). No section when there is nothing to decide
 *    (no close calls, or a race round).
 *  - A2 Round running: the party-lights line above the round, collapsible, with
 *    the Off · Subtle · Full show switch (../../party-lights-line.js). Only when
 *    the lights were configured; no setup hint.
 *  - A3 lives in admin.js (showAdminEndView): the end screen's playlist picker
 *    is ../../player-next-playlist.js pointed at the admin's own button.
 *
 * Every message goes over the admin spectator socket through `send`, the same
 * socket every other host command uses, so the server's existing admin checks
 * apply unchanged (`handle_title_artist_override`, `handle_admin`).
 */

import {
    taVoteCardsHtml, taVoteStructureKey, updateTaTallies, taOutcomeCardHtml,
    createTaVoteCountdown
} from '../../title-artist-vote.js';
import {
    partyLightPayload, partyLightSegmentHtml, partyLightSubText, partyLightsLineHtml,
    partyLightsAfterStep
} from '../../party-lights-line.js';
import { tr } from '../../translate.js';

// ---------------------------------------------------------------------------
// A1: close calls on the reveal
// ---------------------------------------------------------------------------

var _countdown = createTaVoteCountdown(function() {
    return document.getElementById('admin-ta-voting-countdown');
});

/**
 * Draw (or hide) the admin reveal's close-call section.
 *
 * @param {Object|null} data - the state frame; anything but a Title & Artist
 *   REVEAL with close calls hides the section and stops the ring.
 * @param {{myName: ?string}} [opts] - the host's player name when the host also
 *   plays: their own card then says "Your close call — others decide" and
 *   still carries the host row, the phone's rule.
 * @returns {boolean} whether the section is shown
 */
export function renderAdminCloseCalls(data, opts) {
    var section = document.getElementById('admin-ta-voting');
    var cardsEl = document.getElementById('admin-ta-voting-cards');
    if (!section || !cardsEl) { _countdown.stop(); return false; }

    var ta = data && data.phase === 'REVEAL' && data.title_artist_mode
        ? data.title_artist_challenge : null;
    var nearMisses = (ta && ta.near_misses) || [];
    var outcomes = (ta && ta.near_miss_outcomes) || [];
    var votingOpen = !!(ta && ta.voting_open);

    // Nothing to decide: no challenge, a race round (no close calls by
    // design), or a reveal where every guess was clear.
    if (!ta || ta.race || (!nearMisses.length && !(outcomes.length && !votingOpen))) {
        section.classList.add('hidden');
        cardsEl.innerHTML = '';
        cardsEl._taKey = null;
        cardsEl._taHtml = null;
        _countdown.stop();
        return false;
    }
    section.classList.remove('hidden');

    var titleEl = document.getElementById('admin-ta-voting-title');
    var countdownEl = document.getElementById('admin-ta-voting-countdown');

    // Voting closed with verdicts: show how each close call was decided.
    if (!votingOpen && outcomes.length) {
        _countdown.stop();
        if (titleEl) {
            titleEl.setAttribute('data-i18n', 'titleArtist.closeCallsDecided');
            titleEl.textContent = tr('titleArtist.closeCallsDecided', 'Close calls — decided');
        }
        if (countdownEl) { countdownEl.textContent = ''; countdownEl.classList.add('hidden'); }
        var outcomeHtml = outcomes.map(taOutcomeCardHtml).join('');
        if (cardsEl._taHtml !== outcomeHtml) {
            cardsEl.innerHTML = outcomeHtml;
            cardsEl._taHtml = outcomeHtml;
            cardsEl._taKey = null;
        }
        return true;
    }

    if (titleEl) {
        titleEl.setAttribute('data-i18n', 'titleArtist.voteHeader');
        titleEl.textContent = tr('titleArtist.voteHeader', 'Close calls — vote 👍/👎');
    }
    if (countdownEl) countdownEl.classList.remove('hidden');

    // The admin page is the host, and its spectator socket has no vote of its
    // own: no 👍/👎, only the host row.
    var cardOpts = {
        votingOpen: votingOpen,
        isHost: true,
        myName: (opts && opts.myName) || null,
        myVotes: null,
        canVote: false
    };
    var key = taVoteStructureKey(nearMisses, cardOpts);
    if (!(cardsEl._taKey === key && updateTaTallies(cardsEl, nearMisses))) {
        cardsEl.innerHTML = taVoteCardsHtml(nearMisses, cardOpts);
        cardsEl._taKey = key;
        cardsEl._taHtml = null;
    }
    _countdown.sync(votingOpen, ta);
    return true;
}

/**
 * Wire Accept / Reject once, by delegation: the cards are rebuilt from every
 * broadcast. Sends the phone's own `title_artist_override` message.
 * @param {function(Object): void} send - sends one message over the admin socket
 */
export function setupAdminCloseCalls(send) {
    var cardsEl = document.getElementById('admin-ta-voting-cards');
    if (!cardsEl || cardsEl.dataset.wired === '1') return;
    cardsEl.dataset.wired = '1';
    cardsEl.addEventListener('click', function(e) {
        var btn = e.target && e.target.closest ? e.target.closest('.ta-override-btn') : null;
        if (!btn) return;
        send({
            type: 'title_artist_override',
            nearmiss_id: btn.getAttribute('data-nearmiss-id'),
            accept: btn.getAttribute('data-accept') === '1'
        });
        var card = btn.closest('.ta-vote-card');
        if (card) {
            card.querySelectorAll('.ta-override-btn').forEach(function(b) {
                b.classList.remove('is-chosen');
            });
        }
        btn.classList.add('is-chosen');
    });
}

// ---------------------------------------------------------------------------
// A2: party lights while a round runs
// ---------------------------------------------------------------------------

/** Open/closed survives the re-render of every frame; closed by default. */
var _lightsOpen = false;
/** The block last drawn, so a tap can answer before the next frame. */
var _lights = null;

/**
 * Draw (or hide) the party-lights line above the round.
 * @param {Object|null} data - the state frame (`party_lights` block)
 * @returns {boolean} whether the line is shown
 */
export function renderAdminPartyLights(data) {
    var wrap = document.getElementById('admin-party-lights');
    if (!wrap) return false;
    var lights = data && data.party_lights;
    if (!lights || !lights.configured) {
        wrap.classList.add('hidden');
        _lights = null;
        return false;
    }
    _lights = lights;
    _paintLights(lights);
    wrap.classList.remove('hidden');
    return true;
}

function _paintLights(lights) {
    var line = document.getElementById('admin-party-lights-line');
    var text = document.getElementById('admin-party-lights-text');
    var panel = document.getElementById('admin-party-lights-panel');
    var seg = document.getElementById('admin-party-lights-seg');
    var sub = document.getElementById('admin-party-lights-sub');
    if (text) text.innerHTML = partyLightsLineHtml(lights);
    if (line) {
        line.classList.toggle('is-off', !lights.active);
        line.setAttribute('aria-expanded', _lightsOpen ? 'true' : 'false');
    }
    if (panel) panel.hidden = !_lightsOpen;
    if (seg) seg.innerHTML = partyLightSegmentHtml(lights);
    if (sub) sub.textContent = partyLightSubText(lights);
}

/**
 * Wire the line (open/close) and the switch once. A step sends the phone's
 * `set_party_lights` payload; the switch moves at once, because the server
 * answers that message without a new state frame.
 * @param {function(Object): void} send - sends one message over the admin socket
 */
export function setupAdminPartyLights(send) {
    var wrap = document.getElementById('admin-party-lights');
    if (!wrap || wrap.dataset.wired === '1') return;
    wrap.dataset.wired = '1';
    var line = document.getElementById('admin-party-lights-line');
    if (line) {
        line.addEventListener('click', function() {
            _lightsOpen = !_lightsOpen;
            if (_lights) _paintLights(_lights);
        });
    }
    var seg = document.getElementById('admin-party-lights-seg');
    if (seg) {
        seg.addEventListener('click', function(e) {
            var btn = e.target && e.target.closest ? e.target.closest('[data-light-step]') : null;
            if (!btn || !_lights) return;
            var step = btn.getAttribute('data-light-step');
            send(partyLightPayload(step, _lights));
            _lights = partyLightsAfterStep(_lights, step);
            _paintLights(_lights);
        });
    }
}
