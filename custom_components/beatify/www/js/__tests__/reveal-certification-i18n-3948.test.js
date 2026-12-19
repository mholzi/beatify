/**
 * #3948 - certifications were rendered as the raw English data string
 * ("2x Platinum (UK)") in every locale. Level, count and country now go
 * through i18n; anything unparsable keeps the raw string.
 */
import { describe, it, expect } from 'vitest';
import { readSource, declaration, evaluate, locale } from './helpers/js-source.js';

const SRC = readSource('player-reveal.js');
const LABEL = 'player-reveal.js';

function flat(obj, prefix = '') {
    const out = {};
    for (const [k, v] of Object.entries(obj)) {
        const key = prefix ? `${prefix}.${k}` : k;
        if (v && typeof v === 'object') Object.assign(out, flat(v, key));
        else out[key] = v;
    }
    return out;
}

/** Render badges the way the browser would, in the given locale. */
function render(lang, certs) {
    const dict = flat(locale(lang));
    const utils = { t: (key, fallback) => (key in dict ? dict[key] : fallback || key) };
    const snippets = [
        declaration(SRC, '_tOr', LABEL),
        declaration(SRC, 'CERT_LEVELS', LABEL),
        declaration(SRC, 'CERT_COUNTRIES', LABEL),
        'var CERT_PATTERN = ' + SRC.match(/var CERT_PATTERN = (\/.*\/i);/)[1] + ';',
        declaration(SRC, 'localizeCertification', LABEL),
        declaration(SRC, 'getCertificationBadgeClass', LABEL),
        declaration(SRC, 'getCertificationIcon', LABEL),
        declaration(SRC, 'renderCertificationBadges', LABEL),
    ];
    const escapeHtml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
    return evaluate(snippets, 'renderCertificationBadges(certs)', { utils, escapeHtml, certs });
}

const text = (html) => html.replace(/<[^>]+>/g, '');

describe('#3948 certification badges follow the UI language', () => {
    it('german: count, level and country are localized', () => {
        const out = render('de', ['2x Platinum (UK)', 'Gold (Germany)', 'Diamond (US)']);
        expect(out.map(text)).toEqual(['💿2× Platin (UK)', '🥇Gold (Deutschland)', '💎Diamant (US)']);
    });

    it('english keeps the same wording, with the real multiplication sign', () => {
        expect(render('en', ['3x Platinum (US)']).map(text)).toEqual(['💿3× Platinum (US)']);
    });

    it('every locale translates the level word', () => {
        for (const lang of ['de', 'es', 'fr', 'it', 'nl']) {
            const out = text(render(lang, ['Platinum (UK)'])[0]);
            expect(out).not.toContain('Platinum');
        }
    });

    it('unparsable strings fall back to the raw text', () => {
        const out = render('de', ['Golden Earring', 'Triple Gold (UK)']);
        expect(out.map(text)).toEqual(['🥇Golden Earring', '🥇Triple Gold (UK)']);
    });

    it('unknown country text stays as is while the level is translated', () => {
        expect(text(render('de', ['Platinum (UK, 2003 duet version)'])[0])).toBe(
            '💿Platin (UK, 2003 duet version)'
        );
    });

    it('is escaped', () => {
        expect(render('de', ['<b>x</b>'])[0]).toContain('&lt;b>x');
    });
});
