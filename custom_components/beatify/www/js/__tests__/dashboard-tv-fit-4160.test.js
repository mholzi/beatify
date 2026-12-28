/**
 * Four TV findings from the live test of v5.1.5-rc9: a sole winner's name was
 * cut (#4160), the crowns covered the statistics line (#4161), award names were
 * cut or broken mid-word (#4162) and the fun fact was cut off (#4169). There is
 * no layout engine here, so the measuring step is run against fake boxes and the
 * style rules are pinned; the layout itself was checked in a headless Chromium.
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, readSource } from './helpers/js-source.js';
import { el } from './helpers/mini-dom.js';

const DASHBOARD = readSource('dashboard.js');
const CSS = readSource('../css/dashboard.css');

const rule = (selector) => {
    const start = CSS.indexOf(`\n${selector} {`);
    expect(start, selector).toBeGreaterThan(-1);
    return CSS.slice(start, CSS.indexOf('\n}', start));
};

function fit({ cards = [], over = 0, height = 500 } = {}) {
    const podium = {
        style: { zoom: '0.5' },
        getBoundingClientRect: () => ({ top: 100 - over, height }),
    };
    const wrap = {
        querySelector: () => podium,
        getBoundingClientRect: () => ({ top: 100 }),
    };
    evaluate([declaration(DASHBOARD, 'fitEndScreen', 'dashboard.js')], 'fitEndScreen', {
        document: { querySelectorAll: () => cards, querySelector: () => wrap },
    })();
    return podium;
}

function card(name, box) {
    const player = el('player');
    Object.assign(player, { textContent: name, scrollWidth: 100, clientWidth: 100, scrollHeight: 30, clientHeight: 30 }, box);
    const node = el('card');
    node.querySelector = () => player;
    return { node, player };
}

describe('#4160 — a sole winner keeps the whole name too', () => {
    it('applies the shrink-and-wrap rule to every winner, not only in a tie', () => {
        const name = rule('#dashboard-end .end-stage-layout .dashboard-podium > .podium-place--first .podium-name');
        expect(name).toMatch(/white-space:\s*normal/);
        expect(name).toMatch(/cqi \/ var\(--word-len/);
    });
});

describe('#4161 — a podium too tall for its room is scaled into it', () => {
    it('scales by exactly what sticks out at the top', () => {
        expect(Number(fit({ over: 100, height: 500 }).style.zoom)).toBeCloseTo(0.8);
    });

    it('leaves a podium that fits alone, and resets an earlier scale', () => {
        expect(fit({ over: 0 }).style.zoom).toBe('');
    });

    it('runs after every END render', () => {
        expect(DASHBOARD).toMatch(/renderEndView\(data\);[\s\S]{0,300}fitEndScreen\(\);/);
    });
});

describe('#4162 — award names are neither cut nor broken mid-word', () => {
    it('gives a card with cut names the long layout', () => {
        const wide = card('Maximiliane-Sophie', { scrollWidth: 140 });
        const clamped = card('Anna, Bartholomäus Müller', { scrollHeight: 90 });
        const short = card('Anna', {});
        fit({ cards: [wide.node, clamped.node, short.node] });
        const long = (c) => c.node.classList.contains('superlative-card--long');
        expect([long(wide), long(clamped), long(short)]).toEqual([true, true, false]);
        expect(Number(wide.player.style['--name-len'])).toBe(18);
        expect(Number(wide.player.style['--word-len'])).toBe(12); // "Maximiliane-"
    });

    it('wraps at spaces and hyphens only, with every line shown', () => {
        expect(rule('.end-stage-layout .superlative-card--long .superlative-player')).toMatch(/display:\s*block/);
        expect(CSS).toMatch(/\.end-stage-layout \.superlative-player \{ overflow-wrap: normal; word-break: normal; \}/);
    });
});

describe('#4169 — the fun fact on the reveal is readable to the end', () => {
    it('allows six lines and no narrower clamp in the song card', () => {
        const clamps = [...CSS.matchAll(/\.reveal-axis-mode[^{}]*\.fun-fact-text \{\s*-webkit-line-clamp: (\d+)/g)]
            .map((m) => Number(m[1]));
        expect(clamps).toEqual([6]);
    });
});
