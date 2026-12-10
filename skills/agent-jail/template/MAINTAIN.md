# Maintaining agent-jail

Day-to-day upkeep: rotating secrets, adding an API, moving an existing project in, onboarding a colleague, handling a leak, updating the images, removing a project. Setup is in [README.md](README.md). Commands run in the project's config folder; with Podman use `podman compose`.

## Rotate a secret
Every secret gets an expiry date at its provider, 90 days by default, and the same date in `info_unencrypted.expires`.

1. See what is due: `docker compose run --rm tools status`. It reads only the unencrypted dates, lists each secret as ok, due (14 days or less), expired or without a date, and exits with 1 when something needs attention.
2. At the provider, create a new token with the same scope as the old one.
3. `docker compose run --rm tools edit`: replace `value`, update `expires`.
4. `docker compose restart warden` (and `docker compose --profile ssh restart ssh-agent` for SSH keys).
5. Try one request from the `cell`, then revoke the old token at the provider.

The agents' own logins count too: create the Copilot token with an expiry date, and log Claude Code out and in again when you rotate.

## Add an API
1. **Choose how the `cell` uses it**, first that fits:
   - Its client lets you set the base URL: a **route**. The code calls `http://warden:PORT`, the warden adds the header.
   - It speaks HTTPS but the URL is fixed: a **placeholder**. The `cell` holds a fake value, the warden swaps it for the secret in requests to that one host.
   - SSH: an **SSH key** in the `ssh-agent`, limited to its hosts.
   - Anything else (database passwords, client certificates) has no mechanism yet. Don't put the value in the `cell`; plan a separate container that holds it.
2. **Create the token:** one for this project and this person, the least scope that works (read-only where possible), an expiry date, and a spending or rate limit where the provider has one.
3. **Store it:** `docker compose run --rm tools edit`, add an entry with `value` and `info_unencrypted` (`expires`, `scope`, `rotate`: where to create a new one).
4. **Tell the warden** in `warden.yaml`:
   - Route: a free port from 8101 up, the `upstream` (`https://host`, no path) and the header, e.g. `Authorization: "Bearer {secret:NAME}"` or `"Basic {basic:NAME}"` for a `user:password` value.
   - Placeholder: the host, the secret's name and a new value from `docker compose run --rm tools placeholder`. Put that value where the client reads its credential in the `cell` (its `.env` or config file). It is worthless outside the warden.
   - SSH key: the secret's name, its hosts and their host keys in `known_hosts`; allow the host on port 22.
   - A host the code calls without a secret goes into `allow`.
5. **Apply:** `docker compose run --rm tools check`, then `docker compose restart warden`.
6. **Point the code** at the route (e.g. an `EXAMPLE_API_URL=http://warden:8102` setting in the project) and try one request. A host missing from `allow` shows up in `docker compose logs warden` as "blocked".
7. **Check what the API returns:** if it echoes credentials back (a "whoami" or debug endpoint), the warden removes them as plain text and base64; any other form would reach the agent. Prefer a token without access to such endpoints.

## Move an existing project
For a project that keeps its secrets in `.env` or similar files today.

1. Set up a config folder for it ([README.md](README.md#set-up-a-project)).
2. List every secret the project uses: `.env` files, config files, text files an extension reads, SSH keys.
3. For each one, choose how the `cell` uses it, as in "Add an API" step 1. Prefer a new, narrower token over moving the old one.
4. Store the values with `tools edit` and add the routes, placeholders and SSH keys to `warden.yaml`.
5. In the project, replace each real value: a route URL (`http://warden:PORT`) or a placeholder. Keep files that only held secrets out of git.
6. Get the code into the `cell`: clone it into the `workspace` volume, or set `WORKSPACE` for bind mode. With bind mode, the old files with real values must be gone from the folder first.
7. Start, run `jail-verify`, and try every API the project uses once.
8. **Rotate every secret an agent could have read before**, whether it was in a project file, your shell environment or your editor. Agents send what they read to their provider, so treat those values as leaked ("If a secret leaks").

## A new colleague
- Each person has their own config folder, age key and tokens. Never share `keys.txt` or a secrets file, and never reuse someone else's token.
- `warden.yaml`, `compose.yaml` and `.env` hold no secrets. A team can keep a proposed `warden.yaml` in the project; each person reviews it and copies it into their own config folder, because a file the `cell` can change must never configure the warden directly.
- After the setup, the colleague runs `docker compose exec cell jail-verify`.

## If a secret leaks
Anything an agent read went to its provider; treat it as leaked.

1. **Rotate it at the provider first:** revoke the old token and create a new one. Everything else comes after.
2. Put the new value in with `tools edit` and restart the warden (as in "Rotate a secret").
3. Check the provider's audit log for use since the leak.
4. Find the path it took: run `jail-verify` in the `cell`, and check where the value appeared (a file in the project, the editor setup, a log). Fix that before going on.
5. **Age key leaked or machine lost:** every secret encrypted for that key counts as leaked, in every project that uses it. Rotate all of them, move the old `keys.txt` out of `AGE_KEY_DIR`, and move the old `.sops.yaml` and `secrets.sops.yaml` out of each config folder. Then create a new key with `tools keygen` and enter the new tokens with `tools edit`, which starts a fresh secrets file.
6. **Agent login leaked:** revoke it where it was created (the Copilot token in GitHub's token settings, the Claude login in your account) and log in again in the `cell`.

## Update the images
Every version is pinned, so builds are repeatable; Claude Code's own updater is off (`DISABLE_AUTOUPDATER` in `compose.yaml`). Update here, not inside the `cell`:

| What | Where |
|---|---|
| mitmproxy (warden) | `FROM` line in `images/warden/Dockerfile`, tag and digest |
| SOPS | `SOPS_VERSION` and both `SOPS_SHA256_*` in `images/warden/Dockerfile`, from the release's `checksums.txt` |
| Node (cell) | `FROM` line in `images/cell/Dockerfile`, tag and digest |
| Claude Code, Copilot CLI | `CLAUDE_CODE_VERSION`, `COPILOT_CLI_VERSION` in `images/cell/Dockerfile` |

After a change: `docker compose build`, `docker compose up -d`, then `docker compose exec cell jail-verify`. When changing the template itself, also run `test/selftest`.

Each rebuild leaves the old images behind without a name. `docker image prune` removes them; it removes every unnamed image that no container uses, from all projects, and asks before it does.

## Remove a project
1. Push everything you want to keep: the next step deletes the `workspace` volume.
2. In its config folder: `docker compose --profile ssh down -v` stops the containers and deletes the project's volumes.
3. `docker image rm PROJECT-cell:local` deletes its `cell` image. Keep `agent-jail-warden:local` while other projects use it.
4. Revoke the project's tokens at their providers, then delete the config folder. Your age key stays in `AGE_KEY_DIR` for your other projects.
