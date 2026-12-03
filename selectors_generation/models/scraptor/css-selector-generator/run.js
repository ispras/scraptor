import { JSDOM } from "jsdom";
import { readFileSync } from "fs";
import { createRequire } from "module";

const require = createRequire(import.meta.url);
const libCode = readFileSync(require.resolve("css-selector-generator"), "utf-8");

// In: JSON from stdin {"html": "...", "uids": [123, 456]}
// Out: JSON to stdout {"selector": "..."} or {"error": "..."}

try {
  const input = JSON.parse(readFileSync("/dev/stdin", "utf-8"));
  const { html, uids } = input;

  const dom = new JSDOM(html, { runScripts: "dangerously" });
  const { window } = dom;

  window.CSS = null;

  const scriptEl = window.document.createElement("script");
  scriptEl.textContent = libCode;
  window.document.body.appendChild(scriptEl);

  const elements = uids
    .map(uid => window.document.querySelector(`[_uid="${uid}"]`))
    .filter(el => el !== null);

  if (elements.length === 0) {
    console.log(JSON.stringify({ error: "elements not found for uids: " + JSON.stringify(uids) }));
    process.exit(0);
  }

  // Blacklist filter entire selectors by regexp
  const selector = window.CssSelectorGenerator.getCssSelector(elements, {
    selectors: ["id", "class", "tag", "attribute"],
    blacklist: [
      (input) => /\[\s*_uid\b/.test(input),
      (input) => /\[\s*[\w:-]*src\b/.test(input),
      (input) => /\[\s*[\w:-]*href\b/.test(input),
      (input) => /\[\s*title\b/.test(input),
      (input) => /\[\s*[\w:-]*(time|date)\s*=/.test(input),
      (input) => /\[\s*[\w:-]*(id)\s*=/.test(input),
    ],
    includeTag: true,
  });

  if (selector.startsWith(":root >") || selector.startsWith(":scope >")) {
    console.log(JSON.stringify({ error: "fallback selector: " + selector }));
    process.exit(0);
  }

  console.log(JSON.stringify({ selector: selector }));
} catch (e) {
  console.log(JSON.stringify({ error: String(e) }));
  process.exit(0);
}
