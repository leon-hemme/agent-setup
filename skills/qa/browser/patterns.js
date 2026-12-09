// URL patterns from docs/QA.md ("scheme://host[:port]/path") as regular expressions:
// in the host and port "*" matches within that part only, in the path anything.
// Same rules as the qa-web-tester guard hook.
"use strict";

const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const part = (text, wildcard) => text.split("*").map(escape).join(wildcard);

function patternRegex(pattern) {
  const m = /^([a-z]+):\/\/([^/]+)(\/.*)?$/i.exec(pattern);
  if (!m) throw new Error(`not a URL pattern: ${pattern}`);
  const host = part(m[2].toLowerCase(), "[^/?#:]*");
  const path = part(m[3] || "/", ".*");
  return `^${m[1].toLowerCase()}://${host}${path}$`;
}

module.exports = { patternRegex };
