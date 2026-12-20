/**
 * #3990: the Amazon Music chip icon in admin.html contained `-.66.065--.93`.
 * A double minus is not a number, so the browser stopped drawing the path at
 * that point and the icon rendered truncated.
 *
 * Parses every inline SVG `d` attribute in the shipped www/*.html pages with a
 * small SVG path-data grammar check (command letters, numbers, argument
 * counts, arc flags that may be written without separators) and fails on any
 * invalid path data. No dependency.
 */
import { describe, it, expect } from 'vitest';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { WWW_DIR } from './helpers/js-source.js';

const ARGS = { m: 2, l: 2, h: 1, v: 1, c: 6, s: 4, q: 4, t: 2, a: 7, z: 0 };
const NUM = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/;

/** Returns null if valid, otherwise a description of the first problem. */
export function validatePathData(d) {
  let i = 0;
  const n = d.length;
  const skipWs = () => {
    while (i < n && /[\s,]/.test(d[i])) i++;
  };
  const readNumber = () => {
    const m = NUM.exec(d.slice(i));
    if (!m) return false;
    i += m[0].length;
    return true;
  };
  const readFlag = () => {
    if (d[i] === '0' || d[i] === '1') {
      i++;
      return true;
    }
    return false;
  };

  skipWs();
  if (i >= n) return 'empty path data';
  if (!/[Mm]/.test(d[i])) return `must start with M/m at ${i}`;

  while (i < n) {
    skipWs();
    if (i >= n) break;
    const cmd = d[i];
    const lower = cmd.toLowerCase();
    if (!(lower in ARGS)) return `unexpected "${d.slice(i, i + 12)}" at ${i}`;
    i++;
    const count = ARGS[lower];
    if (count === 0) continue;
    let sets = 0;
    for (;;) {
      skipWs();
      if (i >= n || /[a-zA-Z]/.test(d[i])) break;
      for (let k = 0; k < count; k++) {
        skipWs();
        const isFlag = lower === 'a' && (k === 3 || k === 4);
        const ok = isFlag ? readFlag() : readNumber();
        if (!ok) {
          return `bad ${isFlag ? 'flag' : 'number'} for "${cmd}" (argument ${k + 1}/${count}) near "${d.slice(Math.max(0, i - 8), i + 8)}" at ${i}`;
        }
      }
      sets++;
    }
    if (sets === 0) return `"${cmd}" has no arguments at ${i}`;
  }
  return null;
}

describe('validatePathData (self-check)', () => {
  it('accepts compact numbers and flag-packed arcs', () => {
    expect(validatePathData('M0 0l.5.5-1-1zm1 1a1 1 0 00.5.5')).toBeNull();
    expect(validatePathData('M1,2 L3-4 H5 V6 C1 2 3 4 5 6 S1 2 3 4 Z')).toBeNull();
  });
  it('rejects a double minus, wrong argument counts and junk', () => {
    expect(validatePathData('M0 0c-.66.065--.93-.77 1 1 1 1')).not.toBeNull();
    expect(validatePathData('M0 0 L1')).not.toBeNull();
    expect(validatePathData('M0 0 C1 2 3 4 5')).not.toBeNull();
    expect(validatePathData('L1 1')).not.toBeNull();
    expect(validatePathData('M0 0 x')).not.toBeNull();
  });
});

describe('inline SVG paths in shipped www/*.html pages (#3990)', () => {
  const pages = readdirSync(WWW_DIR).filter((f) => f.endsWith('.html'));

  it('finds the pages', () => {
    expect(pages).toContain('admin.html');
  });

  for (const page of pages) {
    it(`${page}: every <path d="..."> is valid`, () => {
      const html = readFileSync(join(WWW_DIR, page), 'utf8');
      const bad = [];
      let total = 0;
      for (const m of html.matchAll(/<path\b[^>]*?\sd\s*=\s*(["'])(.*?)\1/gs)) {
        total++;
        const err = validatePathData(m[2]);
        if (err) {
          const line = html.slice(0, m.index).split('\n').length;
          bad.push(`${page}:${line}: ${err}`);
        }
      }
      expect(bad, `${total} paths checked`).toEqual([]);
    });
  }
});
