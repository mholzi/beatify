/**
 * #4293: Title only switches itself on for a single-artist playlist selection.
 * Pure, used by the setup wizard.
 */

/**
 * #4293: the one primary artist of the selected playlists, or null. The server
 * puts `single_artist` on a playlist whose songs all share one.
 *
 * @param {string[]} paths - selected playlist paths
 * @param {Object[]} playlists - playlist metadata from /api/status
 * @returns {string|null}
 */
export function singleArtistOf(paths, playlists) {
    let found = null;
    for (const path of paths || []) {
        const meta = (playlists || []).find((p) => p && p.path === path);
        const name = meta && meta.single_artist;
        if (!name) return null;
        if (found && found.toLowerCase() !== name.toLowerCase()) return null;
        found = name;
    }
    return found;
}

/**
 * #4293: Title only after the playlist selection changed. A single-artist
 * selection switches it on; leaving that selection undoes only what this
 * switched on. A host's own pick (`auto` false) is never taken back.
 *
 * @param {{titleOnly: boolean, auto: boolean}} current
 * @param {string[]} paths
 * @param {Object[]} playlists
 * @returns {{titleOnly: boolean, auto: boolean}}
 */
export function titleOnlyAfterSelection(current, paths, playlists) {
    if (singleArtistOf(paths, playlists)) {
        return current.titleOnly ? current : { titleOnly: true, auto: true };
    }
    return current.auto ? { titleOnly: false, auto: false } : current;
}
