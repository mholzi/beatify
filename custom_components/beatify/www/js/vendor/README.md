# Vendored JavaScript

Third-party libraries shipped as-is. Beatify does not modify them. Dependabot
cannot see these files, so every file in this folder must be listed here
(`tests/unit/test_vendor_readme_3935.py` fails otherwise).

| File | Library | Version | Source | License |
|------|---------|---------|--------|---------|
| `confetti.browser.js` | canvas-confetti (Kiril Vatev) | 1.9.2 (built 2023-11-25, from the file header) | https://github.com/catdad/canvas-confetti | ISC, see `confetti.browser.LICENSE` |
| `no-sleep.min.js` | NoSleep.js (Rich Tibbett) | 0.12.0 (from the file header) | https://github.com/richtr/NoSleep.js | MIT (named in the file header) |
| `qrcode.min.js` | qrcodejs (davidshimjs) | unversioned: upstream has no release tags and the file carries no version header | https://github.com/davidshimjs/qrcodejs | MIT, Copyright (c) 2012 davidshimjs, see `qrcode.LICENSE` |

Other files in this folder:

- `confetti.browser.LICENSE` and `qrcode.LICENSE` are the license texts for the
  libraries above.
- `confetti.browser.js.gz`, `no-sleep.min.js.gz` and `qrcode.min.js.gz` are the
  pre-compressed copies of the matching `.js` file.

## Updating a library

Replace the file and its `.gz`, then update the row above. Do not hand-edit the
library code.

Each `.js` file starts with a preserved `/*! ... */` notice carrying its
copyright and license (`tests/unit/test_vendor_readme_3935.py` checks this).
The notice is the only addition; the library code is untouched.
