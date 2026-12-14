/**
 * #3904 - the reveal auto-advance deadline is anchored to the device's own
 * clock via the server's relative `reveal_remaining_ms`, never computed from
 * the server's wall-clock `reveal_started_at` minus a possibly skewed Date.now().
 */
import { describe, it, expect, afterEach, vi } from 'vitest';

global.window = global.window || {};
await import('../utils.js');
const U = global.window.BeatifyUtils;

describe('BeatifyUtils.revealDeadline (#3904)', () => {
    afterEach(() => vi.useRealTimers());

    it('ignores a skewed device clock: uses remaining ms, not the server stamp', () => {
        vi.useFakeTimers();
        // Device clock is 20 minutes ahead of the server.
        vi.setSystemTime(new Date('2026-12-14T12:20:00Z'));
        const serverStart = Date.parse('2026-12-14T12:00:00Z');
        const data = { reveal_auto_advance: 15, reveal_started_at: serverStart, reveal_remaining_ms: 9000 };
        expect(U.revealDeadline(data)).toBe(Date.now() + 9000);
    });

    it('is stable across repaints of the same payload', () => {
        vi.useFakeTimers();
        vi.setSystemTime(1_000_000);
        const data = { reveal_auto_advance: 15, reveal_started_at: 5, reveal_remaining_ms: 9000 };
        const first = U.revealDeadline(data);
        vi.setSystemTime(1_004_000);
        expect(U.revealDeadline(data)).toBe(first);
        expect(Object.keys(data)).not.toContain('_revealDeadline');
    });

    it('falls back to the absolute stamp when the server sends no remaining time', () => {
        expect(U.revealDeadline({ reveal_auto_advance: 10, reveal_started_at: 1000 })).toBe(11000);
    });

    it('is null when nothing is counting', () => {
        expect(U.revealDeadline({ reveal_auto_advance: 0, reveal_started_at: 1000 })).toBeNull();
        expect(U.revealDeadline({ reveal_auto_advance: 10, reveal_started_at: 1000, idle_halt: true })).toBeNull();
        expect(U.revealDeadline({ reveal_auto_advance: 10 })).toBeNull();
        expect(U.revealDeadline(null)).toBeNull();
    });
});
