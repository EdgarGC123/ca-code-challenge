// Selector coverage check (B40, DEC-060, DEC-061).
// Lists every selector in reference/theme.css that is missing from dist/main.css.
// Only selector presence is compared, not declarations. A selector is keyed by its
// @media context, so a rule moved out of the 640px block counts as missing.
// Node built-ins only, no new dependency.

import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const THEME = resolve(here, '../../reference/theme.css');
const DIST = resolve(here, '../dist/main.css');

// Selectors allowed to be missing from dist. Each entry needs a reason.
// Empty: nothing from the theme is intentionally omitted.
const INTENTIONAL_OMISSIONS = [];

function stripComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, '');
}

function normalizeSelector(sel) {
  return sel
    .replace(/\s+/g, ' ')
    .replace(/\s*([>+~,])\s*/g, '$1')
    .trim();
}

// Vite's minifier rewrites "(max-width: 640px)" as "(width<=640px)" (same query, different text),
// so both forms are mapped to the range syntax before keys are compared.
function normalizeMedia(media) {
  return media
    .replace(/\s+/g, '')
    .toLowerCase()
    .replace(/\(max-width:([\d.]+[a-z]*)\)/g, '(width<=$1)')
    .replace(/\(min-width:([\d.]+[a-z]*)\)/g, '(width>=$1)');
}

// Split a selector list on commas that are outside parentheses.
function splitSelectors(list) {
  const parts = [];
  let depth = 0;
  let current = '';
  for (const ch of list) {
    if (ch === '(') depth += 1;
    if (ch === ')') depth -= 1;
    if (ch === ',' && depth === 0) {
      parts.push(current);
      current = '';
    } else {
      current += ch;
    }
  }
  parts.push(current);
  return parts.map(normalizeSelector).filter(Boolean);
}

function keyOf(media, selector) {
  return `${media}\u0000${selector}`;
}

function displayOf(key) {
  const [media, selector] = key.split('\u0000');
  return media ? `${media} { ${selector} }` : selector;
}

// Walk the CSS with a brace stack. Rule preludes are recorded with their @media context.
// Keyframes and font-face bodies are skipped, since they hold no class selectors.
function collectSelectors(css) {
  const text = stripComments(css);
  const found = new Set();
  const stack = [];
  let buf = '';

  const mediaContext = () =>
    stack
      .filter((frame) => frame.at && frame.at.startsWith('@media'))
      .map((frame) => normalizeMedia(frame.at))
      .join(' and ');

  for (const ch of text) {
    if (ch === '{') {
      const prelude = buf.trim();
      buf = '';
      const insideSkipped = stack.some((frame) => frame.skip);
      if (prelude.startsWith('@')) {
        const skip = /^@(-[a-z]+-)?(keyframes|font-face)/i.test(prelude);
        stack.push({ at: prelude, skip: skip || insideSkipped });
      } else {
        if (!insideSkipped) {
          for (const sel of splitSelectors(prelude)) {
            found.add(keyOf(mediaContext(), sel));
          }
        }
        stack.push({ at: null, skip: insideSkipped });
      }
    } else if (ch === '}') {
      stack.pop();
      buf = '';
    } else if (ch === ';') {
      buf = '';
    } else {
      buf += ch;
    }
  }
  return found;
}

const themeKeys = collectSelectors(readFileSync(THEME, 'utf8'));
const distKeys = collectSelectors(readFileSync(DIST, 'utf8'));

if (themeKeys.size === 0) {
  console.error(`No selectors parsed from ${THEME}; refusing to report a vacuous pass.`);
  process.exitCode = 1;
} else {
  const omitted = new Map(
    INTENTIONAL_OMISSIONS.map((o) => [keyOf(normalizeMedia(o.media ?? ''), normalizeSelector(o.selector)), o.reason]),
  );
  const missing = [...themeKeys].filter((key) => !distKeys.has(key));
  const unexplained = missing.filter((key) => !omitted.has(key));
  const intentional = missing.filter((key) => omitted.has(key));
  const extra = [...distKeys].filter((key) => !themeKeys.has(key));

  console.log(`theme selectors: ${themeKeys.size}, dist selectors: ${distKeys.size}`);
  for (const key of unexplained) console.log(`MISSING  ${displayOf(key)}`);
  for (const key of intentional) console.log(`OMITTED  ${displayOf(key)}  (reason: ${omitted.get(key)})`);
  console.log(`info: ${extra.length} selector(s) in dist that are not in theme (informational)`);
  console.log(`RESULT: ${unexplained.length} selector(s) missing from dist/main.css, ${intentional.length} intentional`);

  process.exitCode = unexplained.length > 0 ? 1 : 0;
}
