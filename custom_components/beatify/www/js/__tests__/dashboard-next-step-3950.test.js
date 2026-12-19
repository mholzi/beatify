/**
 * #3950: the TV end screen says what happens next.
 *
 * The guest phones read "Mia is picking the next playlist — stay put" while
 * the TV showed only the podium. One line under the podium now says the same
 * sentence, from the same keys (leaderboard.hostPicking / hostPickingNoName)
 * and the same host rule as the phone's hostNameOf. The shipped functions are
 * cut out of dashboard.js and run against the shipped locale files.
 */
import { describe, it, expect, vi } from 'vitest';
import { declaration, evaluate, locale, readSource } from './helpers/js-source.js';
import { doc, el, translator } from './helpers/mini-dom.js';

const DASHBOARD = readSource('dashboard.js');
const HTML = readSource('../dashboard.html');
const CSS = readSource('../css/dashboard.css');

const SNIPPETS = [
    'var END_NEXT_STEP_AT_MS = 2800;',
    'var END_NEXT_STEP_FADE_MS = 300;',
    declaration(DASHBOARD, 'endHostName', 'dashboard.js'),
    declaration(DASHBOARD, 'endNextStepSegments', 'dashboard.js'),
    declaration(DASHBOARD, 'renderEndNextStep', 'dashboard.js'),
    declaration(DASHBOARD, 'playEndNextStep', 'dashboard.js'),
];

function textNode(text) {
    return { nodeType: 3, textContent: text };
}

/** Render the line for `leaderboard` in `lang`; returns the line element. */
function renderLine(leaderboard, lang = 'en') {
    const line = el('end-next-step');
    line.textContent = 'stale';
    const document = doc({ 'end-next-step': line });
    document.createTextNode = textNode;
    const render = evaluate(SNIPPETS, 'renderEndNextStep', { document, utils: translator(locale(lang)) });
    render(leaderboard);
    return line;
}

const text = (line) => line.appended.map((n) => n.textContent).join('');
const bold = (line) => line.appended.filter((n) => n.tagName === 'B');

const BOARD = [
    { name: 'Jonas', rank: 1, score: 128 },
    { name: 'Mia', rank: 2, score: 97, is_admin: true },
    { name: 'Lea', rank: 3, score: 80 },
];

describe('the next-step line under the TV podium (#3950)', () => {
    it("names the host the phone's way, in the phone's sentence", () => {
        const line = renderLine(BOARD);
        expect(line.textContent).toBe('');   // the previous frame is cleared
        expect(text(line)).toBe('Mia is picking the next playlist — stay put');
        expect(bold(line).map((n) => n.textContent)).toEqual(['Mia']);
        expect(bold(line)[0].className).toBe('end-next-step__name');
    });

    it('uses the no-name sentence when the host runs the game from the admin page', () => {
        const line = renderLine(BOARD.map(({ is_admin, ...p }) => p));
        expect(text(line)).toBe('The host is picking the next playlist — stay put');
        expect(bold(line)).toHaveLength(0);
    });

    it('speaks the TV language, the name where the language puts it', () => {
        const de = renderLine(BOARD, 'de');
        expect(text(de)).toBe('Mia sucht die nächste Playlist aus — bleib dran');
        expect(bold(de).map((n) => n.textContent)).toEqual(['Mia']);
        expect(text(renderLine([], 'de'))).toBe('Der Gastgeber sucht die nächste Playlist aus — bleib dran');
    });

    it('keeps a name with replacement patterns as it is', () => {
        const line = renderLine([{ name: '$& <b>', rank: 1, score: 1, is_admin: true }]);
        expect(bold(line)[0].textContent).toBe('$& <b>');
        expect(text(line)).toBe('$& <b> is picking the next playlist — stay put');
    });

    it('picks the same host as the phone (hostNameOf)', async () => {
        const endHostName = evaluate(SNIPPETS, 'endHostName', { document: {}, utils: {} });
        const boards = [
            BOARD,
            [{ name: 'Ana', is_admin: false }],
            [{ name: '', is_admin: true }, { name: 'Bo', is_admin: true }],
            null,
            [],
        ];
        // player-end.js is the phone's source of truth; the TV copy must agree.
        const hostNameOf = evaluate([declaration(readSource('player-end.js'), 'hostNameOf', 'player-end.js')], 'hostNameOf');
        for (const b of boards) expect(endHostName(b)).toBe(hostNameOf(b));
    });

    it('fades in after the podium, opacity only, resting visible', () => {
        const line = el('end-next-step');
        line.animate = vi.fn();
        const play = evaluate(SNIPPETS, 'playEndNextStep', { document: doc({ 'end-next-step': line }), utils: {} });
        play(3600);   // behind a closing moment
        const [frames, opts] = line.animate.mock.calls[0];
        expect(frames).toEqual([{ opacity: 0 }, { opacity: 1 }]);
        expect(opts).toMatchObject({ delay: 3600 + 2800, duration: 300, fill: 'backwards' });
    });

    it('is only faded in with the podium build, and written on every frame', () => {
        const body = declaration(DASHBOARD, 'renderEndView', 'dashboard.js');
        expect(body).toMatch(/renderEndNextStep\(leaderboard\);\s*if \(podiumBuilds\) playEndNextStep\(stageAt\);/);
    });

    it('sits under the podium and places 4+, before the highlights', () => {
        const wrap = HTML.slice(HTML.indexOf('class="end-podium-wrap"'), HTML.indexOf('end-panel--highlights'));
        expect(wrap.indexOf('id="end-leaderboard"')).toBeLessThan(wrap.indexOf('id="end-next-step"'));
    });

    it('is sofa-sized and muted, the name white', () => {
        const rule = CSS.match(/\.end-stage-layout \.end-next-step \{[^}]*\}/)[0];
        expect(rule).toContain('font-size: calc(1.4 * var(--u))');   // ~27 px at 1080p
        expect(rule).toContain('color: var(--color-text-neon-muted)');
        expect(CSS).toMatch(/\.end-next-step__name \{ color: var\(--color-text-white\); font-weight: 700; \}/);
    });
});
