"""
builder.py — Build Pipeline for WebToApp Studio
Bootstraps the environment, scaffolds a Capacitor project, patches native
sources, and drives npm / Gradle builds — all in a cancellable,
background-thread-friendly way.
"""

import json
import os
import platform
import plistlib
import re
import shutil
import subprocess
import traceback
import zipfile
from pathlib import Path

from env_bootstrap import EnvironmentBootstrapper
from icon_generator import generate_android_icons, generate_ios_icons
from templates import (
    get_android_manifest_permissions,
    get_android_styles_xml,
    get_build_ios_guide,
    get_capacitor_config,
    get_index_html,
    get_ios_plist_additions,
    get_main_activity_java,
    get_network_security_config,
    get_package_json,
    get_supports_screens_element,
)


# ──────────────────────────────────────────────────────────────
# Lightweight dependency probe (no installs)
# ──────────────────────────────────────────────────────────────

def _win_flags():
    return subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0


def check_dependencies():
    """Quick probe — returns a dict[str, dict] without installing anything."""
    _shell = platform.system() == "Windows"
    results = {}

    def _probe(cmd):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               stdin=subprocess.DEVNULL,
                               creationflags=_win_flags(),
                               shell=_shell, timeout=15)
            out = (r.stdout or r.stderr or "").strip().split("\n")[0]
            return r.returncode == 0 and bool(out), out
        except Exception:
            return False, ""

    ok, ver = _probe(["node", "--version"])
    results["node"] = {"installed": ok, "version": ver}

    ok, ver = _probe(["npm", "--version"])
    results["npm"] = {"installed": ok, "version": ver}

    ok, ver = _probe(["java", "-version"])
    results["java"] = {"installed": ok, "version": ver}

    ahome = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT", "")
    has_sdk = bool(ahome) and os.path.isdir(ahome)
    results["android_sdk"] = {"installed": has_sdk, "version": ahome if has_sdk else "", "path": ahome}

    return results


# ──────────────────────────────────────────────────────────────
# Builder
# ──────────────────────────────────────────────────────────────

class AppBuilder:
    """Full Website → Native-App conversion pipeline.

    Parameters
    ----------
    config : dict
        app_name, package_id, website_url, icon_path, theme_color,
        android (bool), ios (bool), orientation, cleartext (bool),
        pull_to_refresh (bool), back_navigation (bool), camera (bool),
        output_dir.
    log_callback : callable(str)
    progress_callback : callable(float)   0.0 … 1.0
    """

    def __init__(self, config, log_callback=None, progress_callback=None):
        self.config = config
        self.log = log_callback or print
        self.progress = progress_callback or (lambda _: None)
        self._cancelled = False
        self._process = None
        self._shell = platform.system() == "Windows"

        safe = re.sub(r"[^a-zA-Z0-9]", "_", config["app_name"]).lower()
        self.project_dir = os.path.join(config["output_dir"], f"{safe}_project")
        self.www_dir = os.path.join(self.project_dir, "www")
        self.out_android = os.path.join(config["output_dir"], "output", "android")
        self.out_ios = os.path.join(config["output_dir"], "output", "ios")
        self.apk_path = None          # set after successful APK build
        self.aab_path = None          # set after successful AAB build

    # ── helpers ───────────────────────────────────────────────

    def cancel(self):
        self._cancelled = True
        if self._process:
            try:
                self._process.terminate()
            except Exception:
                pass

    def _run(self, cmd, cwd=None):
        cwd = cwd or self.project_dir
        cmd_str = cmd if isinstance(cmd, str) else " ".join(cmd)
        self.log(f"$ {cmd_str}")
        try:
            self._process = subprocess.Popen(
                cmd, cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=_win_flags(),
                shell=self._shell, text=True, bufsize=1,
                encoding="utf-8", errors="replace",
            )
            for line in iter(self._process.stdout.readline, ""):
                if self._cancelled:
                    self._process.terminate()
                    return False
                s = line.rstrip()
                if s:
                    self.log(s)
            self._process.stdout.close()
            ret = self._process.wait()
            self._process = None
            if ret != 0:
                self.log(f"⚠  Command exited with code {ret}")
            return ret == 0
        except Exception as exc:
            self.log(f"Error: {exc}")
            self._process = None
            return False

    # ── public entry-point ────────────────────────────────────

    def build(self):
        """Run everything.  Returns ``True`` on success."""
        steps = [
            ("Setting up build environment", self._ensure_env),
            ("Creating project structure", self._create_project),
            ("Installing npm dependencies", self._npm_install),
        ]
        if self.config["android"]:
            steps += [
                ("Adding Android platform", self._add_android),
                ("Configuring Android project", self._configure_android),
                ("Syncing Android assets", self._sync_android),
                ("Building Android APK", self._build_android),
            ]
        if self.config.get("ios"):
            steps += [
                ("Adding iOS platform", self._add_ios),
                ("Configuring iOS project", self._configure_ios),
                ("Syncing iOS assets", self._sync_ios),
                ("Exporting iOS Xcode project", self._export_ios),
            ]

        total = len(steps)
        for idx, (name, fn) in enumerate(steps):
            if self._cancelled:
                self.log("\n🚫 Build cancelled.")
                return False
            self.log(f"\n{'━' * 60}")
            self.log(f"  Step {idx + 1}/{total}: {name}")
            self.log(f"{'━' * 60}\n")
            self.progress(idx / total)
            try:
                if not fn():
                    self.log(f"\n❌ FAILED: {name}")
                    self.log("Build aborted — check the log above.")
                    return False
            except Exception as exc:
                self.log(f"\n❌ EXCEPTION in '{name}':\n{exc}")
                self.log(traceback.format_exc())
                return False

        self.progress(1.0)
        self.log(f"\n{'━' * 60}")
        self.log("  ✅  BUILD COMPLETED SUCCESSFULLY!")
        self.log(f"{'━' * 60}\n")
        if self.apk_path:
            self.log(f"📱  APK → {self.apk_path}")
        if self.aab_path:
            self.log(f"📦  AAB → {self.aab_path}")
        if self.config.get("ios"):
            self.log(f"🍎  iOS → {self.out_ios}")
        return True

    # ── Step 0: environment bootstrap ─────────────────────────

    def _ensure_env(self):
        bs = EnvironmentBootstrapper(log_callback=self.log)
        return bs.ensure_ready()

    # ── Step 1: scaffold ──────────────────────────────────────

    def _create_project(self):
        if os.path.exists(self.project_dir):
            self.log("Removing previous project directory …")
            shutil.rmtree(self.project_dir, ignore_errors=True)

        os.makedirs(self.www_dir, exist_ok=True)
        os.makedirs(self.out_android, exist_ok=True)
        os.makedirs(self.out_ios, exist_ok=True)
        self.log("✓ Created project directories")

        # package.json
        with open(os.path.join(self.project_dir, "package.json"), "w",
                  encoding="utf-8") as fh:
            fh.write(get_package_json(
                self.config["app_name"],
                self.config["package_id"],
                include_android=self.config["android"],
                include_ios=self.config.get("ios", False),
            ))
        self.log("✓ Created package.json")

        orient_map = {
            "Auto / Responsive (All Screens)": "default",
            "Portrait": "portrait",
            "Landscape": "landscape",
        }
        orient = orient_map.get(self.config["orientation"], "default")
        with open(os.path.join(self.project_dir, "capacitor.config.json"), "w",
                  encoding="utf-8") as fh:
            fh.write(get_capacitor_config(
                app_name=self.config["app_name"],
                package_id=self.config["package_id"],
                website_url=self.config["website_url"],
                cleartext=self.config["cleartext"],
                theme_color=self.config["theme_color"],
                orientation=orient,
                pull_to_refresh=self.config.get("pull_to_refresh", True),
            ))
        self.log("✓ Created capacitor.config.json")

        with open(os.path.join(self.www_dir, "index.html"), "w",
                  encoding="utf-8") as fh:
            fh.write(get_index_html(
                self.config["app_name"],
                self.config["theme_color"],
                self.config["website_url"],
            ))
        self.log("✓ Created www/index.html (offline fallback)")
        return True

    # ── Step 2: npm install ───────────────────────────────────

    def _npm_install(self):
        self.log("Installing Capacitor packages (may take a few minutes) …\n")
        return self._run("npm install")

    # ── Android ───────────────────────────────────────────────

    def _add_android(self):
        return self._run("npx cap add android")

    def _configure_android(self):
        android_dir = os.path.join(self.project_dir, "android")
        app_dir = os.path.join(android_dir, "app")
        main_dir = os.path.join(app_dir, "src", "main")
        res_dir = os.path.join(main_dir, "res")

        # Icons
        icon = self.config.get("icon_path", "")
        if icon and os.path.isfile(icon):
            self.log("\nGenerating Android icons …")
            if not generate_android_icons(icon, res_dir, logger=self.log):
                self.log("⚠  Icon generation had errors — using defaults")
        else:
            self.log("⚠  No icon provided — using Capacitor defaults")

        # Manifest
        manifest = os.path.join(main_dir, "AndroidManifest.xml")
        if os.path.isfile(manifest):
            self.log("\nPatching AndroidManifest.xml …")
            self._patch_manifest(manifest)

        # MainActivity.java
        self.log("\nWriting custom MainActivity.java …")
        self._write_main_activity(main_dir)

        # styles.xml
        styles = os.path.join(res_dir, "values", "styles.xml")
        os.makedirs(os.path.dirname(styles), exist_ok=True)
        with open(styles, "w", encoding="utf-8") as fh:
            fh.write(get_android_styles_xml(self.config["theme_color"]))
        self.log("✓ styles.xml updated")

        # network security config
        if self.config["cleartext"]:
            xml_dir = os.path.join(res_dir, "xml")
            os.makedirs(xml_dir, exist_ok=True)
            with open(os.path.join(xml_dir, "network_security_config.xml"), "w",
                      encoding="utf-8") as fh:
                fh.write(get_network_security_config())
            self.log("✓ network_security_config.xml (cleartext HTTP)")

        # SwipeRefreshLayout
        if self.config.get("pull_to_refresh", True):
            self._add_swiperefresh_dep(app_dir)

        return True

    def _patch_manifest(self, path):
        with open(path, "r", encoding="utf-8") as fh:
            xml = fh.read()

        if "android.permission.CAMERA" not in xml:
            block = (
                get_android_manifest_permissions() + "\n\n"
                + get_supports_screens_element() + "\n\n    "
            )
            xml = xml.replace("<application", block + "<application", 1)
            self.log("  ✓ Permissions + supports-screens added")

        if "android:resizeableActivity" not in xml:
            xml = xml.replace(
                "<activity",
                '<activity\n            android:resizeableActivity="true"', 1)
            self.log("  ✓ resizeableActivity=true")

        if "android:configChanges" not in xml:
            xml = xml.replace(
                "<activity",
                '<activity\n            android:configChanges='
                '"orientation|screenSize|screenLayout|smallestScreenSize|keyboardHidden"', 1)
            self.log("  ✓ configChanges")

        if self.config["cleartext"] and "networkSecurityConfig" not in xml:
            xml = xml.replace(
                "<application",
                '<application\n        '
                'android:networkSecurityConfig="@xml/network_security_config"\n        '
                'android:usesCleartextTraffic="true"', 1)
            self.log("  ✓ cleartext traffic")

        orient = self.config.get("orientation", "Auto / Responsive (All Screens)")
        if orient == "Portrait" and "android:screenOrientation" not in xml:
            xml = xml.replace("<activity",
                              '<activity\n            android:screenOrientation="portrait"', 1)
        elif orient == "Landscape" and "android:screenOrientation" not in xml:
            xml = xml.replace("<activity",
                              '<activity\n            android:screenOrientation="landscape"', 1)

        with open(path, "w", encoding="utf-8") as fh:
            fh.write(xml)
        self.log("  ✓ AndroidManifest.xml saved")

    def _write_main_activity(self, main_dir):
        pkg_path = self.config["package_id"].replace(".", os.sep)
        java_dir = os.path.join(main_dir, "java", pkg_path)
        if not os.path.isdir(java_dir):
            for root, _dirs, files in os.walk(os.path.join(main_dir, "java")):
                if "MainActivity.java" in files:
                    java_dir = root
                    break
        os.makedirs(java_dir, exist_ok=True)

        camera = self.config.get("camera", True)
        content = get_main_activity_java(
            self.config["package_id"],
            enable_pull_to_refresh=self.config.get("pull_to_refresh", True),
            enable_back_navigation=self.config.get("back_navigation", True),
        )
        with open(os.path.join(java_dir, "MainActivity.java"), "w",
                  encoding="utf-8") as fh:
            fh.write(content)
        self.log("  ✓ MainActivity.java")

    def _add_swiperefresh_dep(self, app_dir):
        gradle = os.path.join(app_dir, "build.gradle")
        if not os.path.isfile(gradle):
            return
        with open(gradle, "r", encoding="utf-8") as fh:
            text = fh.read()
        if "swiperefreshlayout" not in text:
            dep = "    implementation 'androidx.swiperefreshlayout:swiperefreshlayout:1.1.0'"
            text = text.replace("dependencies {", "dependencies {\n" + dep, 1)
            with open(gradle, "w", encoding="utf-8") as fh:
                fh.write(text)
            self.log("  ✓ SwipeRefreshLayout dependency added")

    def _sync_android(self):
        return self._run("npx cap sync android")

    def _build_android(self):
        android_dir = os.path.join(self.project_dir, "android")
        gradle = "gradlew.bat" if platform.system() == "Windows" else "./gradlew"
        if platform.system() != "Windows":
            gp = os.path.join(android_dir, "gradlew")
            if os.path.isfile(gp):
                os.chmod(gp, 0o755)

        # Debug APK
        self.log("\n🔨 Building debug APK …\n")
        apk_ok = self._run(f"{gradle} assembleDebug", cwd=android_dir)
        if apk_ok:
            src = os.path.join(android_dir, "app", "build", "outputs",
                               "apk", "debug", "app-debug.apk")
            if os.path.isfile(src):
                safe = re.sub(r"[^a-zA-Z0-9]", "_", self.config["app_name"])
                dst = os.path.join(self.out_android, f"{safe}-debug.apk")
                shutil.copy2(src, dst)
                self.apk_path = dst
                mb = os.path.getsize(dst) / (1024 * 1024)
                self.log(f"\n✅ APK → {dst}  ({mb:.1f} MB)")
            else:
                self.log(f"⚠  APK not at expected path: {src}")

        # AAB (may fail without signing — OK)
        self.log("\n🔨 Building release AAB …\n")
        aab_ok = self._run(f"{gradle} bundleRelease", cwd=android_dir)
        if aab_ok:
            src = os.path.join(android_dir, "app", "build", "outputs",
                               "bundle", "release", "app-release.aab")
            if os.path.isfile(src):
                safe = re.sub(r"[^a-zA-Z0-9]", "_", self.config["app_name"])
                dst = os.path.join(self.out_android, f"{safe}-release.aab")
                shutil.copy2(src, dst)
                self.aab_path = dst
                mb = os.path.getsize(dst) / (1024 * 1024)
                self.log(f"\n✅ AAB → {dst}  ({mb:.1f} MB)")
        else:
            self.log("⚠  AAB skipped (unsigned — normal for debug builds)")

        return apk_ok

    # ── iOS ───────────────────────────────────────────────────

    def _add_ios(self):
        ok = self._run("npx cap add ios")
        if not ok and os.path.isdir(os.path.join(self.project_dir, "ios")):
            self.log("⚠  iOS platform added — CocoaPods unavailable on Windows (expected)")
            return True
        return ok

    def _configure_ios(self):
        app_dir = os.path.join(self.project_dir, "ios", "App", "App")
        icon = self.config.get("icon_path", "")
        if icon and os.path.isfile(icon):
            self.log("\nGenerating iOS icons …")
            asset_dir = os.path.join(app_dir, "Assets.xcassets", "AppIcon.appiconset")
            generate_ios_icons(icon, asset_dir, logger=self.log)

        plist_path = os.path.join(app_dir, "Info.plist")
        if os.path.isfile(plist_path):
            self.log("\nPatching Info.plist …")
            self._patch_plist(plist_path)
        return True

    def _patch_plist(self, path):
        try:
            with open(path, "rb") as fh:
                plist = plistlib.load(fh)
            orient_map = {
                "Auto / Responsive (All Screens)": "default",
                "Portrait": "portrait", "Landscape": "landscape",
            }
            orient = orient_map.get(self.config.get("orientation", ""), "default")
            for k, v in get_ios_plist_additions(orient).items():
                plist[k] = v
                self.log(f"  ✓ {k}")
            with open(path, "wb") as fh:
                plistlib.dump(plist, fh)
            self.log("  ✓ Info.plist saved")
        except Exception as exc:
            self.log(f"  ⚠ Plist error: {exc}")

    def _sync_ios(self):
        ok = self._run("npx cap sync ios")
        if not ok and os.path.isdir(os.path.join(self.project_dir, "ios")):
            self.log("⚠  iOS sync warnings (CocoaPods — expected on Windows)")
            return True
        return ok

    def _export_ios(self):
        ios_dir = os.path.join(self.project_dir, "ios")
        if not os.path.isdir(ios_dir):
            self.log("❌ ios/ not found")
            return False

        safe = re.sub(r"[^a-zA-Z0-9]", "_", self.config["app_name"])
        zip_path = os.path.join(self.out_ios, f"{safe}-iOS-XcodeProject.zip")
        self.log(f"Archiving iOS project …")
        skip = {"build", "DerivedData", ".build", "Pods", "node_modules", ".git"}
        try:
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for root, dirs, files in os.walk(ios_dir):
                    dirs[:] = [d for d in dirs if d not in skip]
                    for f in files:
                        fp = os.path.join(root, f)
                        zf.write(fp, os.path.relpath(fp, self.project_dir))
            mb = os.path.getsize(zip_path) / (1024 * 1024)
            self.log(f"✅ Xcode project → {zip_path}  ({mb:.1f} MB)")
        except Exception as exc:
            self.log(f"❌ Archive failed: {exc}")
            return False

        guide = os.path.join(self.out_ios, "BUILD_IOS.md")
        with open(guide, "w", encoding="utf-8") as fh:
            fh.write(get_build_ios_guide(self.config["app_name"]))
        self.log("✓ BUILD_IOS.md")
        return True
