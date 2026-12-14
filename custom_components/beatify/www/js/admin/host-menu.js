/**
 * Beatify Admin — the ⋯ menu in the admin header (#3800, KISS option A).
 *
 * Stats, Install app, End game and Reset Beatify used to be a row of icons
 * (plus an "End game" button in the home CTA bar). They now live in one menu.
 * The items keep their ids, so the handlers that already own them (PWA install,
 * force-reset, endGame) still apply; this module only opens and closes the list.
 *
 * The list closes on a second tap of the button, a tap on any item, a tap
 * outside, and Escape (which hands focus back to the button).
 */

export function setupHostMenu(doc = document) {
    const btn = doc.getElementById('host-menu-btn');
    const list = doc.getElementById('host-menu');
    if (!btn || !list) return null;

    const isOpen = () => !list.classList.contains('hidden');
    const setOpen = (open) => {
        list.classList.toggle('hidden', !open);
        btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    };

    btn.addEventListener('click', (e) => {
        e.stopPropagation();
        setOpen(!isOpen());
        if (isOpen()) {
            const first = [...list.querySelectorAll('[role="menuitem"]')]
                .find((el) => !el.classList.contains('hidden'));
            first?.focus();
        }
    });
    // An item does its own job (its handler is bound by its owner); the menu
    // just gets out of the way.
    list.addEventListener('click', (e) => {
        if (e.target.closest('[role="menuitem"]')) setOpen(false);
    });
    doc.addEventListener('click', (e) => {
        if (isOpen() && !list.contains(e.target) && !btn.contains(e.target)) setOpen(false);
    });
    doc.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && isOpen()) {
            setOpen(false);
            btn.focus();
        }
    });
    return { isOpen, close: () => setOpen(false) };
}

/**
 * #3900 (KISS 6A): the in-game items of the ⋯ menu.
 *
 * Stop and End left the control bar so it carries the same four keys as the
 * host's phone (Pause, Down, Up, Next). The menu is where they went: Stop
 * while there is a song to stop (PLAYING, REVEAL), End game whenever a game is
 * in flight (PLAYING, REVEAL, PAUSED). Called on every state frame.
 */
export const MENU_STOP_PHASES = ['PLAYING', 'REVEAL'];
export const MENU_END_PHASES = ['PLAYING', 'REVEAL', 'PAUSED'];

export function syncHostMenuGameItems(phase, doc = document) {
    doc.getElementById('admin-stop-song')?.classList.toggle('hidden', !MENU_STOP_PHASES.includes(phase));
    doc.getElementById('home-end-game')?.classList.toggle('hidden', !MENU_END_PHASES.includes(phase));
}
