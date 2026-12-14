/**
 * #3904 — the reveal auto-advance deadline is anchored to the device's own
 * clock via the server's relative `reveal_remaining_ms`, never computed from
 * the server's wall-clock `reveal_started_at` minus a possibly skewed Date.now().
 *
 * Covers the shared helper plus the TV dashboard, admin sticky Next button and
 * round-settings countdown (the phone ring lives in
 * player-reveal-countdown.test.js).
 */
import { describe, it, expect, afterEach, vi } from 'vitest';
import { declaration, evaluate, readSource } from './helpers/js-source.js';
import { doc, el } from './helpers/mini-dom.js';

global.window = global.window || {};
await import('../utils.js');
const U = global.window.BeatifyUtils;
const { revealSecondsLeft } = await import('../round-settings.js');

describe('BeatifyUtils.revealDeadline (#3904)', () => {
    afterEach(() => vi.useRealTimers());

    it('ignores a skewed device clock: uses remaining ms, not the server stamp', () => {
        vi.useFakeTimers();
        // Device clock is 20 minutes ahead of the server.
        vi.setSystemTime(new Date('2026-12-14T12:20:00Z'));
        const serverStart = Date.parse('2026-12-14T12:00:00Z');
        const data = {
            reveal_auto_advance: 15,
            reveal_started_at: serverStart,
            reveal_remaining_ms: 9000,
        };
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
        expect(Object.getOwnPropertyDescriptor(data, '_revealDeadline').enumerable).toBe(false);
    });

    it('keeps reveal_remaining_ms = 0 instead of falling back to the server stamp', () => {
        vi.useFakeTimers();
        vi.setSystemTime(new Date('2026-12-14T12:20:00Z'));
        const serverStart = Date.parse('2026-12-14T12:00:00Z');
        const data = {
            reveal_auto_advance: 15,
            reveal_started_at: serverStart,
            reveal_remaining_ms: 0,
        };
        expect(U.revealDeadline(data)).toBe(Date.now());
    });

    it('recomputes safely for a frozen payload without throwing', () => {
        vi.useFakeTimers();
        vi.setSystemTime(2_000_000);
        const data = Object.freeze({
            reveal_auto_advance: 15,
            reveal_started_at: 5,
            reveal_remaining_ms: 9000,
        });
        expect(U.revealDeadline(data)).toBe(2_009_000);
        vi.setSystemTime(2_004_000);
        expect(U.revealDeadline(data)).toBe(2_013_000);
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

describe('#3904 round-settings countdown follows server remaining time', () => {
    afterEach(() => {
        vi.useRealTimers();
    });

    it('does not jump or end early with a skewed device clock, and still ticks down', () => {
        vi.useFakeTimers();
        vi.setSystemTime(new Date('2026-12-14T12:20:00Z'));
        const data = {
            reveal_auto_advance: 10,
            reveal_started_at: Date.parse('2026-12-14T12:00:00Z'),
            reveal_remaining_ms: 8000,
            idle_halt: false,
        };
        expect(revealSecondsLeft(data)).toBe(8);
        vi.advanceTimersByTime(3000);
        expect(revealSecondsLeft(data)).toBe(5);
    });
});

// ---------------------------------------------------------------------------
// TV dashboard — an IIFE with no exports, so the shipped declarations are cut
// out and run (the #2701 approach).
// ---------------------------------------------------------------------------

const DASHBOARD = readSource('dashboard.js');

function runTvCountdown(data) {
    const fg = el(null);
    const label = el(null);
    const chip = el('reveal-countdown', {
        children: { '.chip-countdown-fg': fg, '.chip-countdown-label': label },
    });
    const num = el('reveal-countdown-num');
    const document_ = doc({ 'reveal-countdown': chip, 'reveal-countdown-num': num });
    evaluate(
        [
            declaration(DASHBOARD, 'setRevealWaiting', 'dashboard.js'),
            declaration(DASHBOARD, 'updateRevealCountdown', 'dashboard.js'),
        ],
        'updateRevealCountdown',
        {
            document: document_,
            utils: U,
            _countdownTick: null,
            REVEAL_WAIT_GLYPH: '…',
            setInterval,
            clearInterval,
        },
    )(data);
    return { chip, num };
}

describe('#3904 TV ring ignores a skewed device clock', () => {
    afterEach(() => {
        vi.clearAllTimers();
        vi.useRealTimers();
    });

    it('starts from the server remaining time and counts down normally', () => {
        vi.useFakeTimers();
        vi.setSystemTime(new Date('2026-12-14T12:20:00Z'));
        const parts = runTvCountdown({
            reveal_auto_advance: 10,
            reveal_started_at: Date.parse('2026-12-14T12:00:00Z'),
            reveal_remaining_ms: 8000,
            idle_halt: false,
        });
        expect(parts.chip.classList.contains('is-waiting')).toBe(false);
        expect(Number(parts.num.textContent)).toBe(8);
        vi.advanceTimersByTime(2000);
        expect(Number(parts.num.textContent)).toBe(6);
    });
});

// ---------------------------------------------------------------------------
// Admin sticky Next button — same extraction approach.
// ---------------------------------------------------------------------------

const ADMIN = readSource('admin.js');

describe('#3904 admin Next-button countdown ignores a skewed device clock', () => {
    afterEach(() => {
        vi.clearAllTimers();
        vi.useRealTimers();
    });

    it('shows the server remaining seconds rather than the device-clock difference', () => {
        vi.useFakeTimers();
        vi.setSystemTime(new Date('2026-12-14T12:20:00Z'));
        const iconEl = el(null);
        iconEl.textContent = '⏭';
        const document_ = doc({ '#admin-skip-round .control-icon': iconEl });
        const update = evaluate(
            [
                declaration(ADMIN, '_stopRevealAdvanceCountdown', 'admin.js'),
                declaration(ADMIN, '_updateRevealAdvanceCountdown', 'admin.js'),
            ],
            '_updateRevealAdvanceCountdown',
            {
                document: document_,
                utils: U,
                revealAdvanceInterval: null,
                revealAdvanceOrigIcon: null,
                setInterval,
                clearInterval,
            },
        );
        update({
            reveal_auto_advance: 10,
            reveal_started_at: Date.parse('2026-12-14T12:00:00Z'),
            reveal_remaining_ms: 8000,
            idle_halt: false,
        });
        expect(iconEl.textContent).toBe('8');
        vi.advanceTimersByTime(3000);
        expect(iconEl.textContent).toBe('5');
    });
});
