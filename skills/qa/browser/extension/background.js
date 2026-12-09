// Rules from config.json, written at container start by qa-browser-setup:
// - pages: regular expressions; page loads (main frame) outside them are blocked,
//   resources inside a page are not.
// - auth: basic auth credentials, answered only for that one host, once per request.
const config = fetch(chrome.runtime.getURL("config.json"))
  .then((r) => r.json())
  .catch(() => ({}));

config.then(async (c) => {
  const old = await chrome.declarativeNetRequest.getDynamicRules();
  const rules = [];
  if (Array.isArray(c.pages) && c.pages.length) {
    rules.push({
      id: 1,
      priority: 1,
      action: { type: "block" },
      condition: { regexFilter: "^", resourceTypes: ["main_frame"] },
    });
    c.pages.forEach((regex, i) =>
      rules.push({
        id: i + 2,
        priority: 2,
        action: { type: "allow" },
        condition: { regexFilter: regex, resourceTypes: ["main_frame"] },
      }),
    );
  }
  await chrome.declarativeNetRequest.updateDynamicRules({
    removeRuleIds: old.map((r) => r.id),
    addRules: rules,
  });
});

const answered = new Set();
chrome.webRequest.onAuthRequired.addListener(
  (details, callback) => {
    config.then((c) => {
      const a = c.auth;
      const host = new URL(details.url).host;
      if (!a || details.isProxy || host !== a.host || answered.has(details.requestId)) {
        callback({});
        return;
      }
      answered.add(details.requestId);
      callback({ authCredentials: { username: a.user, password: a.pass } });
    });
  },
  { urls: ["<all_urls>"] },
  ["asyncBlocking"],
);
