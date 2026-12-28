import { expect, it } from 'vitest';
import { declaration, evaluate, readSource } from './helpers/js-source.js';

it('fits long TV titles and restores the normal size for the next song', () => {
    const row = {
        style: {}, classList: { contains: name => name === 'reveal-title' },
        offsetWidth: 450, clientWidth: 450, scrollHeight: 65,
        get scrollWidth() { return this.length * (parseFloat(this.style.fontSize) || 40); },
        length: 18,
    };
    const reveal = { offsetWidth: 500, querySelectorAll: () => [row] };
    const fit = evaluate(declaration(readSource('dashboard.js'), 'fitRevealText'), 'fitRevealText', {
        document: { getElementById: () => reveal },
        getComputedStyle: () => ({ fontSize: '40px' }),
    });
    fit();
    expect(row.scrollWidth).toBeLessThanOrEqual(row.clientWidth + 1);
    expect(parseFloat(row.style.fontSize)).toBeGreaterThanOrEqual(16);
    row.length = 5;
    fit();
    expect(row.style.fontSize).toBe('');
});
