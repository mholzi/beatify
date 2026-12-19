/**
 * Beatify — Title & Artist "Crowd Court" cards, shared by the host's phone and
 * the admin page (#3947).
 *
 * Until #3947 only the phone (player-reveal.js) could draw the close-call
 * cards, and with them the host's "Host decides · Accept · Reject" row. The
 * admin page had no way to decide a close call at all. Design option A puts
 * the same cards on the admin reveal, at the same moment, so the markup lives
 * here once and both pages call it. Everything is data in, HTML out: the
 * caller says who is looking (`myName`), whether that viewer is the host and
 * whether it may vote itself; the module knows nothing about either page's
 * state or socket.
 *
 * The rule for a host who also plays is the phone's: nobody votes on their own
 * close call, but the host still decides it. The admin page passes
 * `canVote: false` — its socket is the spectator socket, which has no vote —
 * and keeps the host row.
 */

import { tr } from './translate.js';

/** Mirrors TITLE_ARTIST_VOTE_WINDOW_SECONDS (const.py). */
export var VOTE_WINDOW_SECONDS = 30;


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

/** "title"/"artist" → the localized field label on a card. */
export function taFieldLabel(field) {
    return field === 'artist'
        ? tr('titleArtist.artistLabel', 'Artist')
        : tr('titleArtist.titleLabel', 'Song title');
}

function _initial(name) {
    return ((name || '?').trim().charAt(0) || '?').toUpperCase();
}

/**
 * One resolved near-miss for the post-voting "decided" view: avatar, who ·
 * field, the guess, the final 👍/👎 tally and the verdict badge (#1180, #1243).
 * @param {Object} o - a near_miss_outcomes entry
 */
export function taOutcomeCardHtml(o) {
    var accepted = !!o.accepted;
    var verdict = accepted ? '✓ +' + (o.points || 0) : '✗';
    return '<div class="ta-outcome-card ta-outcome-card--' + (accepted ? 'accepted' : 'rejected') + '">' +
        '<span class="ta-outcome-avatar" aria-hidden="true">' + _esc(_initial(o.player)) + '</span>' +
        '<div class="ta-outcome-main">' +
            '<div class="ta-outcome-who">' + _esc(o.player) +
                ' <span class="ta-outcome-field">· ' + _esc(taFieldLabel(o.field)) + '</span></div>' +
            '<div class="ta-outcome-guess">“' + _esc(o.guess || '—') + '”</div>' +
            '<div class="ta-outcome-tally">👍 ' + (o.votes_yes || 0) + ' · 👎 ' + (o.votes_no || 0) + '</div>' +
        '</div>' +
        '<span class="ta-outcome-verdict ta-outcome-verdict--' + (accepted ? 'accepted' : 'rejected') + '">' +
            verdict + '</span>' +
    '</div>';
}

/**
 * #3379: everything about the vote cards except the tallies. While this stays
 * the same between two frames, the cards are updated in place.
 * @param {Array} nearMisses
 * @param {{votingOpen:boolean, isHost:boolean, myName:?string, myVotes:?Object, canVote:?boolean}} opts
 */
export function taVoteStructureKey(nearMisses, opts) {
    var myVotes = opts.myVotes || {};
    return JSON.stringify([!!opts.votingOpen, !!opts.isHost, opts.canVote !== false,
        tr('titleArtist.youVoted', ''), nearMisses.map(function(nm) {
            var myVote = myVotes[nm.id];
            return [nm.id, nm.player, nm.guess, taFieldLabel(nm.field), nm.player === opts.myName,
                myVote === true ? 1 : (myVote === false ? 0 : -1)];
        })]);
}

/**
 * The live vote cards. Same markup on both pages, so styles.css styles both.
 *
 * - The owner of a close call never votes on it (own note instead).
 * - `canVote` (default true) draws the 👍/👎 buttons for everyone else; the
 *   admin page passes false.
 * - The host row ("Host decides · Accept · Reject") is drawn for the host on
 *   every card while voting is open, the host's own card included.
 *
 * @param {Array} nearMisses
 * @param {{votingOpen:boolean, isHost:boolean, myName:?string, myVotes:?Object, canVote:?boolean}} opts
 */
export function taVoteCardsHtml(nearMisses, opts) {
    var myVotes = opts.myVotes || {};
    var votingOpen = !!opts.votingOpen;
    var canVote = opts.canVote !== false;
    var html = '';
    (nearMisses || []).forEach(function(nm) {
        var isOwn = !!opts.myName && nm.player === opts.myName;
        var yes = nm.votes_yes || 0;
        var no = nm.votes_no || 0;
        // Crowd Court tally bars: split the track by share of votes cast.
        var total = yes + no;
        var yesPct = total ? Math.round((yes / total) * 100) : 0;
        var noPct = total ? 100 - yesPct : 0;

        html += '<div class="ta-vote-card' + (isOwn ? ' ta-vote-card--mine' : '') +
            '" data-nearmiss-id="' + _esc(nm.id) + '">' +
            '<div class="ta-vote-card-head">' +
                '<span class="ta-vote-avatar" aria-hidden="true">' + _esc(_initial(nm.player)) + '</span>' +
                '<span class="ta-vote-who">' + _esc(nm.player) + '</span>' +
                '<span class="ta-vote-field">' + _esc(taFieldLabel(nm.field)) + '</span>' +
            '</div>' +
            '<div class="ta-vote-guess">“' + _esc(nm.guess || '—') + '”</div>' +
            '<div class="ta-vote-tally">' +
                '<div class="ta-tally-row">' +
                    '<span class="ta-tally-yes">👍 ' + yes + '</span>' +
                    '<span class="ta-tally-track"><span class="ta-tally-fill ta-tally-fill--yes" style="width:' + yesPct + '%"></span></span>' +
                '</div>' +
                '<div class="ta-tally-row">' +
                    '<span class="ta-tally-no">👎 ' + no + '</span>' +
                    '<span class="ta-tally-track"><span class="ta-tally-fill ta-tally-fill--no" style="width:' + noPct + '%"></span></span>' +
                '</div>' +
            '</div>';

        if (isOwn) {
            html += '<div class="ta-vote-own-note">' +
                _esc(tr('titleArtist.yourCloseCall', 'Your close call — others decide')) + '</div>';
        } else if (votingOpen && canVote) {
            // Restore this viewer's choice across re-renders: chosen button
            // stays lit, the other dims, and a caption confirms (re-voting is
            // allowed, so both buttons remain tappable).
            var myVote = myVotes[nm.id];
            var hasVoted = (myVote === true || myVote === false);
            html += '<div class="ta-vote-actions' + (hasVoted ? ' ta-vote-actions--voted' : '') + '">' +
                '<button type="button" class="ta-vote-btn ta-vote-btn--yes' + (myVote === true ? ' is-chosen' : '') + '" ' +
                    'data-nearmiss-id="' + _esc(nm.id) + '" data-accept="1">👍</button>' +
                '<button type="button" class="ta-vote-btn ta-vote-btn--no' + (myVote === false ? ' is-chosen' : '') + '" ' +
                    'data-nearmiss-id="' + _esc(nm.id) + '" data-accept="0">👎</button>' +
            '</div>';
            if (hasVoted) {
                html += '<div class="ta-voted-caption">' +
                    _esc(tr('titleArtist.youVoted', 'You voted')) + ' ' +
                    (myVote ? '👍' : '👎') + ' · ' +
                    _esc(tr('titleArtist.tapToChange', 'tap to change')) + '</div>';
            }
        }

        // Host override row (always shown to the host while voting is open).
        if (opts.isHost && votingOpen) {
            html += '<div class="ta-override-actions">' +
                '<span class="ta-override-label">' + _esc(tr('titleArtist.hostOverride', 'Host decides')) + '</span>' +
                '<button type="button" class="ta-override-btn ta-override-btn--accept" ' +
                    'data-nearmiss-id="' + _esc(nm.id) + '" data-accept="1" ' +
                    'data-i18n="titleArtist.accept">' + _esc(tr('titleArtist.accept', 'Accept')) + '</button>' +
                '<button type="button" class="ta-override-btn ta-override-btn--reject" ' +
                    'data-nearmiss-id="' + _esc(nm.id) + '" data-accept="0" ' +
                    'data-i18n="titleArtist.reject">' + _esc(tr('titleArtist.reject', 'Reject')) + '</button>' +
            '</div>';
        }

        html += '</div>';
    });
    return html;
}

/**
 * #3379: write the new tallies into the cards already on screen. Returns false
 * when the cards are not the ones expected, and the caller rebuilds them.
 */
export function updateTaTallies(cardsEl, nearMisses) {
    var cards = cardsEl.children || [];
    if (cards.length !== nearMisses.length) return false;
    var parts = [];
    for (var i = 0; i < nearMisses.length; i++) {
        var card = cards[i];
        if (!card || !card.querySelector) return false;
        var p = {
            yesText: card.querySelector('.ta-tally-yes'),
            noText: card.querySelector('.ta-tally-no'),
            yesFill: card.querySelector('.ta-tally-fill--yes'),
            noFill: card.querySelector('.ta-tally-fill--no')
        };
        if (!p.yesText || !p.noText || !p.yesFill || !p.noFill) return false;
        parts.push(p);
    }
    var u = (typeof window !== 'undefined' && window.BeatifyUtils) || {};
    nearMisses.forEach(function(nm, idx) {
        var yes = nm.votes_yes || 0;
        var no = nm.votes_no || 0;
        var pct = u.taTallyPercents ? u.taTallyPercents(yes, no) : null;
        var yesPct = pct ? pct.yes : ((yes + no) ? Math.round((yes / (yes + no)) * 100) : 0);
        var noPct = pct ? pct.no : ((yes + no) ? 100 - yesPct : 0);
        parts[idx].yesText.textContent = '👍 ' + yes;
        parts[idx].noText.textContent = '👎 ' + no;
        parts[idx].yesFill.style.width = yesPct + '%';
        parts[idx].noFill.style.width = noPct + '%';
    });
    return true;
}

/**
 * The vote countdown ring, ticking from the server's authoritative
 * `vote_seconds_remaining` (re-synced on every broadcast). Anchoring to a
 * server-computed remaining instead of comparing a server epoch to the client
 * clock avoids clock-skew drift. Falls back to VOTE_WINDOW_SECONDS only if the
 * field is absent.
 *
 * @param {function(): ?Element} getEl - the ring element (looked up per call)
 * @returns {{sync: function(boolean, Object), stop: function()}}
 */
export function createTaVoteCountdown(getEl) {
    var timer = null;

    function stop() {
        if (timer) {
            clearInterval(timer);
            timer = null;
        }
    }

    function start(ta) {
        stop();
        var cd = getEl();
        if (!cd) return;
        var serverRemaining = (ta && typeof ta.vote_seconds_remaining === 'number')
            ? ta.vote_seconds_remaining
            : VOTE_WINDOW_SECONDS;
        var endAt = Date.now() + serverRemaining * 1000;

        function paint() {
            var remaining = Math.max(0, Math.ceil((endAt - Date.now()) / 1000));
            // Bare number inside the circle, with a conic arc that drains as the
            // window closes. aria-label keeps the full phrase for screen readers.
            cd.textContent = String(remaining);
            cd.setAttribute('aria-label', tr('titleArtist.voteCountdown', remaining + 's', { seconds: remaining }));
            cd.style.setProperty('--ta-vote-progress',
                (remaining / VOTE_WINDOW_SECONDS * 360) + 'deg');
            cd.classList.remove('ta-voting-countdown--closed');
            if (remaining <= 0) stop();
        }
        paint();
        timer = setInterval(paint, 500);
    }

    /** Run the ring while voting is open; show "Voting closed" once it is not. */
    function sync(votingOpen, ta) {
        if (votingOpen) {
            start(ta);
            return;
        }
        stop();
        var cd = getEl();
        if (cd) {
            cd.textContent = tr('titleArtist.voteClosed', 'Voting closed');
            cd.removeAttribute('aria-label');
            cd.classList.add('ta-voting-countdown--closed');
        }
    }

    return { sync: sync, stop: stop };
}
