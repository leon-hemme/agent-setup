"""Tests for the browser kind of the qa test environment: qa-container's browser mode and
browser-mcp, and the qa-web-tester guard hook. Podman is replaced by a stub that logs its
arguments, so nothing is built or started.

Run from this folder: python3 -m unittest
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QA_CONTAINER = ROOT / "skills" / "qa" / "qa-container"
GUARD = ROOT / "claude" / "hooks" / "qa-web-tester-guard.py"


def on_wsl():
    """qa-container also reads the kernel name, which a test can't override."""
    try:
        return "microsoft" in Path("/proc/sys/kernel/osrelease").read_text().lower()
    except OSError:
        return False


STUB = """#!/bin/sh
printf '%s\\n' "$*" >> "$PODMAN_LOG"
case "$1" in
    info) [ "${STUB_INFO:-ok}" = ok ] || { echo "Error: chmod /run/user/1000/libpod: read-only file system" >&2; exit 125; }
        [ -z "${STUB_WARN:-}" ] || echo 'level=warning msg="Using cgroups-v1 which is deprecated"' >&2
        echo "${STUB_ROOTLESS:-true} 5.6.0"; exit 0 ;;
esac
case "$1 $2" in
    "image inspect") echo "${STUB_IMAGE_LABEL:-}"; exit 0 ;;
    "secret exists") [ "${STUB_SECRET:-yes}" = yes ]; exit ;;
    "container exists") [ "${STUB_EXISTS:-no}" = yes ]; exit ;;
    "container inspect")
        case "$*" in
            *Running*) echo "${STUB_RUNNING:-true}" ;;
            *Created*) echo 1 ;;
        esac ;;
    "exec -i") exit 0 ;;
esac
case "$1" in
    exec)
        case "$*" in *"chromium --version"*) echo "${STUB_CHROMIUM:-Chromium 150.0.1 Arch Linux}" ;; esac ;;
esac
exit 0
"""

SS = """#!/bin/sh
# Prints the lines of $STUB_SS whose address ends in the asked port ("sport = :PORT").
port=${2##*:}
printf '%s\\n' "${STUB_SS:-}" | grep ":$port " || true
"""

WSLINFO = """#!/bin/sh
echo "${STUB_WSL_MODE:-nat}"
"""

LISTENING = "LISTEN 0 5 127.0.0.1:3000 0.0.0.0:*\nLISTEN 0 5 [::1]:5173 [::]:*"

QA_PAGES = """# QA

## Test environment
- **Kind:** `browser`
- **Test URL:** `https://sandbox.shop.test/`
- **Pages:** `https://sandbox.shop.test/*` `https://*.sandbox.shop.test/*`
- **Blocked URLs:** `https://shop.test/*` `https://sandbox.shop.test/admin/*`
"""

QA_BROWSER = """# QA

## Test environment
- **Kind:** `browser`
- **Test URL:** `http://localhost:3000/`
- **Allowed URLs:** `http://localhost:3000/*` `https://staging.example.test/*`
- **Ports:** `3000` `5173`
{auth}
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.root = self.dir / "shop"
        (self.root / "docs").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        bin_dir = self.dir / "bin"
        bin_dir.mkdir()
        for tool, text in (
            ("podman", STUB),
            ("ss", SS),
            ("pasta", "#!/bin/sh\n"),
            ("wslinfo", WSLINFO),
        ):
            stub = bin_dir / tool
            stub.write_text(text)
            stub.chmod(0o755)
        self.log = self.dir / "podman.log"
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "PODMAN_LOG": str(self.log),
            "STUB_SS": LISTENING,
        }
        for var in ("CLAUDE_PROJECT_DIR", "WSL_DISTRO_NAME"):
            self.env.pop(var, None)

    def tearDown(self):
        self.tmp.cleanup()

    def qa(self, text):
        (self.root / "docs" / "QA.md").write_text(text)

    def run_qa(self, *args, **env):
        return subprocess.run(
            [str(QA_CONTAINER), *args],
            cwd=self.root,
            env={**self.env, **env},
            capture_output=True,
            text=True,
            check=False,
        )

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def call(self, prefix):
        return [c for c in self.calls() if c.startswith(prefix)]


class BrowserStart(Base):
    def test_starts_isolated_with_only_the_media_folder(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = self.run_qa("start")
        self.assertEqual(out.returncode, 0, out.stderr)
        run = self.call("run ")[0]
        for opt in (
            "--network pasta:-T,3000,-T,5173",
            "--userns keep-id",
            "--cap-drop all",
            "--read-only",
            "--security-opt no-new-privileges",
            f"--volume {self.root}/qa/reports/media:/qa/out:rw",
            "localhost/qa-browser",
        ):
            self.assertIn(opt, run)
        self.assertEqual(run.count("--volume"), 1)
        self.assertNotIn("--secret", run)
        self.assertTrue((self.root / "qa" / "reports" / "media").is_dir())
        self.assertIn("Chromium 150", out.stdout)
        self.assertIn(
            "✓ allowed URLs, nothing else reachable: http://localhost:3000/* https://staging.example.test/*",
            out.stdout,
        )
        self.assertTrue(self.call("build --quiet --build-arg QA_CONTEXT="))
        self.assertIn("Next finding ID: Q-1", out.stdout)

    def test_refuses_without_allowed_urls(self):
        self.qa("# QA\n\n## Test environment\n- **Kind:** `browser`\n")
        out = self.run_qa("start")
        self.assertEqual(out.returncode, 1)
        self.assertIn("✗ docs/QA.md names no pages for the browser.", out.stdout)
        self.assertIn("not started", out.stderr)
        self.assertEqual(self.call("run "), [])

    def test_refuses_a_port_that_is_not_a_number(self):
        self.qa(QA_BROWSER.replace("`5173`", "`5173,-T,22`").format(auth=""))
        out = self.run_qa("start")
        self.assertEqual(out.returncode, 1)
        self.assertIn("must list port numbers", out.stdout)
        self.assertEqual(self.call("run "), [])

    def test_missing_secret_names_the_command_to_create_it(self):
        self.qa(QA_BROWSER.format(auth="- **Auth:** `staging.example.test` `qa-staging-auth`"))
        out = self.run_qa("start", STUB_SECRET="no")
        self.assertEqual(out.returncode, 1)
        self.assertIn("podman secret create qa-staging-auth -", out.stdout)
        self.assertEqual(self.call("run "), [])

    def test_auth_pipes_the_secret_into_the_setup(self):
        self.qa(QA_BROWSER.format(auth="- **Auth:** `staging.example.test` `qa-staging-auth`"))
        out = self.run_qa("start")
        self.assertEqual(out.returncode, 0, out.stderr)
        run = self.call("run ")[0]
        self.assertNotIn("--secret", run)
        self.assertNotIn("qa-staging-auth", run)
        self.assertTrue(
            self.call("secret inspect --showsecret --format {{.SecretData}} qa-staging-auth")
        )
        setup = self.call("exec -i qa-shop qa-browser-setup")
        self.assertEqual(setup, ["exec -i qa-shop qa-browser-setup --auth staging.example.test"])
        self.assertIn("answered for staging.example.test only", out.stdout)

    def test_old_chromium_removes_the_container(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = self.run_qa("start", "-force", STUB_CHROMIUM="Chromium 140.0.1", STUB_EXISTS="yes")
        self.assertEqual(out.returncode, 1)
        self.assertIn("Chromium 149 or newer", out.stderr)
        self.assertIn("podman rmi localhost/qa-browser", out.stderr)
        self.assertTrue(self.call("rm -f -t 0 qa-shop"))

    def test_unknown_kind_is_refused(self):
        self.qa("# QA\n\n## Test environment\n- **Kind:** `phone`\n")
        out = self.run_qa("start")
        self.assertEqual(out.returncode, 1)
        self.assertIn("use container or browser", out.stderr)

    def test_without_kind_it_stays_a_program_container(self):
        self.qa("# QA\n\n## Test environment\n- **Network:** none\n")
        out = self.run_qa("start")
        self.assertEqual(out.returncode, 1)
        self.assertIn("no qa/Containerfile", out.stderr)

    def test_stop_still_needs_a_saved_report(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = self.run_qa("stop", STUB_EXISTS="yes")
        self.assertEqual(out.returncode, 1)
        self.assertIn("no report of this test run", out.stderr)
        reports = self.root / "qa" / "reports"
        reports.mkdir(parents=True)
        (reports / "2026-12-07-checkout.md").write_text("Verdict: passed\n")
        out = self.run_qa("stop", STUB_EXISTS="yes")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(self.call("rm -f -t 0 qa-shop"))


class Checks(Base):
    def test_ready_project_passes_and_changes_nothing(self):
        self.qa(QA_BROWSER.format(auth="- **Auth:** `staging.example.test` `qa-staging-auth`"))
        out = self.run_qa("check")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn("✓ Podman 5.6.0, rootless", out.stdout)
        self.assertIn("✓ port 3000: the dev server listens on 127.0.0.1", out.stdout)
        self.assertIn("✓ port 5173: the dev server listens on ::1", out.stdout)
        self.assertIn("○ browser image localhost/qa-browser will be built", out.stdout)
        self.assertTrue(out.stdout.rstrip().endswith("Ready."))
        read_only = ("info ", "secret exists ", "image inspect ")
        for call in self.calls():
            self.assertTrue(call.startswith(read_only), call)
        self.assertFalse((self.root / "qa").exists())

    def test_each_problem_has_a_fix(self):
        self.qa("# QA\n\n## Test environment\n- **Kind:** `browser`\n- **Ports:** `3000` `4000`\n")
        out = self.run_qa("check", STUB_SS="")
        self.assertEqual(out.returncode, 1)
        lines = out.stdout.splitlines()
        bad = [i for i, line in enumerate(lines) if line.startswith("✗")]
        self.assertEqual(len(bad), 3, out.stdout)
        for i in bad:
            self.assertTrue(lines[i + 1].startswith("  fix: "), lines[i])
        self.assertIn("port 4000: nothing listens on it", out.stdout)
        self.assertIn("3 problems; fix them, then run 'qa-container check' again.", out.stdout)
        self.assertNotIn("\x1b[", out.stdout)

    def test_sandboxed_podman_says_where_to_run(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = self.run_qa("check", STUB_INFO="fail")
        self.assertEqual(out.returncode, 1)
        self.assertIn("fix: run qa-container outside the Bash sandbox", out.stdout)
        self.assertIn("1 problem; fix it", out.stdout)

    def test_podman_warning_on_stderr_is_ignored(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = self.run_qa("check", STUB_WARN="1")
        self.assertIn("✓ Podman 5.6.0, rootless", out.stdout)
        self.assertNotIn("runs as root", out.stdout)

    def test_rootful_podman_is_refused(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = self.run_qa("check", STUB_ROOTLESS="false")
        self.assertEqual(out.returncode, 1)
        self.assertIn("rootless", out.stdout)

    def test_up_to_date_image_is_not_rebuilt(self):
        self.qa(QA_BROWSER.format(auth=""))
        first = self.run_qa("start")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        label = self.call("build ")[0].split("QA_CONTEXT=")[1].split()[0]
        self.log.unlink()
        out = self.run_qa("start", "-force", STUB_IMAGE_LABEL=label, STUB_EXISTS="yes")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("✓ browser image localhost/qa-browser is up to date", out.stdout)
        self.assertEqual(self.call("build "), [])

    def test_dual_stack_listener_forwards_both(self):
        self.qa(QA_BROWSER.format(auth="").replace(" `5173`", ""))
        out = self.run_qa("start", STUB_SS="LISTEN 0 5 *:3000 *:*")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("--network pasta:-T,3000 ", self.call("run ")[0])

    @unittest.skipIf(on_wsl(), "this machine runs WSL")
    def test_no_wsl_lines_outside_wsl(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = self.run_qa("check")
        self.assertNotIn("WSL", out.stdout)

    def test_wsl_lines_in_wsl(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = self.run_qa("check", WSL_DISTRO_NAME="Ubuntu", STUB_WSL_MODE="nat")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn("✓ WSL: the project is in the Linux filesystem", out.stdout)
        self.assertIn("○ WSL networking: NAT. Run the dev server inside WSL", out.stdout)

    def test_wsl_mirrored_allows_a_server_on_windows(self):
        self.qa(QA_BROWSER.format(auth="").replace(" `5173`", ""))
        out = self.run_qa("start", WSL_DISTRO_NAME="Ubuntu", STUB_WSL_MODE="mirrored", STUB_SS="")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("○ port 3000: nothing listens inside WSL", out.stdout)
        self.assertIn("--network pasta:-T,3000 ", self.call("run ")[0])

    def test_wsl_nat_without_listener_is_a_problem(self):
        self.qa(QA_BROWSER.format(auth="").replace(" `5173`", ""))
        out = self.run_qa("check", WSL_DISTRO_NAME="Ubuntu", STUB_WSL_MODE="nat", STUB_SS="")
        self.assertEqual(out.returncode, 1)
        self.assertIn("✗ port 3000: nothing listens on it.", out.stdout)

    def test_program_container_check(self):
        self.qa("# QA\n\n## Test environment\n- **Network:** none\n")
        out = self.run_qa("check")
        self.assertEqual(out.returncode, 1)
        self.assertIn("✗ no qa/Containerfile", out.stdout)


class PagesMode(Base):
    def test_check_names_pages_and_blocked(self):
        self.qa(QA_PAGES)
        out = self.run_qa("check")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn(
            "✓ pages the browser may open: https://sandbox.shop.test/* https://*.sandbox.shop.test/*",
            out.stdout,
        )
        self.assertIn(
            "✓ never loaded: https://shop.test/* https://sandbox.shop.test/admin/*", out.stdout
        )

    def test_pages_without_blocked_is_a_problem(self):
        self.qa(QA_PAGES.replace("- **Blocked URLs:**", "- **Other:**"))
        out = self.run_qa("check")
        self.assertEqual(out.returncode, 1)
        self.assertIn("✗ docs/QA.md names pages but no blocked URLs", out.stdout)
        self.assertIn("fix: add '- **Blocked URLs:**' with at least the live site", out.stdout)

    def test_pages_and_allowed_together_is_a_problem(self):
        self.qa(QA_PAGES + "- **Allowed URLs:** `https://sandbox.shop.test/*`\n")
        out = self.run_qa("check")
        self.assertEqual(out.returncode, 1)
        self.assertIn("has both 'Pages' and 'Allowed URLs'", out.stdout)

    def test_a_value_that_is_no_pattern_is_counted(self):
        self.qa(QA_PAGES.replace("`https://shop.test/*`", "`shop.test`"))
        out = self.run_qa("check")
        self.assertEqual(out.returncode, 1)
        self.assertIn("'Blocked URLs:' has 'shop.test', which isn't a URL pattern.", out.stdout)
        self.assertIn("1 problem; fix it", out.stdout)

    def test_start_passes_the_pages_to_the_extension(self):
        self.qa(QA_PAGES)
        (self.root / "https:").mkdir()
        out = self.run_qa("start")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(
            self.call("exec -i qa-shop qa-browser-setup"),
            [
                (
                    "exec -i qa-shop qa-browser-setup --page https://sandbox.shop.test/*"
                    " --page https://*.sandbox.shop.test/*"
                )
            ],
        )
        self.assertIn("--network pasta ", self.call("run ")[0] + " ")
        self.assertIn(
            "Pages: https://sandbox.shop.test/* https://*.sandbox.shop.test/*", out.stdout
        )

    def test_mcp_blocks_the_blocked_urls_only(self):
        self.qa(QA_PAGES)
        out = self.run_qa("browser-mcp")
        self.assertEqual(out.returncode, 0, out.stderr)
        call = self.call("exec -i")[0]
        self.assertIn("--blockedUrlPattern https://shop.test/*", call)
        self.assertIn("--blockedUrlPattern https://sandbox.shop.test/admin/*", call)
        self.assertNotIn("--allowedUrlPattern", call)
        self.assertIn("--chromeArg=--load-extension=/tmp/qa-ext", call)

    def test_mcp_refuses_pages_without_blocked(self):
        self.qa(QA_PAGES.replace("- **Blocked URLs:**", "- **Other:**"))
        out = self.run_qa("browser-mcp")
        self.assertEqual(out.returncode, 1)
        self.assertIn("no blocked URLs", out.stderr)


class BrowserMcp(Base):
    def test_passes_patterns_unexpanded_and_the_privacy_flags(self):
        self.qa(QA_BROWSER.format(auth=""))
        (self.root / "http:").mkdir()
        out = self.run_qa("browser-mcp")
        self.assertEqual(out.returncode, 0, out.stderr)
        call = self.call("exec -i qa-shop chrome-devtools-mcp")[0]
        for opt in (
            "--headless",
            "--isolated",
            "--no-usage-statistics",
            "--no-performance-crux",
            "--redactNetworkHeaders",
            "--workspace /qa/out",
            "--allowedUrlPattern http://localhost:3000/*",
            "--allowedUrlPattern https://staging.example.test/*",
        ):
            self.assertIn(opt, call)
        self.assertIn("--chromeArg=--load-extension=/tmp/qa-ext", call)
        self.assertNotIn("--blockedUrlPattern", call)

    def test_localhost_maps_to_the_listening_family(self):
        self.qa(QA_BROWSER.format(auth="").replace(" `5173`", ""))
        out = self.run_qa("browser-mcp")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn(
            "--chromeArg=--host-resolver-rules=MAP localhost 127.0.0.1", self.call("exec -i")[0]
        )
        self.log.unlink()
        out = self.run_qa("browser-mcp", STUB_SS="LISTEN 0 5 [::1]:3000 [::]:*")
        self.assertIn(
            "--chromeArg=--host-resolver-rules=MAP localhost [::1]", self.call("exec -i")[0]
        )

    def test_no_mapping_for_both_families_or_mixed_ports(self):
        self.qa(QA_BROWSER.format(auth=""))
        self.run_qa("browser-mcp")
        self.assertNotIn("host-resolver-rules", self.call("exec -i")[0])
        out = self.run_qa("check")
        self.assertIn("○ the ports listen on different address families", out.stdout)
        self.log.unlink()
        self.qa(QA_BROWSER.format(auth="").replace(" `5173`", ""))
        self.run_qa("browser-mcp", STUB_SS="LISTEN 0 5 *:3000 *:*")
        self.assertNotIn("host-resolver-rules", self.call("exec -i")[0])

    def test_auth_loads_only_the_auth_extension(self):
        self.qa(QA_BROWSER.format(auth="- **Auth:** `staging.example.test` `qa-staging-auth`"))
        out = self.run_qa("browser-mcp")
        self.assertEqual(out.returncode, 0, out.stderr)
        call = self.call("exec -i")[0]
        self.assertIn("--chromeArg=--load-extension=/tmp/qa-ext", call)
        self.assertIn("--chromeArg=--disable-extensions-except=/tmp/qa-ext", call)
        self.assertNotIn("qa-staging-auth", call)

    def test_uses_the_project_dir_claude_code_gives(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = subprocess.run(
            [str(QA_CONTAINER), "browser-mcp"],
            cwd=self.dir,
            env={**self.env, "CLAUDE_PROJECT_DIR": str(self.root)},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(self.call("exec -i qa-shop"))

    def test_refuses_when_the_container_is_not_running(self):
        self.qa(QA_BROWSER.format(auth=""))
        out = self.run_qa("browser-mcp", STUB_RUNNING="false")
        self.assertEqual(out.returncode, 1)
        self.assertIn("qa-container start", out.stderr)
        self.assertEqual(self.call("exec -i"), [])

    def test_refuses_for_a_program_container(self):
        self.qa("# QA\n\n## Test environment\n- **Network:** none\n")
        out = self.run_qa("browser-mcp")
        self.assertEqual(out.returncode, 1)
        self.assertIn("Kind: browser", out.stderr)


class Guard(Base):
    def guard(self, tool, tool_input):
        data = {"tool_name": tool, "tool_input": tool_input, "cwd": str(self.root)}
        return subprocess.run(
            ["python3", str(GUARD)],
            input=json.dumps(data),
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def setUp(self):
        super().setUp()
        self.qa(QA_BROWSER.format(auth=""))

    def test_allowed_urls_open(self):
        for url in ("http://localhost:3000/", "https://staging.example.test/cart?x=1"):
            out = self.guard("mcp__qa-browser__navigate_page", {"type": "url", "url": url})
            self.assertEqual(out.returncode, 0, (url, out.stderr))
        out = self.guard("mcp__qa-browser__new_page", {"url": "http://localhost:3000/a"})
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_other_urls_are_blocked(self):
        for url in (
            "https://shop.example.test/",
            "http://localhost:3000.evil.test/",
            "http://localhost:8080/",
            "javascript:alert(1)",
            "file:///etc/passwd",
            "chrome-extension://abc/config.json",
        ):
            out = self.guard("mcp__qa-browser__navigate_page", {"url": url})
            self.assertEqual(out.returncode, 2, url)
            self.assertIn("is outside the pages docs/QA.md allows", out.stderr)

    def test_back_and_other_browser_tools_pass(self):
        out = self.guard("mcp__qa-browser__navigate_page", {"type": "back"})
        self.assertEqual(out.returncode, 0, out.stderr)
        out = self.guard("mcp__qa-browser__take_snapshot", {})
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_other_browser_servers_are_blocked(self):
        for tool in ("mcp__chrome-devtools__take_snapshot", "mcp__x_qa-browser__take_snapshot"):
            out = self.guard(tool, {})
            self.assertEqual(out.returncode, 2, tool)

    def test_reads_only_its_docs(self):
        out = self.guard("Read", {"file_path": str(self.root / "docs" / "QA.md")})
        self.assertEqual(out.returncode, 0, out.stderr)
        (self.root / "src").mkdir()
        (self.root / "src" / "app.js").write_text("x")
        out = self.guard("Read", {"file_path": str(self.root / "src" / "app.js")})
        self.assertEqual(out.returncode, 2)

    def test_reads_its_own_media_but_nothing_beside_it(self):
        media = self.root / "qa" / "reports" / "media"
        media.mkdir(parents=True)
        (media / "r-1.png").write_bytes(b"x")
        out = self.guard("Read", {"file_path": str(media / "r-1.png")})
        self.assertEqual(out.returncode, 0, out.stderr)
        out = self.guard("Read", {"file_path": str(media / ".." / ".." / ".." / "server.py")})
        self.assertEqual(out.returncode, 2)
        (self.root / "qa" / "reports" / "media-x").mkdir()
        out = self.guard("Read", {"file_path": str(self.root / "qa" / "reports" / "media-x" / "a")})
        self.assertEqual(out.returncode, 2)

    def test_other_tools_are_blocked(self):
        for tool in ("Bash", "Write", "Edit", "mcp__other__navigate_page"):
            out = self.guard(tool, {"command": "ls"})
            self.assertEqual(out.returncode, 2, tool)

    def test_host_wildcard_stays_in_the_host(self):
        self.qa("# QA\n- **Allowed URLs:** `https://*.shop.example/*`\n")
        for url, code in (
            ("https://sandbox.shop.example/", 0),
            ("https://cdn.shop.example/a.css", 0),
            ("https://evil.test/x.shop.example/", 2),
            ("https://sandbox.shop.example.evil.test/", 2),
            ("https://sandbox.shop.example:8443/", 2),
            ("http://sandbox.shop.example/", 2),
        ):
            out = self.guard("mcp__qa-browser__navigate_page", {"url": url})
            self.assertEqual(out.returncode, code, url)

    def test_pages_and_blocked_urls(self):
        self.qa(QA_PAGES)
        for url, code in (
            ("https://sandbox.shop.test/cart", 0),
            ("https://img.sandbox.shop.test/a.png", 0),
            ("https://sandbox.shop.test/admin/users", 2),
            ("https://shop.test/", 2),
            ("https://www.iana.org/", 2),
        ):
            out = self.guard("mcp__qa-browser__navigate_page", {"url": url})
            self.assertEqual(out.returncode, code, url)

    def test_without_allowed_urls_nothing_opens(self):
        self.qa("# QA\n")
        out = self.guard("mcp__qa-browser__navigate_page", {"url": "http://localhost:3000/"})
        self.assertEqual(out.returncode, 2)


if __name__ == "__main__":
    unittest.main()


class SamePatternRules(unittest.TestCase):
    """The extension's converter (patterns.js) and the guard read patterns the same way."""

    def test_js_and_guard_agree(self):
        import importlib.util
        import shutil

        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        spec = importlib.util.spec_from_file_location("guard", GUARD)
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        patterns = [
            "https://sandbox.shop.test/*",
            "https://*.shop.test:*/*",
            "http://localhost:8080/*",
        ]
        urls = [
            "https://sandbox.shop.test/",
            "https://sandbox.shop.test/a?b=1",
            "https://img.shop.test:8443/x.png",
            "https://evil.test/x.shop.test/",
            "https://sandbox.shop.test.evil.test/",
            "http://localhost:8080/signup",
            "http://localhost:8081/",
            "https://www.iana.org/",
        ]
        script = (
            "const { patternRegex } = require(process.argv[1]);"
            "const [ps, us] = JSON.parse(process.argv[2]);"
            "const rs = ps.map((p) => new RegExp(patternRegex(p), 'i'));"
            "console.log(JSON.stringify(us.map((u) => rs.some((r) => r.test(u)))));"
        )
        out = subprocess.run(
            [
                node,
                "-e",
                script,
                str(ROOT / "skills" / "qa" / "browser" / "patterns.js"),
                json.dumps([patterns, urls]),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        js = json.loads(out.stdout)
        py = [guard.url_allowed(u, patterns) for u in urls]
        self.assertEqual(js, py)
        self.assertEqual(py, [True, True, True, False, False, True, False, False])


class BrowserSetup(unittest.TestCase):
    """qa-browser-setup with its container paths moved into a temporary folder."""

    def setUp(self):
        import shutil

        self.node = shutil.which("node")
        if not self.node:
            self.skipTest("node is not installed")
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        src = ROOT / "skills" / "qa" / "browser"
        shutil.copytree(src / "extension", t / "opt" / "extension")
        shutil.copy(src / "patterns.js", t / "opt" / "patterns.js")
        text = (src / "browser-setup").read_text()
        text = text.replace("/opt/qa/extension", str(t / "opt" / "extension"))
        text = text.replace("/opt/qa/patterns.js", str(t / "opt" / "patterns.js"))
        text = text.replace("/tmp/qa-ext", str(t / "ext"))
        self.setup_script = t / "setup"
        self.setup_script.write_text(text)
        self.setup_script.chmod(0o755)
        self.config = t / "ext" / "config.json"

    def tearDown(self):
        self.tmp.cleanup()

    def run_setup(self, *args, stdin=""):
        return subprocess.run(
            [str(self.setup_script), *args],
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_auth_and_pages(self):
        out = self.run_setup(
            "--auth", "localhost:8080", "--page", "http://localhost:8080/*", stdin="tester:a:b\n"
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        config = json.loads(self.config.read_text())
        self.assertEqual(config["pages"], ["^http://localhost:8080/.*$"])
        self.assertEqual(
            config["auth"], {"host": "localhost:8080", "user": "tester", "pass": "a:b"}
        )
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("a:b", out.stdout + out.stderr)

    def test_pages_only(self):
        out = self.run_setup("--page", "https://*.shop.test/*")
        self.assertEqual(out.returncode, 0, out.stderr)
        config = json.loads(self.config.read_text())
        self.assertNotIn("auth", config)

    def test_bad_secret_and_bad_option(self):
        out = self.run_setup("--auth", "h", stdin="nocolon")
        self.assertEqual(out.returncode, 1)
        self.assertIn("user:password", out.stderr)
        out = self.run_setup("--bogus", "x")
        self.assertEqual(out.returncode, 2)
        self.assertIn("Usage:", out.stderr)
