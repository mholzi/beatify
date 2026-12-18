/**
 * #3949 - a TV whose browser speaks English showed English idle texts in a
 * German household, because dashboard init() asked BeatifyI18n.init() with no
 * language and so always used the browser's. The page now carries the
 * household's language (server-written <html lang>: active game language, else
 * Home Assistant's) and only falls back to the browser without one.
 */
import { describe, it, expect } from 'vitest';
import { readSource, declaration, block, evaluate } from './helpers/js-source.js';

const SRC = readSource('dashboard.js');
const SUPPORTED = ['en', 'de', 'es', 'fr', 'it', 'nl'];

const I18N = {
    normalizeLanguage(tag) {
        if (!tag || typeof tag !== 'string') return null;
        const base = tag.toLowerCase().trim().split('-')[0].split('_')[0];
        return SUPPORTED.includes(base) ? base : null;
    },
};

function known(htmlLang) {
    const document = { documentElement: { lang: htmlLang } };
    return evaluate([declaration(SRC, '_knownLanguage', 'dashboard.js')], '_knownLanguage()', {
        document,
        BeatifyI18n: I18N,
    });
}

/** Run the real init() and report which language it handed to BeatifyI18n.init. */
async function initLanguage({ htmlLang, browser }) {
    const calls = [];
    const BeatifyI18n = {
        ...I18N,
        // Mirrors i18n.js init(): the explicit code wins, the browser is the fallback.
        init: async (lang) => { calls.push(lang || browser); },
        initPageTranslations() {},
    };
    const utils = { waitForI18n: async () => true };
    const document = { documentElement: { lang: htmlLang } };
    const body = [
        declaration(SRC, '_knownLanguage', 'dashboard.js'),
        block(SRC, 'async function init() {', 'dashboard.js')
            .replace(/_initWakeBanner\(\);[^\n]*/, '')
            .replace(/_initSoundGate\(\);[^\n]*/, '')
            .replace(/var locked = await requestWakeLock\(\);[\s\S]*?_showWakeBanner\(\);/, ''),
    ];
    await evaluate(body, 'init()', {
        document, BeatifyI18n, utils,
        debug() {}, connectWebSocket() {}, console,
    });
    return calls[0];
}

describe('#3949 dashboard language', () => {
    it('uses the page (game / household) language for a supported tag', () => {
        expect(known('de')).toBe('de');
        expect(known('nl-BE')).toBe('nl');
    });

    it('has no known language for an empty or unsupported tag', () => {
        expect(known('')).toBeUndefined();
        expect(known('pt')).toBeUndefined();
    });

    it('a German household beats an English TV browser', async () => {
        expect(await initLanguage({ htmlLang: 'de', browser: 'en' })).toBe('de');
    });

    it('without a known language the browser language is the fallback', async () => {
        expect(await initLanguage({ htmlLang: '', browser: 'fr' })).toBe('fr');
    });
});
