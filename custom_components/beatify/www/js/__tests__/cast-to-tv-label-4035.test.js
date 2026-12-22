/**
 * #4035: the guest lobby's Cast to TV button puts its own arrow behind
 * dashboard.castToTv, so a trailing colon rendered as "Cast to TV: →".
 */
import { describe, it, expect } from 'vitest';
import { readdirSync, readFileSync } from 'node:fs';

const DIR = new URL('../../i18n/', import.meta.url);
const locales = readdirSync(DIR).filter((f) => f.endsWith('.json'));

describe('#4035 Cast to TV button label', () => {
    it.each(locales)('%s has no trailing colon', (file) => {
        const label = JSON.parse(readFileSync(new URL(file, DIR), 'utf8')).dashboard.castToTv;
        expect(label).toBeTruthy();
        expect(label).not.toMatch(/[:：]\s*$/);
    });
});
