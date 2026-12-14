# agent-jail in a VM (design)

Status: design, not built. The container version is in [skills/agent-jail](../skills/agent-jail/SKILL.md).

## Goal

Work with agents as conveniently as in a local Claude desktop session, while the agents run isolated from the host. The desktop app is only the frontend; the agent, its tools and the code run in a VM that holds no secret and reaches only what its warden allows.

## Concept

The VM takes the place of the container `cell`. The warden stays a container, on the host, because it holds the secrets and must not sit where agents run.

```mermaid
flowchart LR
    D["Claude desktop<br/>(host, frontend only)"] -->|SSH, cell-only key| G["VM general<br/>no secrets"]
    D -->|SSH, cell-only key| P["VM project<br/>no secrets"]
    G -->|isolated network| WG["warden for general<br/>(host container)"]
    P -->|isolated network| WP["warden for project<br/>(host container)"]
    WG --> N["internet:<br/>read-only web (general)<br/>allowlist (project)"]
    WP --> N
```

- **Frontend:** the desktop app on the host, with one saved SSH connection per VM. Claude Code runs on the VM side (desktop SSH sessions).
- **VM (cell):** the isolation unit, one per trust level, not per session. Sessions in one VM share its files, logins and reach; worktrees keep their changes apart.
- **Warden:** one container per VM, as in the container version: allowlist, routes, placeholders, SSH agent. The VM reaches nothing else.
- **Network:** each VM on its own libvirt network without forwarding. The VM reaches only the warden's ports on that network's host address; the host reaches the VM's SSH port.

What the VM makes possible, compared with the container `cell`:
- Podman works inside the VM, so the qa process's test containers (`qa-container`) and the jail selftest run there.
- Claude Code's own sandbox (bubblewrap) works inside the VM, so permission prompts stay as on the host (to be confirmed for SSH sessions, see "Open questions").
- The VM has its own kernel: a kernel bug in the guest doesn't reach the host.

## VMs

| VM | Holds | Web | Secrets |
|---|---|---|---|
| `general` | everyday work, no project code with secrets | read-only web mode | none, or harmless read-only ones |
| one per project | that project | strict allowlist | that project's, through its warden |
| `setup` | the setup repo and its layers, as projects | strict allowlist | a bot account's git token |
| throwaway (later) | untrusted code, from a snapshot | strict allowlist | none |

Start with `general` and one project VM; add `setup` once both work, throwaway VMs later.

## Platforms

At least Linux (e.g. Arch) and Windows with WSL 2. "Host" below means the Linux side: the Linux machine itself, or the WSL 2 distribution where agent-setup is installed.

- **Linux:** QEMU/KVM with libvirt on the host.
- **WSL 2:** the same stack inside the WSL distribution, with nested virtualization: Windows 11 with `nestedVirtualization=true` in `.wslconfig` gives WSL a `/dev/kvm`, and with systemd enabled in WSL libvirt runs as on Linux. The Windows desktop app connects to the VM by SSH through WSL's network. Hyper-V on the Windows side is left out until someone needs it: it needs Windows Pro and a second toolchain.
- **A WSL distribution is not a jail:** all WSL distributions share one VM, kernel and network, see each other through `/mnt/wsl`, mount the Windows drives and can start Windows programs (interop). Only a real VM inside or beside WSL isolates.
- **Same scripts on both:** VM creation, the network and the firewall rule are scripts on the Linux side, so Linux and WSL share them; platform differences stay in a few checks (KVM present, systemd, nested virtualization).

## Choices

- **VM technology: libvirt with QEMU/KVM.** Isolated networks, snapshots and virtiofs are built in, it is packaged on common distributions, and it runs the same on Linux and inside WSL 2. Alternatives: Incus (more convenient for creating and deleting many VMs, one more daemon), Firecracker (lightest and fastest to boot, but networking, disks and file sharing are manual and there are no snapshots; made for short-lived VMs).
- **Guest: a minimal Debian install** from Debian's cloud image. Small when idle and compatible with native Node modules and common builds. Alpine is lighter, but its C library breaks some of them.
- **Warden on the host, not in the VM:** a container escape inside the VM must not reach the secrets.
- **One warden per VM:** reuses the container version unchanged. A shared warden with a policy per VM is a later step, only if the number of containers becomes a burden.
- **Global setup by read-only virtiofs mount** of the host's setup checkout, installed inside the VM: changes on the host reach the VM without a rebuild, and the agent can't change its own instructions or hooks. Baking a copy into the image would need a rebuild after every change.
- **Home folder on a second disk:** memory, session history and logins survive a rebuild of the system disk.
- **Connectors:** jailed sessions keep only the claude.ai connectors they need; the others are turned off, since the Claude login in the VM can use every connector the account has.
- **Local sessions stay possible for now:** turning them off (`disableDesktopLocalSessions`) comes once the VMs work day to day.

## Online research

Research happens in `general`, which holds no project code and no secrets: a prompt injection from a web page finds nothing worth stealing or misusing there. Project VMs have no open web.

The warden decrypts the traffic it proxies, so for `general` it can run a read-only web mode for hosts outside the allowlist:
- Only GET and HEAD; no form posts, uploads or other methods.
- A cap on URL and query length, which limits how much data one request can carry out.
- No raw IP addresses, no private, loopback or link-local ranges, only ports 80 and 443.
- Limits on response size and content types (HTML, text, JSON, PDF).
- A rate limit, and a log of every URL for review.

Claude Code's permission rules for WebFetch domains stay as a second line, not the boundary.

Limit: GET requests can still carry data out in the URL. The caps limit the amount and the log shows it; neither prevents it. That is acceptable only because `general` holds nothing worth stealing, so no project code or secrets go into it.

## Working on the setup from a VM

The setup repo defines code that runs on the host (hooks, `install`, settings) and the jail itself. So what the agent edits and what runs stay apart:
- **A `setup` VM** holds the setup repo and its layers as normal projects, cloned into its workspace.
- **Two copies:** the agent's own active setup is the read-only mount of the host checkout; it edits a separate clone. Its edits apply neither to itself nor to the host until they are merged.
- **Only through pull requests:** the host checkout pulls only the merged main branch, and the person runs `install` on the host.
- **A bot account for the agent:** a separate GitHub account with write access but no admin rights, its token added by the warden. A ruleset requires the owner's approval to merge. With the owner's own token the agent's pull requests would be the owner's, which the owner can't approve, and the token could merge them.
- **CODEOWNERS on the paths that run on the host or form the jail:** `install`, `claude/hooks/`, `claude/settings.json`, `scripts/`, `skills/agent-jail/`.
- **The running jail config stays outside the repo,** in the host's config folder: a template change takes effect only when the person copies it and rebuilds.
- **Testing jail changes:** the selftest needs podman, which runs inside the VM.

## What to pay attention to

### Desktop SSH sessions
How the desktop app behaves on an SSH host ([Claude Code desktop docs, SSH sessions](https://code.claude.com/docs/en/desktop#ssh-sessions)):
- **Install:** on first connect it installs its helper and Claude Code per user under `~/.claude/remote/` (about 1 GB, no root; needs SFTP and a home folder without `noexec`). If the VM can't download it, the app uploads it from the host, so the VM's allowlist needs no download host for it. The app picks the Claude Code version, so the container version's pin doesn't apply here.
- **Forwarding:** the app turns off agent, X11 and port forwarding on its connection, and doesn't pass git credentials. Git and `gh` are set up in the VM (through the warden).
- **Login:** Claude Code in the VM gets its sign-in from the app, which renews it only while it is connected. A task left running after a disconnect stops when the sign-in expires.
- **Environment:** shell profiles aren't read; proxy and CA settings go under `env` in the VM's `~/.claude/settings.json`.
- **Not copied:** skills, hooks and settings stay on the host; the VM gets its own from the read-only setup mount. MCP servers from the app's config start in the VM and must be installed there.
- **Panes:** terminal and code review work, in the VM; the file pane is view-only. The browser pane's tools aren't available to Claude, and the dev server preview isn't either: a dev server is reached by forwarding its port by hand (`ssh -N -L PORT:localhost:PORT HOST`), which loads a page the agent wrote into the host's browser pane. Use that only for one's own dev servers.
- **Host tools still on the host:** whether Claude in Chrome and computer use stay available in an SSH session isn't documented; turn them off for jailed sessions.
- **Enforcing jailed sessions (later):** managed settings can turn off local sessions (`disableDesktopLocalSessions`) and limit SSH sessions to the VMs (`sshHostAllowlist`), so every desktop session runs in a VM.
- **Reaching a VM without a direct route:** an SSH `ProxyCommand` in the host's SSH config works with the app.

### Host exposure on the VM network
- Every host service listening on all addresses is reachable from the VM through the network's host address. A host nftables rule on each VM bridge lets in only DHCP and the warden's ports from the VM, and lets the host reach the VM's SSH port.
- libvirt's DNS on the network is turned off: the warden resolves names for proxied requests, and the VM knows the warden's address from its hosts file.
- The SSH key for the VMs is a separate key that only the VMs accept.

### Inside the VM
- **`gh`:** api.github.com has a fixed URL, so `gh` uses a placeholder token.
- **Updates:** each VM is a whole OS to keep updated; rebuild from the image rather than updating by hand where possible. Claude Code itself is updated by the desktop app.

### Resources
Each VM reserves memory; 3 to 4 GB per VM covers Claude Code plus builds. Ballooning gives unused memory back, but not reliably. Plan how many VMs run at once from the host's RAM.

## Build

- **Where:** a `vm/` part in the `agent-jail` skill next to `template/`, with one config folder per VM as today; the warden image is reused unchanged.
- **Creating a VM:** a pinned Debian cloud image, checked against its checksum, set up with cloud-init through `virt-install --cloud-init` (check the option against the installed version): user, SSH key, packages, the read-only setup mount, the home disk and the hosts entry for the warden.
- **Network:** a script creates the isolated libvirt network without DNS and the nftables rule on its bridge, the same on Linux and in WSL.
- **Checks:** `jail-verify` adapted to run inside the VM (no writable host mounts, no route out, no secrets); the selftest creates a throwaway VM with dummy secrets and probes from inside and outside, covering "Criteria for the build".

## Open questions

Test in this order with a throwaway VM, before writing the scripts:
1. **A VM by hand on Linux,** reachable by SSH from the host.
2. **Desktop SSH sessions, not documented:** whether Claude Code's own sandbox (bubblewrap) is on in a Linux SSH session, whether Claude in Chrome and computer use stay available, and how the panes behave.
3. **Warden on the libvirt bridge with rootless podman:** publishing its ports on the bridge's host address only, and the nftables rule around it.
4. **Where WebFetch fetches:** from the VM (through the warden) or on Anthropic's side. If on Anthropic's side, the warden never sees those requests, and only what `general` holds matters.
5. **WSL:** KVM (`ls -l /dev/kvm && lsmod | grep kvm`, the Windows version, `nestedVirtualization`, systemd), virtiofs and libvirt networks, and whether the Windows desktop app reaches a VM inside WSL directly (NAT or mirrored mode) or needs a `ProxyCommand` through `wsl.exe`.

## Criteria for the build

From the standards profile ([STANDARDS.md](STANDARDS.md)); proof in parentheses.
- No secret in the VM's environment, files, processes or sockets; the warden removes them from responses as in the container version (`cwe:CWE-200`; proof: `jail-verify` adapted for the VM, and a selftest with dummy secrets as in `test/selftest`).
- The VM reaches only the warden's ports; the host's other services and the internet are unreachable from it (`cwe:CWE-284`, compartmentalization; proof: selftest probes from inside the VM).
- SSH into the VM accepts only the cell-only key, no passwords; the warden's ports accept connections only from that VM's network (`cwe:CWE-306`; proof: selftest).
- The warden never forwards to private, loopback, link-local or host addresses; outside the allowlist it forwards only in read-only web mode, with its method, length, port and content-type limits (`cwe:CWE-918`; proof: selftest with a blocked host, a host-network address and a POST in read-only web mode).
- The global setup and the warden config are read-only from the VM; the secrets file and age key are never mounted into it (`cwe:CWE-732`; proof: `jail-verify`).
