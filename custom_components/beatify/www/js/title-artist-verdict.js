/**
 * #3557: the Title & Artist round verdict, shared by the phone's reveal
 * (player-reveal.js) and the admin cards (admin/sections/render-helpers.js)
 * so both read the same answer (#4353). Pure: the callers pick the words.
 *
 * 'win' = both fields, 'partial' = one, 'miss' = none, 'pending' = the room
 * still votes on a near miss. In Title only (#4293) the title is the whole
 * answer, so the tier is never 'partial' for a hit.
 */

const GOT = { exact: 1, fuzzy: 1, near_miss_accepted: 1 };

function tierForCount(got) {
    if (got === 2) return 'win';
    if (got === 1) return 'partial';
    return 'miss';
}

/**
 * Tier of one player's own one-shot result entry.
 * @param {Object} own - the player's results entry
 * @param {boolean} votingOpen - whether the community vote is still open
 * @param {boolean} [titleOnly] - whether only the title is asked for
 * @returns {'win'|'partial'|'miss'|'pending'}
 */
export function taOwnTier(own, votingOpen, titleOnly) {
    const ts = own.title_status;
    const as = titleOnly ? ts : own.artist_status;
    if (votingOpen && (ts === 'near_miss' || as === 'near_miss')) return 'pending';
    return tierForCount((GOT[ts] ? 1 : 0) + (GOT[as] ? 1 : 0));
}

/**
 * Tier of a player: a race counts the fields this player won first, the
 * one-shot mode reads the player's own result (no result = miss).
 * @param {Object} ta - REVEAL title_artist_challenge
 * @param {string} name - player name
 * @returns {'win'|'partial'|'miss'|'pending'}
 */
export function taVerdictTier(ta, name) {
    if (ta.race) {
        const got = (ta.race.title_winner === name ? 1 : 0) + (ta.race.artist_winner === name ? 1 : 0);
        return tierForCount(ta.title_only && got ? 2 : got);
    }
    const own = (ta.results || []).find((r) => r.player === name);
    return own ? taOwnTier(own, !!ta.voting_open, ta.title_only) : 'miss';
}
