#!/usr/bin/env node
// PreToolUse guard for Claude Code and Copilot CLI: a second line behind the container.
// Usage: guard.js claude|copilot  (hook JSON on stdin)
// Blocks reading likely secret files and changing files the host may run (git hooks and config, editor tasks).
"use strict";

const path = require("path");

const SECRET_NAME =
  /^(\.env(\..*)?|.*\.(pem|key|p12|pfx|kdbx)|id_(rsa|dsa|ecdsa|ed25519)(_sk)?|\.netrc|\.npmrc|\.pypirc|credentials(\.json)?)$/i;
const SAFE_SUFFIX = /\.(example|sample|template|dist)$/i;
const HOST_RUN = /(^|\/)(\.git\/(hooks\/|config$)|\.vscode\/|\.devcontainer\/|\.envrc$)/;
const SHELL_SECRET =
  /(^|[\s'"=\/])(\.env(\.(?!example|sample|template|dist)[\w.-]+)?|id_(rsa|dsa|ecdsa|ed25519)|[\w.-]+\.(pem|key|p12|pfx|kdbx)|\.netrc)(?=$|[\s'";|&)])/i;
const SHELL_HOST_RUN =
  /\.git\/hooks|\.git\/config|\.vscode\/|\.devcontainer\/|\.envrc|core\.(fsmonitor|hookspath|sshcommand|pager|editor|askpass)|gpg\.program|credential\.helper|diff\.external|filter\.[\w-]+\.(clean|smudge|process)/i;

const READ_TOOLS = new Set(["read", "view", "grep", "glob"]);
const WRITE_TOOLS = new Set(["edit", "write", "multiedit", "notebookedit", "create"]);
const SHELL_TOOLS = new Set(["bash", "powershell"]);

function decide(tool, args) {
  const name = String(tool || "").toLowerCase();
  const file = String(args.file_path || args.path || args.notebook_path || "");
  const base = path.basename(file);
  const secretFile = file && SECRET_NAME.test(base) && !SAFE_SUFFIX.test(base);
  if (READ_TOOLS.has(name) || WRITE_TOOLS.has(name)) {
    if (secretFile) {
      return `${base} looks like a secrets file. Real secrets don't belong in the cell; use the warden (see the agent-jail docs).`;
    }
    if (WRITE_TOOLS.has(name) && HOST_RUN.test(file.replace(/\\/g, "/"))) {
      return `${file} may be run on the host (git hooks and config, editor tasks); ask the user to change it.`;
    }
  }
  if (SHELL_TOOLS.has(name)) {
    const command = String(args.command || "");
    if (SHELL_SECRET.test(command)) {
      return "The command names a likely secrets file. Real secrets don't belong in the cell; use the warden.";
    }
    if (SHELL_HOST_RUN.test(command)) {
      return "The command touches git hooks, git config that runs commands, or editor tasks the host may run; ask the user.";
    }
  }
  return "";
}

function main() {
  const mode = process.argv[2];
  let input = "";
  process.stdin.on("data", (d) => (input += d));
  process.stdin.on("end", () => {
    let event;
    try {
      event = JSON.parse(input || "{}");
    } catch {
      process.stderr.write("guard: hook input is not JSON\n");
      process.exit(2);
    }
    const tool = event.tool_name || event.toolName;
    let args = event.tool_input || event.toolArgs || {};
    if (typeof args === "string") {
      try {
        args = JSON.parse(args);
      } catch {
        args = { command: args };
      }
    }
    const reason = decide(tool, args || {});
    if (!reason) process.exit(0);
    if (mode === "copilot") {
      process.stdout.write(JSON.stringify({ permissionDecision: "deny", permissionDecisionReason: reason }));
    } else {
      process.stderr.write(reason + "\n");
    }
    process.exit(2);
  });
}

if (require.main === module) main();
module.exports = { decide };
