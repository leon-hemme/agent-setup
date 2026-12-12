# agent-jail in a VM (design)

Status: design, not built. The container version is in [skills/agent-jail](../skills/agent-jail/SKILL.md).

## Goal

Work with agents as conveniently as in a local Claude desktop session, while the agents run isolated from the host. The desktop app is only the frontend; the agent, its tools and the code run in a VM that holds no secret and reaches only allowed hosts.

## Concept

The VM takes the place of the container `cell`. The warden stays a container, on the host, because it holds the secrets and must not sit where agents run.

```mermaid
flowchart LR
    D["Claude desktop<br/>(host, frontend only)"] -->|SSH, cell-only key| G["VM general<br/>no secrets"]
    D -->|SSH, cell-only key| P["VM project<br/>no secrets"]
    G -->|isolated network| WG["warden for general<br/>(host container)"]
    P -->|isolated network| WP["warden for project<br/>(host container)"]
    WG --> N["allowed hosts"]
    WP --> N
```

- **Frontend:** the desktop app on the host, with one saved SSH connection per VM. Claude Code runs on the VM side (desktop SSH sessions).
- **VM (cell):** the isolation unit, one per trust level, not per session. Sessions in one VM share its files, logins and reach; worktrees keep their changes apart. Suggested split: a `general` VM for work without secrets or with harmless ones, one VM per project with real secrets, and throwaway VMs from a snapshot for untrusted code.
- **Warden:** one container per VM, as in the container version: allowlist, routes, placeholders, SSH agent. The VM reaches nothing else.
- **Network:** each VM on its own libvirt network without forwarding. The VM reaches only the warden's ports on that network's host address; the host reaches the VM's SSH port.

What the VM makes possible, compared with the container `cell`:
- Podman works inside the VM, so the qa process's test containers (`qa-container`) run there.
- Claude Code's own sandbox (bubblewrap) works inside the VM, so permission prompts stay as on the host.
- The VM has its own kernel: a kernel bug in the guest doesn't reach the host.

## Platforms

At least Linux (e.g. Arch) and Windows with WSL 2. "Host" below means the Linux side: the Linux machine itself, or the WSL 2 distribution where agent-setup is installed.

- **Linux:** QEMU/KVM with libvirt on the host.
- **WSL 2:** the same stack inside the WSL distribution, with nested virtualization: Windows 11 with `nestedVirtualization=true` in `.wslconfig` gives WSL a `/dev/kvm`, and with systemd enabled in WSL libvirt runs as on Linux. The Windows desktop app connects to the VM by SSH through WSL's network. Hyper-V on the Windows side would also work, but needs Windows Pro and a second toolchain, so it's not the default.
- **A WSL distribution is not a jail:** all WSL distributions share one VM, kernel and network, see each other through `/mnt/wsl`, mount the Windows drives and can start Windows programs (interop). Only a real VM inside or beside WSL isolates.
- **Same scripts on both:** VM creation, the network and the firewall rule are scripts on the Linux side, so Linux and WSL share them; platform differences stay in a few checks (KVM present, systemd, nested virtualization).

## Choices

- **VM technology: libvirt with QEMU/KVM.** Isolated networks, snapshots and virtiofs are built in, it is packaged on common distributions, and it runs the same on Linux and inside WSL 2. Alternatives: Incus (more convenient for creating and deleting many VMs, one more daemon), Firecracker (lightest and fastest to boot, but networking, disks and file sharing are manual and there are no snapshots; made for short-lived VMs).
- **Guest: a minimal Debian install.** Small when idle and compatible with native Node modules and common builds. Alpine is lighter, but its C library breaks some of them.
- **Warden on the host, not in the VM:** a container escape inside the VM must not reach the secrets.
- **One warden per VM:** reuses the container version unchanged. A shared warden with a policy per VM is a later step, only if the number of containers becomes a burden.

## What to pay attention to

### Desktop SSH sessions
How the desktop app behaves on an SSH host ([Claude Code desktop docs, SSH sessions](https://code.claude.com/docs/en/desktop#ssh-sessions)):
- **Install:** on first connect it installs its helper and Claude Code per user under `~/.claude/remote/` (about 1 GB, no root; needs SFTP and a home folder without `noexec`). If the VM can't download it, the app uploads it from the host, so the VM's allowlist needs no download host for it. The app picks the Claude Code version, so the container version's pin doesn't apply here.
- **Forwarding:** the app turns off agent, X11 and port forwarding on its connection, and doesn't pass git credentials. Git and `gh` are set up in the VM (through the warden).
- **Login:** Claude Code in the VM gets its sign-in from the app, which renews it only while it is connected. A task left running after a disconnect stops when the sign-in expires.
- **Environment:** shell profiles aren't read; proxy and CA settings go under `env` in the VM's `~/.claude/settings.json`.
- **Not copied:** skills, hooks and settings stay on the host; the VM needs its own (see "Setup inside the VM"). MCP servers from the app's config start in the VM and must be installed there.
- **Panes:** terminal and code review work, in the VM; the file pane is view-only. The browser pane's tools aren't available to Claude, and the dev server preview isn't either: a dev server is reached by forwarding its port by hand (`ssh -N -L PORT:localhost:PORT HOST`), which loads a page the agent wrote into the host's browser pane. Use that only for one's own dev servers.
- **Host tools still on the host:** whether Claude in Chrome and computer use stay available in an SSH session isn't documented; turn them off for jailed sessions.
- **Enforcing jailed sessions:** managed settings can turn off local sessions (`disableDesktopLocalSessions`) and limit SSH sessions to the VMs (`sshHostAllowlist`), so every desktop session runs in a VM.
- **Reaching a VM without a direct route:** an SSH `ProxyCommand` in the host's SSH config works with the app.

### Channels the warden doesn't see
- **The Claude login lives in the VM.** With it, an agent can use the account's claude.ai connectors and artifacts. Turn off connectors that jailed sessions don't need, or use a separate account.
- **Web access:** WebFetch runs in the VM. A VM without secrets can allow the open web; what can still leak is code and data, not keys. A VM with real secrets keeps a strict allowlist.

### Host exposure on the VM network
- Every host service listening on all addresses is reachable from the VM through the network's host address. A host firewall rule on each VM bridge allows only the warden's ports from the VM and SSH to the VM.
- The VM needs no DNS of its own: the warden resolves names for proxied requests, and the VM knows the warden's address from its hosts file.
- The SSH key for the VMs is a separate key that only the VMs accept.

### Setup inside the VM
- **Global setup** (instructions, skills, agents) comes in read-only (virtiofs or a copy at build time), so an agent can't change its own instructions or hooks for later sessions. Changes go through the setup repo's issues and pull requests.
- **Memory and session history** live in the VM's home folder: back them up or keep them on a separate disk that survives a rebuild.
- **`gh`:** api.github.com has a fixed URL, so `gh` uses a placeholder token.
- **Updates:** each VM is a whole OS to keep updated; rebuild from an image rather than updating by hand where possible. Claude Code itself is updated by the desktop app.

### Resources
Each VM reserves memory; 3 to 4 GB per VM covers Claude Code plus builds. Ballooning gives unused memory back, but not reliably. Plan how many VMs run at once from the host's RAM.

## Open questions

Settle these first; the design depends on them.
1. **Desktop SSH sessions, not documented:** whether Claude Code's own sandbox (bubblewrap) is on in a Linux SSH session, and whether Claude in Chrome and computer use stay available. Test with a throwaway VM.
2. **KVM on the host:** `ls -l /dev/kvm && lsmod | grep kvm` (in WSL: the Windows version, `nestedVirtualization` and systemd in WSL; whether virtiofs and libvirt networks behave as on Linux there).
3. **Warden on a libvirt bridge with rootless podman:** publishing the warden's ports on the bridge's host address only, and the firewall rule around it.
4. **Connectors:** which ones jailed sessions keep, or a separate account.
5. **Windows desktop app to a VM inside WSL:** whether the SSH connection reaches the VM through WSL's network (NAT or mirrored mode), or needs a `ProxyCommand` through `wsl.exe`.

## Criteria for the build

From the standards profile ([STANDARDS.md](STANDARDS.md)); proof in parentheses.
- No secret in the VM's environment, files, processes or sockets; the warden removes them from responses as in the container version (`cwe:CWE-200`; proof: `jail-verify` adapted for the VM, and a selftest with dummy secrets as in `test/selftest`).
- The VM reaches only the warden's ports; the host's other services and the internet are unreachable from it (`cwe:CWE-284`, compartmentalization; proof: selftest probes from inside the VM).
- SSH into the VM accepts only the cell-only key, no passwords; the warden's ports accept connections only from that VM's network (`cwe:CWE-306`; proof: selftest).
- The warden forwards only to allowlisted hosts and route upstreams, never to an address the VM chooses (`cwe:CWE-918`; proof: selftest with a blocked host and a host-network address).
- The global setup and the warden config are read-only from the VM; the secrets file and age key are never mounted into it (`cwe:CWE-732`; proof: `jail-verify`).
