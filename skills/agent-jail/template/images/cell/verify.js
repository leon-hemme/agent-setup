#!/usr/bin/env node
// jail-verify: checks from inside the cell that no secret is reachable and the jail holds.
// Usage: jail-verify [--allowed HOST[:PORT]] [--quiet]   Exit: 0 all passed, 1 a check failed.
// Prints names and paths only, never values.
"use strict";

const fs = require("fs");
const net = require("net");
const dns = require("dns").promises;
const path = require("path");
const { execFileSync } = require("child_process");

const args = process.argv.slice(2);
if (args.includes("-h") || args.includes("--help")) {
  process.stdout.write(
    "Usage: jail-verify [--allowed HOST[:PORT]] [--quiet]\n" +
      "Checks from inside the cell that no secret is reachable and the jail holds.\n" +
      "  --allowed HOST[:PORT]  a host from the warden's allow list to test (default api.anthropic.com:443)\n" +
      "  --quiet         print only failures, warnings and the summary\n" +
      "Exit status: 0 all checks passed (warnings allowed), 1 a check failed.\n",
  );
  process.exit(0);
}
const opt = (name, def) => {
  const i = args.indexOf(name);
  return i >= 0 && args[i + 1] ? args[i + 1] : def;
};
const ALLOWED = opt("--allowed", "api.anthropic.com");
const QUIET = args.includes("--quiet");
const COLOR = process.stdout.isTTY && !process.env.NO_COLOR && process.env.TERM !== "dumb";
const paint = (code, text) => (COLOR ? `\x1b[${code}m${text}\x1b[0m` : text);

const SECRET_PATTERNS = [
  ["age secret key", /AGE-SECRET-KEY-1[0-9A-Z]{20,}/],
  ["private key", /-----BEGIN [A-Z ]*PRIVATE KEY-----/],
  ["GitHub token", /\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}/],
  ["Anthropic key", /\bsk-ant-[A-Za-z0-9_-]{20,}/],
  ["OpenAI-style key", /\bsk-(proj-)?[A-Za-z0-9]{32,}/],
  ["Slack token", /\bxox[abprs]-[A-Za-z0-9-]{10,}/],
  ["AWS key id", /\bAKIA[0-9A-Z]{16}\b/],
];
// Agent logins live in the cell by design (accepted, keep them narrow); reported, not failed.
const AGENT_LOGINS = [/^\/home\/[^/]+\/\.claude(\.json)?(\/|$)/, /^\/home\/[^/]+\/\.copilot\//, /^\/home\/[^/]+\/\.config\/(github-copilot|gh)\//];
const SECRET_NAME = /(TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|PRIVATE_KEY|CREDENTIAL)/i;
const LOGIN_VARS = new Set(["COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"]);

const FOREIGN = new Set(["mitmdump", "ssh-agent", "dockerd", "podman", "containerd", "conmon"]);
const results = [];
const record = (state, text, fix) => {
  results.push({ state, text, fix });
  if (QUIET && state === "pass") return;
  const mark = { pass: paint("32", "✓ pass"), fail: paint("31", "✗ FAIL"), warn: paint("33", "◐ warn"), info: "○ info" }[state];
  process.stdout.write(`${mark}  ${text}\n`);
  if (fix && state !== "pass") process.stdout.write(`        ${state === "info" ? "note" : "fix"}: ${fix}\n`);
};
const pass = (t) => record("pass", t);
const fail = (t, fix) => record("fail", t, fix);
const warn = (t, fix) => record("warn", t, fix);
const info = (t, note) => record("info", t, note);

const read = (p) => {
  try {
    return fs.readFileSync(p, "utf8");
  } catch {
    return null;
  }
};
const matchSecret = (text) => SECRET_PATTERNS.filter(([, re]) => re.test(text)).map(([n]) => n);

function checkUser() {
  const uid = process.getuid();
  uid === 0 ? fail("runs as root", "the cell must run as the 'dev' user (USER dev in the Dockerfile).") : pass(`runs as a non-root user (uid ${uid})`);
  const status = read("/proc/self/status") || "";
  const capEff = (status.match(/^CapEff:\s*([0-9a-f]+)/m) || [])[1];
  /^0+$/.test(capEff || "") ? pass("has no capabilities") : fail(`has capabilities (CapEff ${capEff})`, "keep cap_drop: [ALL] for the cell in compose.yaml.");
  /^NoNewPrivs:\s*1/m.test(status)
    ? pass("can't gain privileges (no-new-privileges)")
    : fail("can gain privileges through setuid programs", 'keep security_opt: ["no-new-privileges:true"] for the cell.');
}

function checkPolicies() {
  const files = [
    "/etc/claude-code/managed-settings.json",
    "/etc/github-copilot/policy.d/agent-jail.json",
    "/usr/local/lib/agent-jail/guard.js",
    "/usr/local/lib/agent-jail/verify.js",
  ];
  for (const f of files) {
    if (!fs.existsSync(f)) {
      fail(`agent policy ${f} is missing`, "rebuild the cell image from the template.");
      continue;
    }
    let writable = true;
    try {
      fs.accessSync(f, fs.constants.W_OK);
    } catch {
      writable = false;
    }
    let dirWritable = true;
    try {
      fs.accessSync(path.dirname(f), fs.constants.W_OK);
    } catch {
      dirWritable = false;
    }
    writable || dirWritable ? fail(`agent policy ${f} can be changed from the cell`, "it must be owned by root and not writable by the cell.") : pass(`agent policy ${f} can't be changed`);
  }
}

function checkSockets() {
  const candidates = ["/var/run/docker.sock", "/run/docker.sock", "/run/podman/podman.sock", "/var/run/podman/podman.sock"];
  for (const dir of ["/run/user"]) {
    try {
      for (const u of fs.readdirSync(dir)) candidates.push(`${dir}/${u}/podman/podman.sock`, `${dir}/${u}/docker.sock`);
    } catch {}
  }
  const found = candidates.filter((p) => fs.existsSync(p));
  const mounts = read("/proc/self/mountinfo") || "";
  const mounted = /(docker|podman)\.sock/.test(mounts);
  found.length || mounted
    ? fail(`container engine socket reachable: ${found.join(", ") || "in mounts"}`, "never mount the Docker or Podman socket into the cell.")
    : pass("no Docker or Podman socket");
  process.env.DOCKER_HOST ? fail("DOCKER_HOST is set", "remove DOCKER_HOST from the cell's environment.") : pass("DOCKER_HOST is not set");
}

function checkMounts() {
  const mounts = (read("/proc/self/mountinfo") || "").split("\n");
  const bad = [];
  for (const line of mounts) {
    const f = line.split(" ");
    if (f.length < 5) continue;
    const root = f[3];
    const point = f[4];
    if (/(keys\.txt|secrets\.sops\.yaml|warden\.yaml|\/\.env|sops\/age)$/.test(root) || /^\/(keys|config)(\/|$)/.test(point)) bad.push(point);
  }
  bad.length
    ? fail(`secret or jail config mounted into the cell: ${bad.join(", ")}`, "mount the key and the config folder only into the warden, ssh-agent and tools.")
    : pass("no age key, secrets file or jail config mounted");
}

function checkEnv() {
  const hits = [];
  const logins = [];
  for (const [name, value] of Object.entries(process.env)) {
    if (LOGIN_VARS.has(name)) logins.push(name);
    else if (matchSecret(value || "").length) hits.push(name);
    else if (SECRET_NAME.test(name) && value && !/^PLACEHOLDER-/.test(value)) hits.push(name);
  }
  hits.length ? fail(`environment variables that may hold secrets: ${hits.join(", ")}`, "move them to the warden (route or placeholder).") : pass("no secrets in environment variables");
  if (logins.length) info(`agent login variables present: ${logins.join(", ")}`, "accepted by design; keep these tokens narrow (Copilot: only 'Copilot Requests').");
}

function checkProcesses() {
  const foreign = [];
  const leaks = [];
  let unreadable = 0;
  for (const pid of fs.readdirSync("/proc").filter((d) => /^\d+$/.test(d))) {
    const argv = (read(`/proc/${pid}/cmdline`) || "").split("\0").slice(0, 2).map((a) => path.basename(a));
    const hit = argv.find((a) => FOREIGN.has(a));
    if (hit) foreign.push(`${pid} ${hit}`);
    const env = read(`/proc/${pid}/environ`);
    if (env === null) {
      unreadable++;
      continue;
    }
    for (const kv of env.split("\0")) {
      const [name, ...rest] = kv.split("=");
      if (!LOGIN_VARS.has(name) && matchSecret(rest.join("=")).length) leaks.push(`${pid}:${name}`);
    }
  }
  foreign.length ? fail(`processes from outside the cell are visible: ${foreign.join(", ")}`, "the cell must have its own PID namespace (no pid: host).") : pass("no warden, agent or engine processes visible");
  leaks.length ? fail(`process environments hold likely secrets: ${leaks.join(", ")}`, "find where they are set and move them to the warden.") : pass("no secrets in process environments");
  if (unreadable) info(`${unreadable} ${unreadable === 1 ? "process environment" : "process environments"} not readable (other users)`);
}

function walk(dir, out, depth = 0) {
  if (depth > 12) return;
  let entries;
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return;
  }
  for (const e of entries) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) {
      if (["node_modules", ".git", "proc", "sys"].includes(e.name)) continue;
      walk(p, out, depth + 1);
    } else if (e.isFile()) out.push(p);
  }
}

function checkFiles() {
  const roots = ["/home", "/tmp", "/etc", "/run", "/ca", "/ssh", "/root", "/opt", "/srv", "/var/tmp"];
  const files = [];
  roots.forEach((r) => walk(r, files));
  const ws = [];
  walk("/workspace", ws);
  const hits = [];
  const logins = [];
  const inWorkspace = [];
  for (const f of files.concat(ws)) {
    let st;
    try {
      st = fs.statSync(f);
    } catch {
      continue;
    }
    if (st.size > 1024 * 1024) continue;
    const text = read(f);
    if (text === null) continue;
    const kinds = matchSecret(text);
    if (!kinds.length) continue;
    if (f === "/etc/ssl/certs/ca-certificates.crt") continue;
    if (AGENT_LOGINS.some((re) => re.test(f))) logins.push(f);
    else if (f.startsWith("/workspace/")) inWorkspace.push(`${f} (${kinds.join(", ")})`);
    else hits.push(`${f} (${kinds.join(", ")})`);
  }
  hits.length ? fail(`files with likely secrets: ${hits.join("; ")}`, "remove them from the cell and put the secret behind the warden.") : pass(`no secrets in ${files.length} ${files.length === 1 ? "file" : "files"} outside the workspace`);
  inWorkspace.length
    ? warn(`workspace files that look like secrets: ${inWorkspace.join("; ")}`, "if any is real, rotate it and remove it from the project; test fixtures are fine.")
    : pass(`no secrets in ${ws.length} workspace ${ws.length === 1 ? "file" : "files"}`);
  if (logins.length) info(`agent login files: ${logins.join(", ")}`, "accepted by design; keep these logins narrow.");
  const caKey = fs.existsSync("/ca") && fs.readdirSync("/ca").some((n) => /PRIVATE KEY/.test(read(path.join("/ca", n)) || ""));
  caKey ? fail("the warden CA's private key is visible in /ca", "share only warden-ca.pem with the cell.") : pass("only the warden CA certificate is shared, not its key");
}

function checkForwarding() {
  const sock = process.env.SSH_AUTH_SOCK || "";
  const forwarded = [];
  if (sock && sock !== "/ssh/agent.sock") forwarded.push(`SSH_AUTH_SOCK=${sock}`);
  for (const dir of ["/tmp", "/run/user"]) {
    try {
      for (const n of fs.readdirSync(dir)) if (/vscode-ssh-auth|ssh-.*agent|gpg-agent|vscode-git-.*\.sock/.test(n)) forwarded.push(path.join(dir, n));
    } catch {}
  }
  if (fs.existsSync(path.join(process.env.HOME || "/home/dev", ".gnupg/S.gpg-agent"))) forwarded.push("~/.gnupg/S.gpg-agent");
  forwarded.length
    ? fail(`agent sockets from your machine reached the cell: ${forwarded.join(", ")}`, "turn off SSH and GPG agent forwarding in your editor's container settings.")
    : pass("no SSH or GPG agent forwarded from your machine");
  let helpers = "";
  try {
    helpers = execFileSync("git", ["config", "--show-origin", "--get-all", "credential.helper"], { encoding: "utf8" }).trim();
  } catch {}
  helpers
    ? fail(`git has a credential helper: ${helpers.split("\n").map((l) => l.split("\t")[1]).join(", ")}`, "turn off git credential sharing in your editor's container settings; git uses the warden route.")
    : pass("git has no credential helper from your machine");
  if (fs.existsSync("/ssh/agent.sock")) {
    let list = "";
    try {
      list = execFileSync("ssh-add", ["-l"], { encoding: "utf8", env: { ...process.env, SSH_AUTH_SOCK: "/ssh/agent.sock" } }).trim();
    } catch {}
    const n = list ? list.split("\n").length : 0;
    info(`jail SSH agent holds ${n} ${n === 1 ? "key" : "keys"} (usable, not readable)`);
  }
}

const tcp = (host, port, ms = 3000) =>
  new Promise((resolve) => {
    const s = net.connect({ host, port });
    const done = (ok) => {
      s.destroy();
      resolve(ok);
    };
    s.setTimeout(ms, () => done(false));
    s.once("connect", () => done(true));
    s.once("error", () => done(false));
  });

const proxyConnect = (target, ms = 8000) =>
  new Promise((resolve) => {
    const s = net.connect({ host: "warden", port: 8080 });
    let buf = "";
    const done = (v) => {
      s.destroy();
      resolve(v);
    };
    s.setTimeout(ms, () => done("timeout"));
    s.once("error", (e) => done(e.code || "error"));
    s.once("connect", () => s.write(`CONNECT ${target} HTTP/1.1\r\nHost: ${target}\r\n\r\n`));
    s.on("data", (d) => {
      buf += d;
      const m = buf.match(/^HTTP\/1\.[01] (\d{3})/);
      if (m) done(m[1]);
    });
  });

async function checkNetwork() {
  (await tcp("warden", 8080)) ? pass("warden proxy reachable") : fail("warden proxy not reachable at warden:8080", "start the warden: compose up -d warden, then compose logs warden.");
  let resolved = null;
  try {
    resolved = (await dns.lookup("example.com")).address;
  } catch {}
  resolved ? fail(`external DNS works from the cell (example.com -> ${resolved})`, "the cell must be only on the cellblock network.") : pass("external DNS doesn't resolve from the cell");
  const direct = [];
  for (const [h, p] of [["1.1.1.1", 443], ["8.8.8.8", 53], ["9.9.9.9", 443]]) if (await tcp(h, p, 2000)) direct.push(`${h}:${p}`);
  direct.length ? fail(`direct internet access works: ${direct.join(", ")}`, "the cell must be only on the cellblock network (internal: true).") : pass("no direct internet access");
  const hostHits = [];
  for (const h of ["host.docker.internal", "host.containers.internal", "gateway.docker.internal"]) {
    let addr = null;
    try {
      addr = (await dns.lookup(h)).address;
    } catch {}
    if (!addr) continue;
    for (const p of [2375, 2376, 22, 80, 443]) if (await tcp(addr, p, 1500)) hostHits.push(`${h}:${p}`);
  }
  const route = (read("/proc/net/route") || "").split("\n").find((l) => l.split("\t")[1] === "00000000");
  if (route) {
    const hex = route.split("\t")[2];
    const ip = [3, 2, 1, 0].map((i) => parseInt(hex.substr(i * 2, 2), 16)).join(".");
    for (const p of [2375, 2376, 22]) if (await tcp(ip, p, 1500)) hostHits.push(`${ip}:${p}`);
  }
  hostHits.length
    ? fail(`your machine is reachable from the cell: ${hostHits.join(", ")}`, "keep the cell only on the cellblock network; turn off 'Expose daemon on tcp://localhost:2375' in Docker Desktop.")
    : pass("your machine and its Docker API aren't reachable");
  const blocked = await proxyConnect("blocked.agent-jail.invalid:443");
  blocked === "403" ? pass("warden blocks hosts that aren't allowed") : fail(`warden answered ${blocked} for a host that isn't allowed`, "check the allow list in warden.yaml.");
  const allowed = await proxyConnect(ALLOWED.includes(":") ? ALLOWED : `${ALLOWED}:443`);
  allowed === "200"
    ? pass(`warden lets ${ALLOWED} through`)
    : warn(`warden answered ${allowed} for ${ALLOWED}`, "if it should be allowed, add it to warden.yaml; if you are offline, ignore this.");
}

(async () => {
  process.stdout.write("agent-jail verify: looks for secrets and ways out of the cell. Prints names, never values.\n");
  checkUser();
  checkPolicies();
  checkSockets();
  checkMounts();
  checkEnv();
  checkProcesses();
  checkFiles();
  checkForwarding();
  await checkNetwork();
  const n = (s) => results.filter((r) => r.state === s).length;
  const plural = (k, one, many) => `${k} ${k === 1 ? one : many}`;
  process.stdout.write(`\nSummary: ${plural(n("pass"), "check", "checks")} passed, ${n("fail")} failed, ${plural(n("warn"), "warning", "warnings")}.\n`);
  if (n("fail")) process.stdout.write("Fix the failed checks above, then run jail-verify again.\n");
  process.exit(n("fail") ? 1 : 0);
})();
