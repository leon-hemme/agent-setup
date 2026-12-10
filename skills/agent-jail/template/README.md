# agent-jail

Agents and code run in the `cell`, which never holds a real secret. The `warden` holds the secrets and adds them to requests on the way out; the `cell` reaches the internet only through it, and only the hosts you allow.

```
cell (agents, code)  --cellblock network-->  warden  ----->  allowed hosts
   no secrets                                 secrets added per route or placeholder
   /ssh/agent.sock  <--shared socket--  ssh-agent (optional, SSH keys)
```

Works with Docker (Desktop) and Podman, on Linux, macOS, Windows and WSL. Nothing runs on the host besides `compose` and your editor. Daily work: "Working in the jail" below. Rotation, new APIs, moving a project in, new colleagues, leaks and updates: [MAINTAIN.md](MAINTAIN.md).

## What is where
| Where | What | Who can read it |
|---|---|---|
| Your age key folder (`AGE_KEY_DIR`) | `keys.txt`, decrypts your secrets | you, the warden, the ssh-agent |
| Config folder (this template, one per project, outside every project) | `compose.yaml`, `.env`, `warden.yaml`, `secrets.sops.yaml` (encrypted) | you; mounted read-only into the warden |
| Volume `workspace` or your project folder | the code | `cell` |

Never put the config folder or the age key inside a project folder, and never mount them into the `cell`: anything the `cell` can write, an agent can change.

## Set up a project
Commands below use `docker compose`; with Podman use `podman compose`. Run them in the config folder.

1. Copy this `template` folder to your config folder for the project, e.g. `~/.config/agent-jail/myproject` (Windows: `%APPDATA%\agent-jail\myproject`).
2. Copy `env.example` to `.env` and fill in `PROJECT` and `AGE_KEY_DIR`.
3. Build the images: `docker compose build`. Then `docker compose run --rm tools keygen`: in your first project it creates your age key (back up `keys.txt`; without it the secrets can't be decrypted), in later ones it reuses it. Either way it creates this project's `.sops.yaml`.
4. Add your secrets: `docker compose run --rm tools edit`. Only `value` is encrypted; fill in `info_unencrypted` (expiry date, scope, where to rotate) for each.
5. Adjust `warden.yaml`: allowed hosts, routes, placeholders. Then `docker compose run --rm tools check`.
6. Start: `docker compose up -d --build` (add `--profile ssh` for SSH keys).
7. Work in the `cell`: `docker compose exec cell bash`, then `claude` or `copilot` and log in. In VS Code: Dev Containers, "Attach to Running Container", pick `PROJECT-cell-1`.
8. Check the jail: `docker compose exec cell jail-verify`. It looks for secrets and ways out of the `cell` and prints names and paths, never values; every failed check says what to fix. Run it after every change to `compose.yaml`, your editor setup or the images.

With the code in the `workspace` volume (default), clone it inside the `cell`: `git clone https://github.com/OWNER/REPO /workspace`.

### VS Code
Use "Attach to Running Container", not "Reopen in Container": attaching runs nothing from the project on your machine. Dev Containers shares your machine's git credentials and SSH agent with containers by default; turn that off in your user settings (search the Dev Containers settings for "credential" and "SSH agent"). The verify script in the `cell` reports whether any of them still arrive.

### Project folder on the host (bind mode)
Set `WORKSPACE` in `.env` to the folder's absolute path. Then the host can run files an agent wrote: don't run git, make, npm scripts or editor tasks in that folder on the host, and turn off your editor's git integration for it. Work with git inside the `cell`. On rootless Podman, add a `compose.override.yaml` next to `compose.yaml` with `services: {cell: {userns_mode: "keep-id:uid=1000,gid=1000"}}` so the `cell` can write the folder.

## Working in the jail
- **Start and stop:** `docker compose up -d` and `docker compose stop` keep everything. `docker compose down -v` deletes the volumes, including the `workspace` volume with any work you haven't pushed.
- **Open it:** a shell with `docker compose exec cell bash`, or your editor attached to `PROJECT-cell-1`. Start `claude` or `copilot` there, never on the host.
- **Git, builds, tests and package installs** run inside the `cell` too. Nothing in the project runs on the host.
- **A blocked host:** a request to a host not in `allow` fails with "403" (curl: "CONNECT tunnel failed"), and `docker compose logs warden` shows "blocked HOST:PORT". Package managers need their download hosts too, e.g. `pypi.org` and `files.pythonhosted.org` for pip. Add the host to `allow` in `warden.yaml`, then `docker compose restart warden`.
- **A secret the code needs:** the agent can't see or add one. It proposes a route, placeholder or SSH key; you create the token and apply it ([MAINTAIN.md](MAINTAIN.md#add-an-api)).
- **Changes to `warden.yaml` and `compose.yaml` are yours:** read what an agent proposes before you apply it, since each one widens what the `cell` can reach or use.
- **Check the jail** with `docker compose exec cell jail-verify` after every change to `compose.yaml`, your editor setup or the images.

## Git
Git runs inside the `cell`. `GIT_ROUTES` in `.env` sends `https://github.com/` remotes to the `github_git` route, which adds a token for that repo (secret value `x-access-token:TOKEN`, a fine-grained token with Contents read/write on that repo only). Protect the main branch on the server (pull requests required, no force push): the agent can push with that token.

For SSH, add a deploy key as an `ssh` key in `warden.yaml`, allow the host on port 22, and start with `--profile ssh`.

## Tokens for the agents
Claude Code and Copilot log in inside the `cell`, so their tokens are readable there; that is accepted. Keep them narrow: for Copilot CLI a fine-grained token with only the "Copilot Requests" permission (`COPILOT_GITHUB_TOKEN`), never your general GitHub login.

## Testing the template
`test/selftest` (needs Python 3 and `docker compose` or `podman compose`) starts a throwaway project with dummy secrets and a local echo server. From outside the `cell` it checks that the upstream receives the dummy values while no form of them appears in any file, process or response in the `cell`, then runs `jail-verify`. Run it after changing the template.

## Limits
- An agent can't read a secret, but it can use it through the warden. Give each token the least access that works, read-only where possible, with an expiry date.
- The warden removes secrets from responses of the hosts it adds them to, as text and base64. An upstream that returns a secret in another form would still show it.
- The guard hook and deny rules are best effort; the container is the boundary.
