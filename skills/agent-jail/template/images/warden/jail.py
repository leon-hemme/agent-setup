#!/usr/bin/env python3
"""jail: starts the warden or the SSH agent, and the tools that manage the secrets file.

Usage: jail COMMAND
  warden       start the proxy (service 'warden')
  ssh-agent     start the SSH agent (service 'ssh-agent')
  keygen        create your age key (first project) and this project's .sops.yaml
  edit          open the secrets file in an editor, encrypted on save
  status        list secrets with their expiry dates, without decrypting
  check         check warden.yaml and that every secret it names can be decrypted
  placeholder   print a new random placeholder value
"""

import datetime
import json
import os
import pwd
import secrets as rnd
import subprocess
import sys
import tempfile
import time

import jail_config as sc
from ruamel.yaml import YAML

HERE = os.path.dirname(os.path.realpath(__file__))
KEY_FILE = os.environ.get("SOPS_AGE_KEY_FILE", "/keys/keys.txt")
SOPS_CONFIG = "/config/.sops.yaml"
SSH_SOCKET = "/ssh/agent.sock"
OWNED = ("/home/mitmproxy/.mitmproxy", "/warden-ca", "/ssh")
UPSTREAM_CA = "/config/upstream-ca.pem"  # optional: CA of internal APIs, replaces the public CAs
DUE_DAYS = 14
EXAMPLE = """\
# Secrets for this project. Only 'value' is encrypted; 'info_unencrypted' stays readable for 'jail status'.
secrets:
  example_token:
    value: replace-me
    info_unencrypted:
      expires: 2099-12-31
      scope: what this token may do, e.g. read-only on one repo
      rotate: where to create a new one
"""


def decrypt_as_root(names):
    """Runs as root to read the age key, then hands the values to the unprivileged process via a pipe."""
    if os.geteuid() != 0:
        sc.fail(
            "the warden and the SSH agent start as root to read the key, then drop to an unprivileged user."
        )
    try:
        cfg = sc.load_config()
        values = sc.load_secrets(names(cfg))
    except sc.ConfigError as e:
        sc.fail(str(e))
    data = json.dumps(values).encode()
    if len(data) > 60000:
        sc.fail("the secrets used are larger than 60 KB; keep only what this project needs.")
    read_end, write_end = os.pipe()
    os.write(write_end, data)
    os.close(write_end)
    os.set_inheritable(read_end, True)
    del values, data
    return cfg, read_end


def drop(argv, fd):
    # Volumes may be created by another service first; the unprivileged user must own its own.
    pw = pwd.getpwnam("mitmproxy")
    for folder in OWNED:
        try:
            os.chown(folder, pw.pw_uid, pw.pw_gid)
        except OSError:
            pass  # not a volume here (read-only image folder)
    os.environ["JAIL_SECRETS_FD"] = str(fd)
    os.execvp("gosu", ["gosu", "mitmproxy", *argv])


def cmd_warden(_args):
    cfg, fd = decrypt_as_root(lambda c: c.secret_names() - {k.secret for k in c.ssh})
    argv = [
        "mitmdump",
        "--mode",
        f"regular@{sc.PROXY_PORT}",
        "--set",
        "confdir=/home/mitmproxy/.mitmproxy",
        "--set",
        "flow_detail=0",
        "--set",
        "termlog_verbosity=info",
        "-s",
        os.path.join(HERE, "warden_addon.py"),
    ]
    for route in cfg.routes:
        argv += ["--mode", f"reverse:{route.upstream}@{route.port}"]
    if os.path.exists(UPSTREAM_CA):
        argv += ["--set", f"ssl_verify_upstream_trusted_ca={UPSTREAM_CA}"]
    drop(argv, fd)


def cmd_ssh_agent(_args):
    """Root part: decrypt, then continue unprivileged in 'ssh-agent-run'."""
    cfg, fd = decrypt_as_root(lambda c: {k.secret for k in c.ssh})
    if not cfg.ssh:
        sc.fail("warden.yaml has no ssh.keys; add a key there or leave the 'ssh' profile off.")
    drop(["python3", os.path.join(HERE, "jail.py"), "ssh-agent-run"], fd)


def cmd_ssh_agent_run(_args):
    cfg = sc.load_config()
    keys = sc.secrets_from_fd()
    if os.path.exists(SSH_SOCKET):
        os.unlink(SSH_SOCKET)
    agent = subprocess.Popen(["ssh-agent", "-D", "-a", SSH_SOCKET])
    for _ in range(50):
        if os.path.exists(SSH_SOCKET):
            break
        time.sleep(0.1)
    env = dict(os.environ, SSH_AUTH_SOCK=SSH_SOCKET)
    with tempfile.NamedTemporaryFile("w", dir="/tmp", delete=False) as kh:
        kh.write(cfg.known_hosts)
    for key in cfg.ssh:
        args = ["ssh-add", "-q", "-H", kh.name]
        for host in key.hosts:
            args += ["-h", host]
        value = keys[key.secret]
        if not value.endswith("\n"):
            value += "\n"
        done = subprocess.run(
            args + ["-"], input=value, text=True, env=env, capture_output=True, check=False
        )
        if done.returncode != 0:
            agent.terminate()
            sc.fail(f"ssh-add refused the key '{key.secret}': {done.stderr.strip()}")
        print(
            f"ssh-agent: key '{key.secret}' loaded, limited to {', '.join(key.hosts)}", flush=True
        )
    del keys
    sys.exit(agent.wait())


def cmd_keygen(_args):
    if os.path.exists(KEY_FILE):
        if os.path.exists(SOPS_CONFIG):
            print("Your age key and .sops.yaml exist; nothing changed.")
            return
        public = subprocess.run(
            ["age-keygen", "-y", KEY_FILE], check=True, capture_output=True, text=True
        ).stdout.strip()
        print("Using your existing age key (keys.txt in AGE_KEY_DIR).")
        write_sops_config(public)
        return
    os.makedirs(os.path.dirname(KEY_FILE), exist_ok=True)
    subprocess.run(["age-keygen", "-o", KEY_FILE], check=True, capture_output=True)
    os.chmod(KEY_FILE, 0o600)
    own(KEY_FILE)
    public = subprocess.run(
        ["age-keygen", "-y", KEY_FILE], check=True, capture_output=True, text=True
    ).stdout.strip()
    print(
        "Created your age key in AGE_KEY_DIR (keys.txt). Back it up; without it the secrets can't be decrypted."
    )
    print(f"Public key: {public}")
    write_sops_config(public)


def own(path):
    """Tools run as root so they can write into the host folders; files go to the folder's owner."""
    if os.geteuid() == 0:
        st = os.stat(os.path.dirname(path))
        os.chown(path, st.st_uid, st.st_gid)


def write_sops_config(public):
    if os.path.exists(SOPS_CONFIG):
        print(
            ".sops.yaml exists; add the public key above to its age recipients if it isn't there."
        )
        return
    with open(SOPS_CONFIG, "w", encoding="utf-8") as f:
        f.write(f"creation_rules:\n  - path_regex: secrets\\.sops\\.yaml$\n    age: {public}\n")
    own(SOPS_CONFIG)
    print("Created .sops.yaml with this key as the only recipient.")


def cmd_edit(_args):
    path = sc.SECRETS
    if not os.path.exists(KEY_FILE):
        sc.fail("No age key found in AGE_KEY_DIR.\nCreate one with: compose run --rm tools keygen")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(EXAMPLE)
        done = subprocess.run(
            ["sops", "encrypt", "--in-place", path], capture_output=True, text=True, check=False
        )
        if done.returncode != 0:
            os.unlink(path)
            sc.fail(f"sops could not create the secrets file: {done.stderr.strip()}")
        print("Created secrets.sops.yaml with an example entry.")
    code = subprocess.run(["sops", "edit", path], check=False).returncode
    own(path)
    sys.exit(code)


def cmd_status(_args):
    path = sc.SECRETS
    if not os.path.exists(path):
        sc.fail(f"{path} is missing.\nCreate it with: compose run --rm tools edit")
    with open(path, encoding="utf-8") as f:
        data = YAML(typ="safe").load(f) or {}
    entries = data.get("secrets") or {}
    today = datetime.date.today()
    problems = 0
    rows = []
    for name in sorted(entries):
        info = (entries[name] or {}).get("info_unencrypted") or {}
        expires = info.get("expires")
        # SOPS stores dates as timestamps (2027-03-01T00:00:00Z); only the day counts.
        if isinstance(expires, datetime.datetime):
            expires = expires.date()
        elif isinstance(expires, str):
            try:
                expires = datetime.date.fromisoformat(expires[:10])
            except ValueError:
                expires = None
        if not isinstance(expires, datetime.date):
            state, when = "no expiry date", "-"
            problems += 1
        else:
            days = (expires - today).days
            when = expires.isoformat()
            if days < 0:
                state = f"expired {-days} {'day' if days == -1 else 'days'} ago"
                problems += 1
            elif days <= DUE_DAYS:
                state = f"due in {days} {'day' if days == 1 else 'days'}"
            else:
                state = "ok"
        rows.append((name, when, state, str(info.get("scope") or "")))
    if not rows:
        print("No secrets in the file yet.")
        return
    width = max(len(r[0]) for r in rows)
    state_width = max(len(r[2]) for r in rows)
    print(f"{'SECRET':<{width}}  {'EXPIRES':<10}  {'STATE':<{state_width}}  SCOPE")
    for name, when, state, scope in rows:
        print(f"{name:<{width}}  {when:<10}  {state:<{state_width}}  {scope}".rstrip())
    if problems:
        print(
            f"\n{problems} {'secret needs' if problems == 1 else 'secrets need'} attention: rotate expired ones and add 'expires' where it is missing."
        )
        sys.exit(1)


def cmd_check(_args):
    try:
        cfg = sc.load_config()
        names = cfg.secret_names()
        sc.load_secrets(names)
    except sc.ConfigError as e:
        sc.fail(str(e))
    count = len(names)
    print(
        f"warden.yaml is valid; {count} {'secret' if count == 1 else 'secrets'} decrypted and present."
    )


def cmd_placeholder(_args):
    print(f"PLACEHOLDER-{rnd.token_hex(12)}")


COMMANDS = {
    "warden": cmd_warden,
    "ssh-agent": cmd_ssh_agent,
    "ssh-agent-run": cmd_ssh_agent_run,
    "keygen": cmd_keygen,
    "edit": cmd_edit,
    "status": cmd_status,
    "check": cmd_check,
    "placeholder": cmd_placeholder,
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return
    command = COMMANDS.get(sys.argv[1])
    if command is None:
        sc.fail(f"unknown command '{sys.argv[1]}'.\nRun 'jail --help' for the list.")
    command(sys.argv[2:])


if __name__ == "__main__":
    main()
