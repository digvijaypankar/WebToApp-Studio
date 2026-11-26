"""
env_bootstrap.py — Zero-Setup Environment Bootstrapper for WebToApp Studio
Automatically installs Node.js, JDK 17, and Android SDK on Windows
so the end-user never touches a terminal.
"""

import glob
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

# ──────────────────────────────────────────────────────────────
# Constants
# ──────────────────────────────────────────────────────────────

# Latest command-line tools from
# https://developer.android.com/studio#command-line-tools-only
_CMDLINE_TOOLS_URL = (
    "https://dl.google.com/android/repository/"
    "commandlinetools-win-11076708_latest.zip"
)

_SDK_PACKAGES = [
    "platform-tools",
    "platforms;android-35",
    "build-tools;35.0.0",
]

_WINGET_NODE = (
    "winget install --id OpenJS.NodeJS.LTS --exact --silent "
    "--accept-package-agreements --accept-source-agreements"
)
_WINGET_JDK = (
    "winget install --id EclipseAdoptium.Temurin.17.JDK --exact --silent "
    "--accept-package-agreements --accept-source-agreements"
)


# ──────────────────────────────────────────────────────────────
# Bootstrapper
# ──────────────────────────────────────────────────────────────

class EnvironmentBootstrapper:
    """Check, install, and configure every build prerequisite."""

    def __init__(self, log_callback=None):
        self.log = log_callback or print

    # ── public ────────────────────────────────────────────────

    def ensure_ready(self):
        """Return *True* when node, npm, java, and ANDROID_HOME are usable
        inside the **current process** (no terminal restart needed)."""
        self.log("━" * 60)
        self.log("  Environment Setup")
        self.log("━" * 60 + "\n")

        ok = True
        ok = self._ensure_node() and ok
        ok = self._ensure_java() and ok
        ok = self._ensure_android_sdk() and ok

        if ok:
            self.log("\n✅ All prerequisites are ready.\n")
        else:
            self.log("\n❌ Some prerequisites could not be installed — see above.\n")
        return ok

    # ── node / npm ────────────────────────────────────────────

    def _ensure_node(self):
        self.log("🔍  Checking Node.js …")
        found, ver = self._probe(["node", "--version"])
        if found:
            self.log(f"  ✓ Node.js {ver}")
            return True

        self.log("  ⚠  Node.js not found — installing via winget …")
        if not self._has_winget():
            return False
        if not self._stream_cmd(_WINGET_NODE):
            self.log("  ❌ winget install failed for Node.js")
            self.log("     Install manually from https://nodejs.org")
            return False

        # Locate the freshly installed binary
        node_dir = r"C:\Program Files\nodejs"
        if os.path.isfile(os.path.join(node_dir, "node.exe")):
            self._add_to_path(node_dir)
            self.log(f"  ✓ Node.js installed → {node_dir}")
            return True

        self.log("  ❌ Could not locate node.exe after install")
        return False

    # ── java / JDK ────────────────────────────────────────────

    def _ensure_java(self):
        self.log("🔍  Checking Java JDK …")

        # Already on PATH?
        java_home = os.environ.get("JAVA_HOME", "")
        if java_home and os.path.isfile(os.path.join(java_home, "bin", "java.exe")):
            self.log(f"  ✓ JAVA_HOME = {java_home}")
            return True

        found, ver = self._probe(["java", "-version"])
        if found:
            # java works but JAVA_HOME may not be set — try to find it
            jh = self._find_java_home()
            if jh:
                self._set_env("JAVA_HOME", jh)
                self._add_to_path(os.path.join(jh, "bin"))
                self.log(f"  ✓ JAVA_HOME set → {jh}")
            else:
                self.log(f"  ✓ java on PATH ({ver}), JAVA_HOME not set but proceeding")
            return True

        self.log("  ⚠  Java JDK not found — installing Adoptium JDK 17 via winget …")
        if not self._has_winget():
            return False
        if not self._stream_cmd(_WINGET_JDK):
            self.log("  ❌ winget install failed for JDK 17")
            self.log("     Install manually from https://adoptium.net")
            return False

        # Locate installed JDK
        jh = self._find_java_home()
        if jh:
            self._set_env("JAVA_HOME", jh)
            self._add_to_path(os.path.join(jh, "bin"))
            self.log(f"  ✓ JDK 17 installed → {jh}")
            return True

        self.log("  ❌ Could not locate JDK after install")
        return False

    def _find_java_home(self):
        """Search well-known install dirs for a JDK 17+ home."""
        patterns = [
            r"C:\Program Files\Eclipse Adoptium\jdk-17*",
            r"C:\Program Files\Eclipse Adoptium\jdk-21*",
            r"C:\Program Files\Java\jdk-17*",
            r"C:\Program Files\Java\jdk-21*",
            r"C:\Program Files\Microsoft\jdk-17*",
            r"C:\Program Files\Zulu\zulu-17*",
        ]
        for pat in patterns:
            for p in sorted(glob.glob(pat), reverse=True):
                if os.path.isfile(os.path.join(p, "bin", "java.exe")):
                    return p
        return None

    # ── Android SDK ───────────────────────────────────────────

    def _ensure_android_sdk(self):
        self.log("🔍  Checking Android SDK …")

        ahome = (
            os.environ.get("ANDROID_HOME")
            or os.environ.get("ANDROID_SDK_ROOT", "")
        )

        # Quick sanity: does sdkmanager exist?
        if ahome and os.path.isdir(ahome):
            if self._sdk_has_build_tools(ahome):
                self.log(f"  ✓ ANDROID_HOME = {ahome}")
                self._set_env("ANDROID_HOME", ahome)  # ensure current process
                self._add_to_path(os.path.join(ahome, "platform-tools"))
                return True

        # Need to install / complete the SDK
        ahome = self._pick_android_home()
        self.log(f"  ⚠  Android SDK missing or incomplete — setting up at {ahome}")

        if not self._download_cmdline_tools(ahome):
            return False
        if not self._accept_licenses(ahome):
            return False
        if not self._install_sdk_packages(ahome):
            return False

        self._set_env("ANDROID_HOME", ahome)
        self._add_to_path(os.path.join(ahome, "platform-tools"))
        self._add_to_path(os.path.join(ahome, "cmdline-tools", "latest", "bin"))
        self._persist_env("ANDROID_HOME", ahome)
        self.log(f"  ✓ Android SDK ready at {ahome}")
        return True

    def _pick_android_home(self):
        """Choose where to install the SDK."""
        existing = (
            os.environ.get("ANDROID_HOME")
            or os.environ.get("ANDROID_SDK_ROOT", "")
        )
        if existing:
            return existing

        primary = r"C:\Android"
        try:
            os.makedirs(primary, exist_ok=True)
            # Quick write-test
            probe = os.path.join(primary, ".probe")
            Path(probe).write_text("ok")
            os.remove(probe)
            return primary
        except (PermissionError, OSError):
            fallback = os.path.join(
                os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                "Android", "Sdk",
            )
            os.makedirs(fallback, exist_ok=True)
            self.log(f"  ⚠  Cannot write to {primary} — using {fallback}")
            return fallback

    def _sdk_has_build_tools(self, ahome):
        bt = os.path.join(ahome, "build-tools")
        return os.path.isdir(bt) and bool(os.listdir(bt))

    def _download_cmdline_tools(self, ahome):
        dst_dir = os.path.join(ahome, "cmdline-tools", "latest")
        sdkmgr = os.path.join(dst_dir, "bin", "sdkmanager.bat")

        if os.path.isfile(sdkmgr):
            self.log("  ✓ Command-line tools already present")
            return True

        self.log("  Downloading Android command-line tools …")
        tmp = tempfile.mkdtemp(prefix="webtoapp_sdk_")
        zip_path = os.path.join(tmp, "cmdline-tools.zip")

        try:
            self._download(
                _CMDLINE_TOOLS_URL, zip_path,
                label="  command-line tools",
            )
        except Exception as exc:
            self.log(f"  ❌ Download failed: {exc}")
            self.log(f"     URL: {_CMDLINE_TOOLS_URL}")
            self.log("     Download manually from https://developer.android.com/studio#command-line-tools-only")
            return False

        # Extract
        self.log("  Extracting …")
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(tmp)
        except zipfile.BadZipFile:
            self.log("  ❌ Downloaded file is not a valid ZIP")
            return False

        # Move cmdline-tools/ → …/latest/
        src = os.path.join(tmp, "cmdline-tools")
        if not os.path.isdir(src):
            self.log("  ❌ Expected 'cmdline-tools/' folder inside ZIP")
            return False

        if os.path.exists(dst_dir):
            shutil.rmtree(dst_dir, ignore_errors=True)
        os.makedirs(os.path.dirname(dst_dir), exist_ok=True)
        shutil.move(src, dst_dir)
        shutil.rmtree(tmp, ignore_errors=True)

        if os.path.isfile(sdkmgr):
            self.log("  ✓ Command-line tools extracted")
            return True

        self.log("  ❌ sdkmanager.bat not found after extraction")
        return False

    def _accept_licenses(self, ahome):
        self.log("  Accepting SDK licenses …")
        sdkmgr = os.path.join(
            ahome, "cmdline-tools", "latest", "bin", "sdkmanager.bat",
        )
        try:
            proc = subprocess.Popen(
                [sdkmgr, "--licenses"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True, shell=True,
                env=self._sdk_env(ahome),
            )
            out, _ = proc.communicate(input="y\n" * 30, timeout=120)
            for line in out.splitlines():
                stripped = line.strip()
                if stripped:
                    self.log(f"    {stripped}")
            self.log("  ✓ Licenses accepted")
            return True
        except Exception as exc:
            self.log(f"  ⚠  License acceptance had issues: {exc}")
            return True  # non-fatal — may already be accepted

    def _install_sdk_packages(self, ahome):
        self.log("  Installing SDK packages (this may take several minutes) …")
        sdkmgr = os.path.join(
            ahome, "cmdline-tools", "latest", "bin", "sdkmanager.bat",
        )
        cmd = f'"{sdkmgr}" ' + " ".join(f'"{p}"' for p in _SDK_PACKAGES)
        ok = self._stream_cmd(cmd, env=self._sdk_env(ahome))
        if ok:
            self.log("  ✓ SDK packages installed")
        else:
            self.log("  ❌ SDK package install failed — check log above")
        return ok

    def _sdk_env(self, ahome):
        env = os.environ.copy()
        env["ANDROID_HOME"] = ahome
        env["ANDROID_SDK_ROOT"] = ahome
        java_home = os.environ.get("JAVA_HOME", "")
        if java_home:
            env["JAVA_HOME"] = java_home
        return env

    # ── utilities ─────────────────────────────────────────────

    def _probe(self, cmd):
        flags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
        try:
            r = subprocess.run(
                cmd, capture_output=True, text=True,
                stdin=subprocess.DEVNULL,
                creationflags=flags,
                shell=True, timeout=15,
            )
            out = (r.stdout or r.stderr or "").strip().split("\n")[0]
            return r.returncode == 0 and bool(out), out
        except Exception:
            return False, ""

    def _has_winget(self):
        ok, ver = self._probe(["winget", "--version"])
        if not ok:
            self.log("  ❌ winget is not available.")
            self.log("     On Windows 11 it is built-in.")
            self.log("     On Windows 10, install 'App Installer' from the Microsoft Store.")
        return ok

    def _stream_cmd(self, cmd, cwd=None, env=None):
        """Run *cmd* via shell, streaming output to log. Returns success."""
        self.log(f"  $ {cmd}")
        flags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
        try:
            proc = subprocess.Popen(
                cmd, cwd=cwd, env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=flags,
                shell=True, text=True, bufsize=1,
                encoding="utf-8", errors="replace",
            )
            for line in iter(proc.stdout.readline, ""):
                stripped = line.rstrip()
                if stripped:
                    self.log(f"    {stripped}")
            proc.stdout.close()
            return proc.wait() == 0
        except Exception as exc:
            self.log(f"    Error: {exc}")
            return False

    def _download(self, url, dest, label="Downloading"):
        """Download with 10 %-step progress."""
        last_pct = -1

        def _hook(count, block, total):
            nonlocal last_pct
            if total <= 0:
                return
            pct = min(100, count * block * 100 // total)
            step = pct // 10 * 10
            if step != last_pct and step > last_pct:
                mb = count * block / (1024 * 1024)
                total_mb = total / (1024 * 1024)
                self.log(f"  {label}: {step}%  ({mb:.0f} / {total_mb:.0f} MB)")
                last_pct = step

        urllib.request.urlretrieve(url, dest, reporthook=_hook)

    def _add_to_path(self, directory):
        """Prepend *directory* to the current process PATH."""
        cur = os.environ.get("PATH", "")
        if directory.lower() not in cur.lower():
            os.environ["PATH"] = directory + os.pathsep + cur

    def _set_env(self, key, value):
        """Set an env var for the current process."""
        os.environ[key] = value

    def _persist_env(self, key, value):
        """Persist an env var via setx (user scope)."""
        try:
            subprocess.run(
                ["setx", key, value],
                capture_output=True, text=True, shell=True, timeout=10,
            )
            self.log(f"  ✓ {key} persisted for future sessions")
        except Exception:
            self.log(f"  ⚠  Could not persist {key} via setx — set it manually")
