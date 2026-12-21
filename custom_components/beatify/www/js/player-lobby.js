/**
 * Beatify Player - Lobby Module
 * Lobby view rendering, QR code, player list, join flow UI
 */

import {
    state, escapeHtml, virtualPlayerList,
    initVirtualPlayerList, setVirtualPlayerListItems,
    createModalFocusTrap, specificErrorText
} from './player-utils.js';
import { showToast } from './notify.js';

var utils = window.BeatifyUtils || {};

// #1760: focus traps for the QR + invite dialogs (lazily created once each).
var _qrTrap = null;
var _inviteTrap = null;

// ============================================
// Player List Rendering (Story 3.3)
// ============================================

var previousPlayers = [];

/**
 * Render player list in lobby (Story 18.2: Virtual scrolling for 15+ players)
 * @param {Array} players - Array of player objects
 */
export function renderPlayerList(players) {
    var listEl = document.getElementById('player-list');
    var countBadgeEl = document.getElementById('player-count-badge');
    var playersSummaryEl = document.getElementById('players-summary');
    var playersEmptyEl = document.getElementById('players-empty');
    if (!listEl) return;
    if (!players || !Array.isArray(players)) {
        players = [];
    }

    var count = players.length;

    if (countBadgeEl) {
        countBadgeEl.textContent = count;
    }

    if (playersSummaryEl) {
        playersSummaryEl.textContent = count;
    }

    if (playersEmptyEl) {
        playersEmptyEl.classList.toggle('hidden', count > 0);
    }

    var sortedPlayers = players.slice().sort(function(a, b) {
        if (a.connected !== b.connected) {
            return a.connected ? -1 : 1;
        }
        return 0;
    });

    var previousNames = previousPlayers.map(function(p) { return p.name; });
    var newNames = sortedPlayers
        .filter(function(p) { return previousNames.indexOf(p.name) === -1; })
        .map(function(p) { return p.name; });

    if (!virtualPlayerList.container) {
        initVirtualPlayerList(listEl);
    }

    // Jackbox-style tile grid — mirrors admin home-view.
    // Host wears the pink "leader" variant + crown. Guests cycle through the
    // neon palette (c1 cyan → c2 green → c3 orange → c4 dim-cyan) in join
    // order so each player reads distinctly. Current player gets the cyan
    // "YOU" chip in the same top-right slot as the crown — they never
    // collide because is_admin resolves to crown first.
    var guestVariants = ['c1', 'c2', 'c3', 'c4'];
    var variantMap = {};
    var guestIdx = 0;
    sortedPlayers.forEach(function(p) {
        if (p.is_admin) {
            variantMap[p.name] = 'host';
        } else {
            variantMap[p.name] = guestVariants[guestIdx++ % guestVariants.length];
        }
    });

    var renderPlayerCard = function(player) {
        var isNew = newNames.indexOf(player.name) !== -1;
        var isYou = player.name === state.playerName;
        var isHost = player.is_admin === true;
        var isDisconnected = player.connected === false;
        var variant = variantMap[player.name] || 'c1';

        var classes = ['player-tile', 'player-tile--' + variant];
        if (isNew) classes.push('is-new');
        if (isDisconnected) classes.push('player-tile--disconnected');

        var raw = (player.name || '?').trim();
        var initial = (raw.charAt(0) || '?').toUpperCase();

        // Top-right corner marker: crown for host, else YOU chip for self, else nothing.
        var cornerMarker = '';
        if (isHost) {
            cornerMarker = '<span class="player-tile-crown" aria-hidden="true">👑</span>';
        } else if (isYou) {
            cornerMarker = '<span class="player-tile-you-chip" aria-label="' +
                escapeHtml(utils.t('leaderboard.you')) + '">YOU</span>';
        }

        // #1663 item 3 (A11y — Icon+Text Status): the "away" state now pairs a
        // pause glyph with the word (⏸ + "away") and carries an aria-label, so a
        // disconnected player isn't signalled by the greyed-out border colour
        // alone.
        var awayBadge = isDisconnected
            ? '<span class="player-tile-away" role="img" aria-label="' + escapeHtml(utils.t('lobby.away')) + '">' +
                  '<span class="player-tile-away-glyph" aria-hidden="true">⏸</span>' +
                  escapeHtml(utils.t('lobby.away')) +
              '</span>'
            : '';

        return '<div class="' + classes.join(' ') + '" data-player="' + escapeHtml(raw) + '">' +
            '<span class="player-tile-initial">' + escapeHtml(initial) + '</span>' +
            '<span class="player-tile-name">' + escapeHtml(raw) + '</span>' +
            cornerMarker +
            awayBadge +
        '</div>';
    };

    setVirtualPlayerListItems(sortedPlayers, renderPlayerCard);

    setTimeout(function() {
        var container = virtualPlayerList.isVirtual ? virtualPlayerList.contentWrapper : listEl;
        if (!container) return;
        var newCards = container.querySelectorAll('.is-new');
        for (var i = 0; i < newCards.length; i++) {
            newCards[i].classList.remove('is-new');
        }
    }, 2000);

    previousPlayers = players.slice();
}

// ============================================
// Lobby brief (#2647)
// ============================================

/**
 * The one sentence that says what game this is, on the guest's phone.
 *
 * Same builder, same words, same colours as the TV (`dashboard.js`) — the
 * wording lives in `utils.js` precisely so the two surfaces cannot drift into
 * telling the room two different things about the same game.
 *
 * @param {Object} data - LOBBY state payload
 */
export function renderLobbyBriefLine(data) {
    if (!utils.renderLobbyBrief) return;
    utils.renderLobbyBrief(document.getElementById('lobby-brief'), data);
}

// ============================================
// Difficulty Badge (Story 14.1)
// ============================================

/**
 * Render difficulty badge in lobby and game views
 * @param {string} difficulty - Difficulty level ('easy', 'normal', or 'hard')
 * @param {boolean} [titleArtistMode] - when true, hide the badge (#1180): the
 *   year-distance difficulty doesn't apply in Title & Artist mode.
 */
export function renderDifficultyBadge(difficulty, titleArtistMode) {
    var lobbyBadge = document.getElementById('lobby-difficulty-badge');
    var gameBadge = document.getElementById('game-difficulty-badge');

    // #1180: difficulty is year-distance scoring — it has no meaning in Title &
    // Artist mode. Hide the badge instead of showing a misleading "Normal".
    if (titleArtistMode) {
        if (lobbyBadge) lobbyBadge.classList.add('hidden');
        if (gameBadge) gameBadge.classList.add('hidden');
        return;
    }

    var labelKey = {
        easy: 'game.difficultyEasy',
        normal: 'game.difficultyNormal',
        hard: 'game.difficultyHard'
    }[difficulty] || 'game.difficultyNormal';

    var label = utils.t(labelKey);

    if (lobbyBadge) {
        lobbyBadge.textContent = label;
        lobbyBadge.className = 'difficulty-badge difficulty-badge--' + (difficulty || 'normal');
    }

    if (gameBadge) {
        gameBadge.textContent = label;
        gameBadge.className = 'difficulty-badge difficulty-badge--' + (difficulty || 'normal');
    }
}

// ============================================
// QR Code Sharing (Story 3.4)
// ============================================

var currentJoinUrl = null;

/**
 * Render QR code for sharing
 * @param {string} joinUrl - URL to encode in QR
 */
export function renderQRCode(joinUrl) {
    if (!joinUrl) return;

    var container = document.getElementById('player-qr-code');
    if (!container) return;

    // #1764: renderQRCode fires on EVERY state broadcast (player-core:660),
    // outside the #1706/#1707 coalescers. Without a guard a 20-player
    // submission burst = 20 full Reed-Solomon encodes + DOM rebuilds per phone
    // per round for a URL that never changes. Skip when the URL is unchanged
    // and a QR is already in the DOM. A new game_id yields a different join_url
    // (so the guard falls through and re-renders); container.firstChild being
    // null (DOM rebuilt/cleared) also forces a re-render.
    if (joinUrl === currentJoinUrl && container.firstChild) return;
    currentJoinUrl = joinUrl;

    container.innerHTML = '';

    if (typeof QRCode !== 'undefined') {
        new QRCode(container, {
            text: joinUrl,
            width: 128,
            height: 128,
            colorDark: '#000000',
            colorLight: '#ffffff',
            correctLevel: QRCode.CorrectLevel.M
        });
    } else {
        container.innerHTML = '<p class="status-error">' + escapeHtml(utils.t('lobby.qrLibraryMissing')) + '</p>';
    }

    container.onclick = openQRModal;
    container.onkeydown = function(e) {
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            openQRModal();
        }
    };
}

function openQRModal() {
    if (!currentJoinUrl) return;

    var modal = document.getElementById('qr-modal');
    var modalCode = document.getElementById('qr-modal-code');
    if (!modal || !modalCode) return;

    modalCode.innerHTML = '';

    if (typeof QRCode !== 'undefined') {
        new QRCode(modalCode, {
            text: currentJoinUrl,
            width: 256,
            height: 256,
            colorDark: '#000000',
            colorLight: '#ffffff',
            correctLevel: QRCode.CorrectLevel.M
        });
    } else {
        modalCode.innerHTML = '<p class="status-error">' + escapeHtml(utils.t('lobby.qrLibraryMissing')) + '</p>';
    }

    modal.classList.remove('hidden');
    document.body.style.overflow = 'hidden';

    // #1760: trap focus in the dialog, Escape closes, focus restores on close.
    var closeBtn = document.getElementById('qr-modal-close');
    _qrTrap = _qrTrap || createModalFocusTrap(modal, {
        contentSelector: '.qr-modal-content'
    });
    _qrTrap.activate({ initialFocus: closeBtn, onEscape: closeQRModal });
}

function closeQRModal() {
    var modal = document.getElementById('qr-modal');
    if (modal) {
        modal.classList.add('hidden');
        document.body.style.overflow = '';
    }
    if (_qrTrap) _qrTrap.deactivate(); // #1760
}

/**
 * Setup QR modal event handlers
 */
export function setupQRModal() {
    var modal = document.getElementById('qr-modal');
    var backdrop = modal ? modal.querySelector('.qr-modal-backdrop') : null;
    var closeBtn = document.getElementById('qr-modal-close');

    if (backdrop) {
        backdrop.addEventListener('click', closeQRModal);
    }
    if (closeBtn) {
        closeBtn.addEventListener('click', closeQRModal);
    }

    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape' && modal && !modal.classList.contains('hidden')) {
            closeQRModal();
        }
    });
}

// ============================================
// Invite Modal (Story 16.5)
// ============================================

export function openInviteModal() {
    if (!currentJoinUrl) return;

    var modal = document.getElementById('invite-modal');
    var modalCode = document.getElementById('invite-modal-code');
    var urlInput = document.getElementById('invite-modal-url');
    if (!modal || !modalCode) return;

    modalCode.innerHTML = '';

    if (typeof QRCode !== 'undefined') {
        new QRCode(modalCode, {
            text: currentJoinUrl,
            width: 256,
            height: 256,
            colorDark: '#000000',
            colorLight: '#ffffff',
            correctLevel: QRCode.CorrectLevel.M
        });
    } else {
        modalCode.innerHTML = '<p class="status-error">' + escapeHtml(utils.t('lobby.qrLibraryMissing')) + '</p>';
    }

    if (urlInput) {
        urlInput.value = currentJoinUrl;
    }

    modal.classList.remove('hidden');
    document.body.style.overflow = 'hidden';

    // #1760: trap focus in the dialog, Escape closes, focus restores on close.
    var closeBtn = document.getElementById('invite-modal-close');
    _inviteTrap = _inviteTrap || createModalFocusTrap(modal, {
        contentSelector: '.invite-modal-content'
    });
    _inviteTrap.activate({ initialFocus: closeBtn, onEscape: closeInviteModal });
}

export function closeInviteModal() {
    var modal = document.getElementById('invite-modal');
    if (modal) {
        modal.classList.add('hidden');
        document.body.style.overflow = '';
    }
    var feedback = document.getElementById('invite-copy-feedback');
    if (feedback) feedback.classList.add('hidden');
    if (_inviteTrap) _inviteTrap.deactivate(); // #1760
}

function copyJoinUrl() {
    var urlInput = document.getElementById('invite-modal-url');
    var feedback = document.getElementById('invite-copy-feedback');
    if (!urlInput || !currentJoinUrl) return;

    if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(currentJoinUrl).then(function() {
            showCopyFeedback(feedback);
        }).catch(function() {
            fallbackCopy(urlInput, feedback);
        });
    } else {
        fallbackCopy(urlInput, feedback);
    }
}

function fallbackCopy(urlInput, feedback) {
    urlInput.select();
    urlInput.setSelectionRange(0, 99999);
    try {
        document.execCommand('copy');
        showCopyFeedback(feedback);
    } catch (e) {
        console.warn('[Beatify] Copy failed:', e);
    }
}

function showCopyFeedback(feedback) {
    if (!feedback) return;
    feedback.classList.remove('hidden');
    setTimeout(function() {
        feedback.classList.add('hidden');
    }, 2000);
}

/**
 * Setup invite modal event handlers
 */
export function setupInviteModal() {
    var modal = document.getElementById('invite-modal');
    var backdrop = modal ? modal.querySelector('.invite-modal-backdrop') : null;
    var closeBtn = document.getElementById('invite-modal-close');
    var inviteBtn = document.getElementById('invite-players-btn');
    var copyBtn = document.getElementById('invite-copy-btn');

    if (backdrop) {
        backdrop.addEventListener('click', closeInviteModal);
    }
    if (closeBtn) {
        closeBtn.addEventListener('click', closeInviteModal);
    }
    if (inviteBtn) {
        inviteBtn.addEventListener('click', openInviteModal);
    }
    if (copyBtn) {
        copyBtn.addEventListener('click', copyJoinUrl);
    }

    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape' && modal && !modal.classList.contains('hidden')) {
            closeInviteModal();
        }
    });
}

// ============================================
// Admin Controls (Story 3.5)
// ============================================

/**
 * Update admin controls visibility based on player state
 * @param {Array} players - Players from state
 */
export function updateAdminControls(players) {
    var adminControls = document.getElementById('admin-controls');
    var lobbyStatus = document.getElementById('lobby-status');
    if (!adminControls) return;
    if (!players || !Array.isArray(players)) {
        players = [];
    }

    var currentPlayer = players.find(function(p) { return p.name === state.playerName; });
    var playerIsAdmin = currentPlayer?.is_admin === true;

    // #4007: "Cast to TV" opens the TV view; only the host has a use for it.
    var dashboardLink = document.getElementById('player-dashboard-url');
    if (dashboardLink) dashboardLink.classList.toggle('hidden', !playerIsAdmin);

    if (playerIsAdmin) {
        adminControls.classList.remove('hidden');
        if (lobbyStatus) lobbyStatus.classList.add('hidden');
    } else {
        adminControls.classList.add('hidden');
        if (lobbyStatus) lobbyStatus.classList.remove('hidden');
    }
}

/**
 * Setup admin control event handlers
 */
export function setupAdminControls() {
    var startBtn = document.getElementById('start-game-btn');

    startBtn?.addEventListener('click', function() {
        // #3941: a closed socket shows the reconnect overlay; the button stays as it is.
        if (!state.sendOrReconnect || !state.sendOrReconnect({
            type: 'admin',
            action: 'start_game'
        })) return;

        startBtn.disabled = true;
        startBtn.textContent = utils.t('game.starting');
    });
}

/**
 * Surface a failed game start in the lobby (#2551).
 *
 * A start that the server refuses — no media player, no playable songs, no
 * playlist — used to be routed to the in-game submit-error handler, which
 * wrote the message onto the HIDDEN #submit-btn. On screen the Start button
 * simply sat on "Starting…" forever with no explanation.
 *
 * Returns true when the error belonged to the lobby and has been handled.
 */
export function handleStartFailure(data) {
    var lobby = document.getElementById('lobby-view');
    if (!lobby || lobby.classList.contains('hidden')) return false;

    var startBtn = document.getElementById('start-game-btn');
    if (!startBtn) return false;

    // #3607: a duplicate start (the admin's other start control, a re-tap)
    // reached a game that is already running. Not a failure: no toast, and the
    // button stays on "Starting…" until the state broadcast leaves the lobby.
    if (data && data.message_key === 'ALREADY_STARTED') return true;

    // The click handler flattened the button to a text node, so rebuild the
    // icon + label it ships with rather than leaving a bare string.
    startBtn.disabled = false;
    startBtn.textContent = '';
    var icon = document.createElement('span');
    icon.className = 'btn-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '🎉';
    var label = document.createElement('span');
    label.setAttribute('data-i18n', 'lobby.startGame');
    label.textContent = utils.t('lobby.startGame', 'Start Game');
    startBtn.appendChild(icon);
    startBtn.appendChild(label);

    var code = data && data.code;
    // #3076: the specific message ("Need at least one connected player to start") before
    // the generic errors.<CODE> ("Game has not started").
    var message = specificErrorText(data, utils.t)
        || (code ? utils.t('errors.' + code) : null);
    if (!message || message === 'errors.' + code) {
        message = (data && data.message) || utils.t('errors.startNotPossible');
    }
    showToast(message);
    return true;
}

// ============================================
// Toast Notifications
// ============================================

/**
 * Show welcome back toast (Story 11.2)
 * @param {string} name - Player name
 */
export function showWelcomeBackToast(name) {
    var indicator = document.getElementById('volume-indicator');
    if (indicator) {
        indicator.textContent = utils.t('player.welcomeBack', {name: name});
        indicator.classList.remove('hidden');
        indicator.classList.add('is-visible');
        setTimeout(function() {
            indicator.classList.remove('is-visible');
            setTimeout(function() {
                indicator.classList.add('hidden');
            }, 300);
        }, 2000);
    }
}

/**
 * Show early reveal toast (Story 20.9)
 */
export function showEarlyRevealToast() {
    var indicator = document.getElementById('volume-indicator');
    if (indicator) {
        indicator.textContent = utils.t('earlyReveal.message') || 'All guesses in!';
        indicator.classList.remove('hidden');
        indicator.classList.add('is-visible');
        setTimeout(function() {
            indicator.classList.remove('is-visible');
            setTimeout(function() {
                indicator.classList.add('hidden');
            }, 300);
        }, 1500);
    }
}
