"""Regression tests for phone install/run shell scripts.

Covers the 2026-12-14 on-device failures:
- install_mt5.sh died with "container 'ubuntu' already exists"
  because proot-distro 5.x moved the rootfs layout
  (containers/<name>/rootfs) and the script only checked the old
  installed-rootfs/ path.
- run.sh never offered a GitHub-token prompt after first run
  (login step skipped when config exists), so takeover could not
  be enabled. gh_token_prompt.sh now asks whenever the token is
  missing.
"""

import json
import os
import pty
import select
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
RUN_SH = REPO / "run.sh"
INSTALL_MT5 = REPO / "phone-ta" / "install_mt5.sh"
INSTALL_BRIDGE = REPO / "phone-ta" / "install_bridge.sh"
GH_PROMPT = REPO / "phone-ta" / "gh_token_prompt.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None, reason="bash required")


@pytest.mark.parametrize("script", [RUN_SH, INSTALL_MT5, INSTALL_BRIDGE,
                                    GH_PROMPT])
def test_shell_syntax(script):
    r = subprocess.run(["bash", "-n", str(script)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_run_sh_knows_both_proot_layouts():
    text = RUN_SH.read_text()
    assert "installed-rootfs/ubuntu" in text
    assert "containers/ubuntu/rootfs" in text


# ------------------------------------------------------------------
# install_mt5.sh container handling (stubbed pkg / proot-distro)
# ------------------------------------------------------------------

PROOT_STUB = """#!/bin/bash
echo "$@" >> "$STUB_LOG"
case "$1" in
  install) exit "${INSTALL_RC:-0}" ;;
  list) [ "${LIST_HAS_UBUNTU:-0}" = "1" ] && echo "ubuntu"; exit 0 ;;
  login) exit 0 ;;
  *) exit 0 ;;
esac
"""

PKG_STUB = "#!/bin/bash\nexit 0\n"


def _run_install_mt5(tmp_path, *, layout=None, install_rc=0,
                     list_has_ubuntu=False):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "proot-distro").write_text(PROOT_STUB)
    (bindir / "pkg").write_text(PKG_STUB)
    for p in bindir.iterdir():
        p.chmod(0o755)
    prefix = tmp_path / "prefix"
    if layout == "containers":
        (prefix / "var/lib/proot-distro/containers/ubuntu/rootfs"
         ).mkdir(parents=True)
    elif layout == "installed-rootfs":
        (prefix / "var/lib/proot-distro/installed-rootfs/ubuntu"
         ).mkdir(parents=True)
    home = tmp_path / "home"
    home.mkdir()
    log = tmp_path / "stub.log"
    env = dict(os.environ)
    env.update({
        "PATH": f"{bindir}:{env['PATH']}",
        "PREFIX": str(prefix),
        "HOME": str(home),
        "STUB_LOG": str(log),
        "INSTALL_RC": str(install_rc),
        "LIST_HAS_UBUNTU": "1" if list_has_ubuntu else "0",
    })
    r = subprocess.run(["bash", str(INSTALL_MT5)], env=env,
                       capture_output=True, text=True, timeout=60)
    calls = log.read_text() if log.exists() else ""
    return r, calls


def test_install_mt5_skips_install_when_containers_layout_exists(tmp_path):
    r, calls = _run_install_mt5(tmp_path, layout="containers")
    assert r.returncode == 0, r.stderr
    assert "install ubuntu" not in calls
    assert "đã tồn tại" in r.stdout


def test_install_mt5_skips_install_when_old_layout_exists(tmp_path):
    r, calls = _run_install_mt5(tmp_path, layout="installed-rootfs")
    assert r.returncode == 0, r.stderr
    assert "install ubuntu" not in calls


def test_install_mt5_fresh_install(tmp_path):
    r, calls = _run_install_mt5(tmp_path, install_rc=0)
    assert r.returncode == 0, r.stderr
    assert "install ubuntu" in calls


def test_install_mt5_already_exists_error_recovers(tmp_path):
    # install fails (already exists) but list shows the container:
    # script must continue, not die — the exact on-device failure.
    r, calls = _run_install_mt5(tmp_path, install_rc=1,
                                list_has_ubuntu=True)
    assert r.returncode == 0, r.stderr
    assert "đã tồn tại" in r.stdout


def test_install_mt5_real_install_failure_exits(tmp_path):
    r, calls = _run_install_mt5(tmp_path, install_rc=1,
                                list_has_ubuntu=False)
    assert r.returncode == 1


# ------------------------------------------------------------------
# gh_token_prompt.sh
# ------------------------------------------------------------------

def _setup_prompt(tmp_path, cfg):
    work = tmp_path / "phone-ta"
    work.mkdir()
    shutil.copy(GH_PROMPT, work / "gh_token_prompt.sh")
    (work / "config.json").write_text(json.dumps(cfg))
    return work


def _run_prompt_pty(work, feed):
    """Run the prompt under a pty (script requires a tty)."""
    master, slave = pty.openpty()
    proc = subprocess.Popen(
        ["bash", "gh_token_prompt.sh"], cwd=work,
        stdin=slave, stdout=slave, stderr=slave, close_fds=True)
    os.close(slave)
    out = b""
    fed = False
    while True:
        r, _, _ = select.select([master], [], [], 10)
        if not r:
            proc.kill()
            raise AssertionError("prompt timed out; output: "
                                 + out.decode(errors="replace"))
        try:
            chunk = os.read(master, 4096)
        except OSError:
            break
        if not chunk:
            break
        out += chunk
        if not fed and feed is not None:
            os.write(master, feed.encode() + b"\n")
            fed = True
        if proc.poll() is not None:
            # drain remaining
            try:
                while True:
                    chunk = os.read(master, 4096)
                    if not chunk:
                        break
                    out += chunk
            except OSError:
                pass
            break
    proc.wait(timeout=10)
    os.close(master)
    return proc.returncode, out.decode(errors="replace")


def test_gh_prompt_saves_token(tmp_path):
    work = _setup_prompt(tmp_path, {"telegram_bot_token": "x"})
    rc, out = _run_prompt_pty(work, "ghp_testtoken123")
    assert rc == 0
    cfg = json.loads((work / "config.json").read_text())
    assert cfg["github_token"] == "ghp_testtoken123"
    assert cfg["telegram_bot_token"] == "x"
    mode = stat.S_IMODE((work / "config.json").stat().st_mode)
    assert mode == 0o600
    assert "ghp_testtoken123" not in out  # hidden input, never echoed


def test_gh_prompt_enter_skips(tmp_path):
    work = _setup_prompt(tmp_path, {})
    rc, out = _run_prompt_pty(work, "")
    assert rc == 0
    cfg = json.loads((work / "config.json").read_text())
    assert not cfg.get("github_token")


def test_gh_prompt_silent_when_token_present(tmp_path):
    work = _setup_prompt(tmp_path, {"github_token": "ghp_existing"})
    rc, out = _run_prompt_pty(work, None)
    assert rc == 0
    assert "GitHub token (gõ ẩn" not in out


def test_gh_prompt_skips_without_tty(tmp_path):
    work = _setup_prompt(tmp_path, {})
    r = subprocess.run(["bash", "gh_token_prompt.sh"], cwd=work,
                       input="ghp_should_not_be_read\n",
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0
    cfg = json.loads((work / "config.json").read_text())
    assert not cfg.get("github_token")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))


def test_execmod_shim_built_and_wired():
    """Android SELinux blocks execmod: wineboot died 2026-12-14
    with map_image_into_view noexec on ntdll.dll. install_mt5.sh
    must build the LD_PRELOAD shim (step 2b) and every Wine
    environment (install step 3, mt5.sh, bridge installs and
    mt5bridge.sh) must preload it."""
    mt5 = (REPO / "phone-ta" / "install_mt5.sh").read_text(
        encoding="utf-8")
    bridge = (REPO / "phone-ta" / "install_bridge.sh").read_text(
        encoding="utf-8")
    assert "dx10-execmod-shim.c" in mt5
    assert "gcc -shared -fPIC" in mt5
    assert "/usr/local/lib/dx10-execmod-shim.so" in mt5
    assert mt5.count("LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so") >= 2
    assert bridge.count(
        "LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so") >= 3


def test_bridge_launcher_keeps_proot_session_alive():
    """proot kills tracees when the login session exits, so
    mt5bridge.sh must run bridge_server.py in the FOREGROUND
    (real failure 2026-12-14: script reported started, port
    18812 refused). Backgrounding it inside the session and
    exiting kills the bridge."""
    bridge = (REPO / "phone-ta" / "install_bridge.sh").read_text(
        encoding="utf-8")
    assert 'wine python "C:\\\\bridge_server.py"' in bridge
    assert 'pgrep -f bridge_server.py >/dev/null || (wine python' \
        not in bridge


def test_mt5bridge_clears_stale_x_lock():
    """Stale /tmp/.X55-lock makes Xvfb refuse to start;
    terminal64 then exits via nodrv_CreateWindow
    (2026-12-15 debug log). mt5bridge.sh must clear the
    lock and wait for the X socket."""
    bridge = (REPO / "phone-ta" / "install_bridge.sh").read_text(
        encoding="utf-8")
    assert "pgrep Xvfb >/dev/null || rm -f /tmp/.X55-lock" in bridge
    assert "[ -S /tmp/.X11-unix/X55 ]" in bridge
