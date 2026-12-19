/**
 * #3948 localized certifications in the reveal; #3982 sent the data and
 * replaced the badge renderer with a row of at most three fact pills.
 *
 * The server sends `song.facts` ({ chart, cert, awards }, language-neutral);
 * the phone words it in the game language and keeps malformed data out of the
 * DOM. This suite runs the shipped renderer against the six locale files.
 */
import { describe, it, expect } from 'vitest';
import { readSource, declaration, evaluate, locale } from './helpers/js-source.js';

const SRC = readSource('player-reveal.js');
const UTILS_SRC = readSource('player-utils.js');
const LABEL = 'player-reveal.js';
const LANGS = ['de', 'en', 'es', 'fr', 'it', 'nl'];

function flat(obj, prefix = '') {
    const out = {};
    for (const [k, v] of Object.entries(obj)) {
        const key = prefix ? `${prefix}.${k}` : k;
        if (v && typeof v === 'object' && !Array.isArray(v)) Object.assign(out, flat(v, key));
        else out[key] = v;
    }
    return out;
}

/** Render the pills the way the browser would, in the given locale. */
function pills(lang, facts) {
    const dict = flat(locale(lang));
    const utils = {
        t: (key, p) => {
            let v = key in dict ? dict[key] : typeof p === 'string' ? p : key;
            if (p && typeof p === 'object') {
                for (const [name, val] of Object.entries(p)) v = v.replace(new RegExp(`\\{${name}\\}`, 'g'), val);
            }
            return v;
        },
    };
    const snippets = [
        declaration(UTILS_SRC, 'escapeHtml', 'player-utils.js'),
        declaration(SRC, '_tOr', LABEL),
        declaration(SRC, 'FACT_CERT_KEYS', LABEL),
        declaration(SRC, 'FACT_CERT_FALLBACK', LABEL),
        declaration(SRC, '_factInt', LABEL),
        declaration(SRC, '_factCountry', LABEL),
        declaration(SRC, '_factPill', LABEL),
        declaration(SRC, 'buildFactPills', LABEL),
    ];
    return evaluate(snippets, 'buildFactPills(facts)', { utils, facts });
}

/** Render into a stub #song-facts element, like renderSongFacts does. */
function renderInto(facts) {
    const el = { innerHTML: 'stale' };
    const snippets = [
        declaration(UTILS_SRC, 'escapeHtml', 'player-utils.js'),
        declaration(SRC, '_tOr', LABEL),
        declaration(SRC, 'FACT_CERT_KEYS', LABEL),
        declaration(SRC, 'FACT_CERT_FALLBACK', LABEL),
        declaration(SRC, '_factInt', LABEL),
        declaration(SRC, '_factCountry', LABEL),
        declaration(SRC, '_factPill', LABEL),
        declaration(SRC, 'buildFactPills', LABEL),
        declaration(SRC, 'renderSongFacts', LABEL),
    ];
    const dict = flat(locale('de'));
    const utils = { t: (key, p) => (key in dict ? dict[key] : key) };
    const document = { getElementById: (id) => (id === 'song-facts' ? el : null) };
    evaluate(snippets, 'renderSongFacts({ facts: facts })', { utils, document, facts });
    return el.innerHTML;
}

const text = (html) => html.replace(/<[^>]+>/g, '');
const texts = (list) => list.map(text);

const FULL = {
    chart: { pos: 1, countries: ['DE', 'AT', 'CH'] },
    cert: { level: 'diamond', country: 'DE' },
    awards: 4,
};

describe('#3982 fact pills: how many', () => {
    it('shows no pill without facts', () => {
        expect(pills('de', undefined)).toEqual([]);
        expect(pills('de', null)).toEqual([]);
        expect(pills('de', {})).toEqual([]);
    });

    it('shows one pill per fact, in the order chart, certification, awards', () => {
        expect(texts(pills('de', { chart: { pos: 1, countries: ['US'] } }))).toEqual(['Nr. 1 USA']);
        expect(texts(pills('de', { cert: { level: 'gold', country: 'UK' } }))).toEqual(['Gold UK']);
        expect(texts(pills('de', { awards: 2 }))).toEqual(['2 Preise']);
        expect(texts(pills('de', { chart: { pos: 3, countries: ['UK'] }, awards: 1 }))).toEqual([
            'Nr. 3 UK',
            '1 Preis',
        ]);
        expect(texts(pills('de', FULL))).toEqual(['Nr. 1 3 Länder', 'Diamant DE', '4 Preise']);
    });

    it('an empty row leaves the container empty, with no gap left behind', () => {
        expect(renderInto({})).toBe('');
        expect(renderInto(undefined)).toBe('');
        expect(renderInto(FULL).match(/class="song-fact"/g)).toHaveLength(3);
    });
});

describe('#3982 wording', () => {
    it('chart: one country by name, several by number', () => {
        expect(texts(pills('de', { chart: { pos: 1, countries: ['US'] } }))).toEqual(['Nr. 1 USA']);
        expect(texts(pills('de', { chart: { pos: 2, countries: ['US', 'UK'] } }))).toEqual(['Nr. 2 2 Länder']);
        expect(texts(pills('en', { chart: { pos: 1, countries: ['US', 'UK', 'DE'] } }))).toEqual(['No. 1 3 countries']);
        expect(texts(pills('de', { chart: { pos: 1, countries: ['ESC'] } }))).toEqual(['Nr. 1 Eurovision']);
        expect(texts(pills('de', { chart: { pos: 5 } }))).toEqual(['Nr. 5']);
    });

    it('certification: level, multiplier and country, translated', () => {
        const cert = { level: 'platinum', count: 4, country: 'US' };
        expect(texts(pills('de', { cert }))).toEqual(['4\u00d7 Platin USA']);
        expect(texts(pills('en', { cert }))).toEqual(['4\u00d7 Platinum USA']);
        expect(texts(pills('fr', { cert }))).toEqual(['4\u00d7 Platine USA']);
        expect(texts(pills('de', { cert: { level: 'platinum' } }))).toEqual(['Platin']);
        expect(texts(pills('de', { cert: { level: 'multiplatinum', country: 'IT' } }))).toEqual(['Multi-Platin IT']);
        expect(texts(pills('de', { cert: { level: 'silver', country: 'UK' } }))).toEqual(['Silber UK']);
    });

    it('awards: singular for one, plural otherwise, in every language', () => {
        const one = { de: '1 Preis', en: '1 award', es: '1 premio', fr: '1 r\u00e9compense', it: '1 premio', nl: '1 prijs' };
        const many = {
            de: '4 Preise',
            en: '4 awards',
            es: '4 premios',
            fr: '4 r\u00e9compenses',
            it: '4 premi',
            nl: '4 prijzen',
        };
        for (const lang of LANGS) {
            expect(texts(pills(lang, { awards: 1 }))).toEqual([one[lang]]);
            expect(texts(pills(lang, { awards: 4 }))).toEqual([many[lang]]);
        }
    });

    it('every language words every pill without a raw key or placeholder', () => {
        const levels = ['diamond', 'multiplatinum', 'platinum', 'gold', 'silver'];
        for (const lang of LANGS) {
            const all = [];
            for (const level of levels) {
                all.push(...pills(lang, { cert: { level, count: 3, country: 'US' } }));
            }
            all.push(...pills(lang, FULL), ...pills(lang, { chart: { pos: 12, countries: ['ESC'] }, awards: 1 }));
            for (const html of all) {
                const t = text(html);
                expect(t).not.toMatch(/\{|\}|reveal\.|undefined|NaN|null/);
                expect(t.trim().length).toBeGreaterThan(0);
            }
        }
    });

    it('the pill number is bold, the rest plain', () => {
        expect(pills('de', { awards: 4 })[0]).toBe('<span class="song-fact"><b>4</b> Preise</span>');
        expect(pills('de', { chart: { pos: 1, countries: ['US'] } })[0]).toBe(
            '<span class="song-fact"><b>Nr. 1</b> USA</span>'
        );
    });
});

describe('#3982 untrusted and malformed data', () => {
    it('is escaped', () => {
        const html = pills('de', {
            chart: { pos: 1, countries: ['<img src=x onerror=alert(1)>'] },
            cert: { level: 'gold', country: '<script>x</script>' },
        }).join('');
        expect(html).not.toMatch(/<(img|script)/i);
    });

    it('unknown levels and country strings never reach the screen', () => {
        expect(pills('de', { cert: { level: '<b>x</b>', country: 'US' } })).toEqual([]);
        expect(pills('de', { cert: { level: '__proto__' } })).toEqual([]);
        expect(pills('de', { cert: { level: 'gold', country: 'Germany' } }).map(text)).toEqual(['Gold']);
        expect(pills('de', { chart: { pos: 1, countries: ['<b>'] } }).map(text)).toEqual(['Nr. 1']);
    });

    it('wrong types leave the pill out and do not throw', () => {
        const bad = [
            'text',
            42,
            true,
            [],
            { chart: 'x', cert: 'y', awards: 'z' },
            { chart: null, cert: null, awards: null },
            { chart: { pos: '1' }, awards: '4' },
            { chart: { pos: 0 }, awards: 0 },
            { chart: { pos: -3, countries: 'US' }, awards: -1 },
            { chart: { pos: 1.5 }, awards: 2.5 },
            { chart: { pos: NaN }, awards: Infinity },
            { chart: { pos: 1, countries: [null, 5, {}, ''] }, cert: { level: 'gold', count: 'x', country: 7 } },
        ];
        for (const facts of bad) {
            const out = pills('de', facts).map(text);
            for (const t of out) expect(t).not.toMatch(/undefined|NaN|null|\[object/);
        }
        expect(pills('de', { chart: { pos: '1' }, awards: '4' })).toEqual([]);
        expect(pills('de', { chart: { pos: 0 }, awards: 0 })).toEqual([]);
        expect(texts(pills('de', { chart: { pos: 1, countries: [null, 5, {}, ''] }, cert: { level: 'gold', count: 'x', country: 7 } }))).toEqual(['Nr. 1', 'Gold']);
    });

    it('a count of one is not shown as a multiplier', () => {
        expect(texts(pills('de', { cert: { level: 'platinum', count: 1, country: 'US' } }))).toEqual(['Platin USA']);
    });
});

describe('#3982 the old badge renderer is gone', () => {
    it('player-reveal.js no longer carries it', () => {
        for (const name of ['renderRichSongInfo', 'renderCertificationBadges', 'renderChartBadges', 'renderAwardBadges', 'localizeCertification']) {
            expect(SRC).not.toContain(name);
        }
    });

    it('the locale files carry the new keys and none of the retired ones', () => {
        const retired = [
            'certCountryGermany', 'certCountryFrance', 'certCountryAustralia', 'certCountryCanada',
            'certCountryItaly', 'certCountryWorldwide', 'chartBillboard', 'chartGerman', 'chartUK',
            'chartAustria', 'chartSwitzerland', 'chartItaly', 'chartFrance', 'chartSpain', 'weeksShort',
        ];
        for (const lang of LANGS) {
            const reveal = locale(lang).reveal;
            for (const k of ['factChartPos', 'factChartCountries', 'factAwardOne', 'factAwardMany']) {
                expect(typeof reveal[k]).toBe('string');
            }
            expect(reveal.factChartPos).toContain('{pos}');
            expect(reveal.factChartCountries).toContain('{count}');
            for (const k of retired) expect(reveal).not.toHaveProperty(k);
        }
    });
});
