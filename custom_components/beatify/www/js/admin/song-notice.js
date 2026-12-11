/**
 * Beatify Admin: what the host sees while the next song loads, fails, or was
 * stopped (#3796).
 *
 * The TV and the guest phones already say "Next song is loading…" (#3604) and
 * "Song stopped" (#2554). The host's own page said nothing: Next came back
 * after 4 s on an unchanged reveal, and Stop left no trace. This reuses the
 * same strings (`game.songLoading`, `game.songStartFailed`, `game.stopped`)
 * and the existing idle-halt banner look.
 *
 * Pending start: Next stays disabled from `song_starting` until the next state
 * frame that leaves REVEAL (the control guard re-enables buttons on every state
 * frame, so `sync()` re-applies it while the reveal is still showing).
 *
 * Injectable (`doc`, `t`) so it unit-tests without the admin page.
 */

const NEXT_IDS = ['admin-next-round', 'admin-skip-round'];

export function createSongNotice(opts) {
    opts = opts || {};
    const doc = opts.doc || document;
    const t = opts.t || function (key) { return key; };
    let pending = false;

    function setNextDisabled(disabled) {
        NEXT_IDS.forEach(function (id) {
            const btn = doc.getElementById(id);
            if (btn) btn.disabled = disabled;
        });
    }

    function revealVisible() {
        const section = doc.getElementById('admin-reveal-section');
        return !!section && !section.classList.contains('hidden');
    }

    function hideBanner() {
        const banner = doc.getElementById('admin-reveal-song-hint');
        if (banner) banner.classList.add('hidden');
    }

    /** `song_starting` / `song_start_failed` frame. */
    function showStart(mode) {
        // Only while the reveal is on screen, so a notice that races the next
        // PLAYING state cannot linger into a later round.
        if (!revealVisible()) return;
        const banner = doc.getElementById('admin-reveal-song-hint');
        const text = doc.getElementById('admin-reveal-song-hint-text');
        if (banner && text) {
            text.textContent = t(mode === 'failed' ? 'game.songStartFailed' : 'game.songLoading');
            banner.classList.remove('hidden');
        }
        pending = true;
        setNextDisabled(true);
    }

    function setStopped(stopped) {
        const btn = doc.getElementById('admin-stop-song');
        if (!btn) return;
        const icon = btn.querySelector('.control-icon');
        const label = btn.querySelector('.control-label');
        if (stopped) {
            btn.disabled = true;
            btn.classList.add('is-stopped');
            if (icon) icon.textContent = '✓';
            if (label) label.textContent = t('game.stopped');
        } else if (btn.classList.contains('is-stopped')) {
            btn.disabled = false;
            btn.classList.remove('is-stopped');
            if (icon) icon.textContent = '⏹️';
            if (label) label.textContent = t('admin.stopSong');
        }
    }

    /** `song_stopped` frame. */
    function showStopped() {
        setStopped(true);
    }

    /**
     * Every state frame, after the control guard released its buttons.
     * @param {object} data state payload
     */
    function sync(data) {
        const phase = data && data.phase;
        if (phase !== 'REVEAL') {
            if (pending) {
                pending = false;
                setNextDisabled(false);
            }
            hideBanner();
        } else if (pending) {
            setNextDisabled(true);
        }
        setStopped(!!(data && data.song_stopped && phase === 'PLAYING'));
    }

    /** True while a pending song start keeps this button disabled (#3811). */
    function isHeld(id) {
        return pending && NEXT_IDS.indexOf(id) !== -1;
    }

    return { showStart, showStopped, sync, isHeld };
}
