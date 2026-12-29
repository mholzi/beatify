/**
 * #4207 — the party-lights picker said "1 lights selected". Both labels the
 * module composes (picker count and section summary) need a singular form.
 */
import { describe, it, expect, afterEach, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const locale = (code) =>
    JSON.parse(readFileSync(join(HERE, '..', '..', 'i18n', `${code}.json`), 'utf8'));

const EXPECTED = {
    en: ['1 light selected', '1 light', '2 lights selected', '2 lights'],
    de: ['1 Lampe ausgewählt', '1 Lampe', '2 Lampen ausgewählt', '2 Lampen'],
    nl: ['1 lamp geselecteerd', '1 lamp', '2 lampen geselecteerd', '2 lampen'],
    fr: ['1 lumière sélectionnée', '1 lumière', '2 lumières sélectionnées', '2 lumières'],
    es: ['1 luz seleccionada', '1 luz', '2 luces seleccionadas', '2 luces'],
    it: ['1 luce selezionata', '1 luce', '2 luci selezionate', '2 luci'],
};

/** Paint the labels for `count` saved lights and return [picker, summary]. */
async function paint(code, count) {
    const strings = locale(code);
    const elements = {
        'lights-selected-count': { textContent: '' },
        'party-lights-summary': { textContent: '' },
    };
    const lights = Array.from({ length: count }, (_, i) => `light.l${i}`);
    vi.stubGlobal('window', {
        BeatifyI18n: {
            t: (key, params) => {
                const value = key.split('.').reduce((o, k) => o?.[k], strings);
                if (value === undefined) return key;
                return value.replace('{n}', params?.n);
            },
        },
    });
    vi.stubGlobal('document', {
        getElementById: (id) => elements[id] || null,
        querySelectorAll: () => [],
    });
    vi.stubGlobal('localStorage', {
        getItem: () => JSON.stringify({ lights, enabled: true }),
        setItem: () => {},
    });
    vi.stubGlobal('BeatifyAuth', { fetch: () => new Promise(() => {}) });
    vi.resetModules();
    const mod = await import('../party-lights.js');
    mod.initPartyLights();
    mod.refreshPartyLightsLabels();
    return [elements['lights-selected-count'].textContent, elements['party-lights-summary'].textContent];
}

afterEach(() => vi.unstubAllGlobals());

describe('#4207 party-lights count labels', () => {
    for (const [code, [oneSelected, one, twoSelected, two]] of Object.entries(EXPECTED)) {
        it(`${code}: singular for one light, plural for two`, async () => {
            expect(await paint(code, 1)).toEqual([oneSelected, one]);
            expect(await paint(code, 2)).toEqual([twoSelected, two]);
        });
    }
});
