"""
templates.py — Template Generators for WebToApp Studio
Produces all scaffolding files: package.json, capacitor.config.json,
www/index.html, Android patches, iOS plist additions, and documentation.
"""

import json


# ──────────────────────────────────────────────────────────────
# NPM / Capacitor config
# ──────────────────────────────────────────────────────────────

def get_package_json(app_name, package_id, include_android=True, include_ios=True):
    """Return a complete package.json string."""
    safe_name = package_id.replace(".", "-").lower()
    pkg = {
        "name": safe_name,
        "version": "1.0.0",
        "description": f"{app_name} — built with WebToApp Studio",
        "main": "index.js",
        "scripts": {
            "build": "echo \"No web build step needed\""
        },
        "keywords": [],
        "author": "",
        "license": "UNLICENSED",
        "dependencies": {
            "@capacitor/core": "^5.7.0",
            "@capacitor/camera": "^5.0.0",
            "@capacitor/splash-screen": "^5.0.0",
        },
        "devDependencies": {
            "@capacitor/cli": "^5.7.0",
        },
    }
    if include_android:
        pkg["dependencies"]["@capacitor/android"] = "^5.7.0"
    if include_ios:
        pkg["dependencies"]["@capacitor/ios"] = "^5.7.0"
    return json.dumps(pkg, indent=2)


def get_capacitor_config(
    app_name,
    package_id,
    website_url,
    cleartext=False,
    theme_color="#FFFFFF",
    orientation="default",
    pull_to_refresh=True,
    allow_navigation=None,
):
    """Return a capacitor.config.json string."""
    config = {
        "appId": package_id,
        "appName": app_name,
        "webDir": "www",
        "server": {
            "url": website_url,
            "cleartext": cleartext,
            "allowNavigation": ["*"],
        },
        "plugins": {
            "Camera": {"presentationStyle": "fullscreen"},
            "SplashScreen": {
                "launchShowDuration": 2000,
                "backgroundColor": theme_color,
                "showSpinner": True,
                "spinnerColor": "#999999",
            },
        },
        "android": {
            "allowMixedContent": True,
            "captureInput": True,
            "webContentsDebuggingEnabled": False,
        },
        "ios": {
            "allowsLinkPreview": False,
            "scrollEnabled": True,
            "contentInset": "always",
            "allowsInlineMediaPlayback": True,
        },
    }
    return json.dumps(config, indent=2)


# ──────────────────────────────────────────────────────────────
# Web fallback page
# ──────────────────────────────────────────────────────────────

def get_index_html(app_name, theme_color, website_url):
    """Return an offline-fallback HTML page for www/index.html."""
    # Using %-formatting to avoid f-string brace-escaping headaches
    return (
        '<!DOCTYPE html>\n'
        '<html lang="en">\n'
        '<head>\n'
        '  <meta charset="UTF-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0, '
        'minimum-scale=1.0, maximum-scale=5.0, viewport-fit=cover">\n'
        '  <meta http-equiv="refresh" content="0;url=%(url)s">\n'
        '  <title>%(name)s</title>\n'
        '  <style>\n'
        '    *{margin:0;padding:0;box-sizing:border-box}\n'
        '    body{\n'
        '      font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Oxygen,Ubuntu,sans-serif;\n'
        '      display:flex;align-items:center;justify-content:center;\n'
        '      min-height:100vh;min-height:100dvh;\n'
        '      background:%(color)s;color:#fff;text-align:center;padding:20px;\n'
        '      padding:env(safe-area-inset-top) env(safe-area-inset-right)\n'
        '             env(safe-area-inset-bottom) env(safe-area-inset-left);\n'
        '    }\n'
        '    .c{max-width:420px;width:100%%}\n'
        '    .icon{font-size:64px;margin-bottom:24px}\n'
        '    h1{font-size:22px;font-weight:600;margin-bottom:12px}\n'
        '    p{font-size:15px;opacity:.85;line-height:1.5;margin-bottom:28px}\n'
        '    .btn{\n'
        '      display:inline-block;background:rgba(255,255,255,.2);\n'
        '      border:2px solid rgba(255,255,255,.4);color:#fff;\n'
        '      padding:14px 40px;border-radius:12px;font-size:16px;\n'
        '      font-weight:500;cursor:pointer;text-decoration:none;\n'
        '      transition:background .2s;\n'
        '    }\n'
        '    .btn:hover{background:rgba(255,255,255,.3)}\n'
        '  </style>\n'
        '</head>\n'
        '<body>\n'
        '  <div class="c">\n'
        '    <div class="icon">📡</div>\n'
        '    <h1>%(name)s</h1>\n'
        '    <p>Unable to connect to the server.<br>'
        'Please check your internet connection and try again.</p>\n'
        '    <a href="javascript:location.reload()" class="btn">↻ Retry</a>\n'
        '  </div>\n'
        '  <script>setTimeout(function(){location.reload();},15000);</script>\n'
        '</body>\n'
        '</html>'
    ) % {"name": app_name, "color": theme_color, "url": website_url}


# ──────────────────────────────────────────────────────────────
# Android — Manifest, MainActivity, styles, network-security
# ──────────────────────────────────────────────────────────────

def get_android_manifest_permissions():
    """Return the XML snippet of <uses-permission> and <uses-feature> elements."""
    return (
        '    <uses-permission android:name="android.permission.INTERNET" />\n'
        '    <uses-permission android:name="android.permission.CAMERA" />\n'
        '    <uses-permission android:name="android.permission.RECORD_AUDIO" />\n'
        '    <uses-permission android:name="android.permission.READ_MEDIA_IMAGES" />\n'
        '    <uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE"\n'
        '        android:maxSdkVersion="32" />\n'
        '    <uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE"\n'
        '        android:maxSdkVersion="29" />\n'
        '    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />\n'
        '\n'
        '    <uses-feature android:name="android.hardware.camera"\n'
        '        android:required="false" />\n'
        '    <uses-feature android:name="android.hardware.camera.autofocus"\n'
        '        android:required="false" />'
    )


def get_supports_screens_element():
    """Return <supports-screens> XML element for tablet support."""
    return (
        '    <supports-screens\n'
        '        android:smallScreens="true"\n'
        '        android:normalScreens="true"\n'
        '        android:largeScreens="true"\n'
        '        android:xlargeScreens="true"\n'
        '        android:resizeable="true"\n'
        '        android:anyDensity="true" />'
    )


def get_network_security_config():
    """Return network_security_config.xml for cleartext HTTP."""
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<network-security-config>\n'
        '    <base-config cleartextTrafficPermitted="true">\n'
        '        <trust-anchors>\n'
        '            <certificates src="system" />\n'
        '        </trust-anchors>\n'
        '    </base-config>\n'
        '</network-security-config>'
    )


def get_main_activity_java(
    package_id,
    enable_pull_to_refresh=True,
    enable_back_navigation=True,
):
    """Return a complete MainActivity.java source file."""

    # ---- imports ----
    imports = [
        "import android.os.Bundle;",
        "import android.Manifest;",
        "import android.content.pm.PackageManager;",
        "import android.os.Build;",
        "import android.webkit.PermissionRequest;",
        "import androidx.annotation.NonNull;",
        "import androidx.core.app.ActivityCompat;",
        "import androidx.core.content.ContextCompat;",
        "import com.getcapacitor.BridgeActivity;",
        "import java.util.ArrayList;",
        "import java.util.List;",
    ]
    if enable_pull_to_refresh:
        imports += [
            "import android.view.View;",
            "import android.view.ViewGroup;",
            "import android.widget.FrameLayout;",
            "import androidx.swiperefreshlayout.widget.SwipeRefreshLayout;",
        ]

    # ---- fields ----
    fields = "    private static final int PERMISSIONS_REQUEST_CODE = 1001;\n"
    if enable_pull_to_refresh:
        fields += "    private SwipeRefreshLayout swipeRefreshLayout;\n"

    # ---- onCreate body ----
    on_create_extra = ""
    if enable_pull_to_refresh:
        on_create_extra += "\n        setupPullToRefresh();"
    if enable_back_navigation:
        on_create_extra += (
            "\n\n        // Hardware back-button navigates WebView history\n"
            "        getOnBackPressedDispatcher().addCallback(this,\n"
            "                new androidx.activity.OnBackPressedCallback(true) {\n"
            "            @Override\n"
            "            public void handleOnBackPressed() {\n"
            "                android.webkit.WebView wv = getBridge().getWebView();\n"
            "                if (wv != null && wv.canGoBack()) {\n"
            "                    wv.goBack();\n"
            "                } else {\n"
            "                    setEnabled(false);\n"
            "                    getOnBackPressedDispatcher().onBackPressed();\n"
            "                }\n"
            "            }\n"
            "        });"
        )

    # ---- extra methods ----
    extra_methods = ""
    if enable_pull_to_refresh:
        extra_methods = (
            "\n"
            "    private void setupPullToRefresh() {\n"
            "        try {\n"
            "            android.webkit.WebView webView = getBridge().getWebView();\n"
            "            if (webView == null || !(webView.getParent() instanceof ViewGroup)) return;\n"
            "\n"
            "            ViewGroup parent = (ViewGroup) webView.getParent();\n"
            "            int index = parent.indexOfChild(webView);\n"
            "            ViewGroup.LayoutParams origParams = webView.getLayoutParams();\n"
            "            parent.removeView(webView);\n"
            "\n"
            "            swipeRefreshLayout = new SwipeRefreshLayout(this);\n"
            "            swipeRefreshLayout.setLayoutParams(new FrameLayout.LayoutParams(\n"
            "                    FrameLayout.LayoutParams.MATCH_PARENT,\n"
            "                    FrameLayout.LayoutParams.MATCH_PARENT));\n"
            "            swipeRefreshLayout.addView(webView, new FrameLayout.LayoutParams(\n"
            "                    FrameLayout.LayoutParams.MATCH_PARENT,\n"
            "                    FrameLayout.LayoutParams.MATCH_PARENT));\n"
            "            parent.addView(swipeRefreshLayout, index, origParams);\n"
            "\n"
            "            swipeRefreshLayout.setOnRefreshListener(() -> {\n"
            "                webView.reload();\n"
            "                swipeRefreshLayout.postDelayed(\n"
            "                        () -> swipeRefreshLayout.setRefreshing(false), 1500);\n"
            "            });\n"
            "            swipeRefreshLayout.setColorSchemeResources(\n"
            "                    android.R.color.holo_blue_bright,\n"
            "                    android.R.color.holo_green_light,\n"
            "                    android.R.color.holo_orange_light);\n"
            "        } catch (Exception e) {\n"
            "            android.util.Log.e(\"MainActivity\", \"Pull-to-refresh setup failed\", e);\n"
            "        }\n"
            "    }\n"
        )

    # ---- assemble ----
    return (
        "package {pkg};\n"
        "\n"
        "{imports}\n"
        "\n"
        "public class MainActivity extends BridgeActivity {{\n"
        "\n"
        "{fields}\n"
        "    @Override\n"
        "    public void onCreate(Bundle savedInstanceState) {{\n"
        "        super.onCreate(savedInstanceState);\n"
        "        requestRequiredPermissions();{on_create_extra}\n"
        "    }}\n"
        "\n"
        "    private void requestRequiredPermissions() {{\n"
        "        List<String> needed = new ArrayList<>();\n"
        "        String[] wanted = {{ Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO }};\n"
        "        for (String p : wanted) {{\n"
        "            if (ContextCompat.checkSelfPermission(this, p)\n"
        "                    != PackageManager.PERMISSION_GRANTED) {{\n"
        "                needed.add(p);\n"
        "            }}\n"
        "        }}\n"
        "        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {{\n"
        "            if (ContextCompat.checkSelfPermission(this,\n"
        "                    Manifest.permission.READ_MEDIA_IMAGES)\n"
        "                    != PackageManager.PERMISSION_GRANTED) {{\n"
        "                needed.add(Manifest.permission.READ_MEDIA_IMAGES);\n"
        "            }}\n"
        "        }}\n"
        "        if (!needed.isEmpty()) {{\n"
        "            ActivityCompat.requestPermissions(this,\n"
        "                    needed.toArray(new String[0]), PERMISSIONS_REQUEST_CODE);\n"
        "        }}\n"
        "    }}\n"
        "{extra_methods}"
        "}}\n"
    ).format(
        pkg=package_id,
        imports="\n".join(imports),
        fields=fields,
        on_create_extra=on_create_extra,
        extra_methods=extra_methods,
    )


def get_android_styles_xml(theme_color):
    """Return res/values/styles.xml themed to the user's colour, preserving NoActionBarLaunch."""
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<resources>\n'
        '    <style name="AppTheme" parent="Theme.AppCompat.Light.DarkActionBar">\n'
        '        <item name="colorPrimary">%(c)s</item>\n'
        '        <item name="colorPrimaryDark">%(c)s</item>\n'
        '        <item name="colorAccent">%(c)s</item>\n'
        '    </style>\n'
        '\n'
        '    <style name="AppTheme.NoActionBar" parent="Theme.AppCompat.Light.NoActionBar">\n'
        '        <item name="windowActionBar">false</item>\n'
        '        <item name="windowNoTitle">true</item>\n'
        '        <item name="android:background">@null</item>\n'
        '        <item name="colorPrimary">%(c)s</item>\n'
        '        <item name="colorPrimaryDark">%(c)s</item>\n'
        '        <item name="colorAccent">%(c)s</item>\n'
        '    </style>\n'
        '\n'
        '    <style name="AppTheme.NoActionBarLaunch" parent="Theme.SplashScreen">\n'
        '        <item name="android:background">@drawable/splash</item>\n'
        '    </style>\n'
        '</resources>'
    ) % {"c": theme_color}


# ──────────────────────────────────────────────────────────────
# iOS — Info.plist additions
# ──────────────────────────────────────────────────────────────

def get_ios_plist_additions(orientation="default"):
    """Return a dict of keys to merge into Info.plist."""
    additions = {
        "NSCameraUsageDescription":
            "This app requires camera access for photo capture and barcode scanning.",
        "NSPhotoLibraryUsageDescription":
            "This app requires photo library access to select and upload images.",
        "NSMicrophoneUsageDescription":
            "This app requires microphone access for audio and video recording.",
        "NSPhotoLibraryAddUsageDescription":
            "This app needs to save photos to your library.",
    }

    if orientation == "portrait":
        additions["UISupportedInterfaceOrientations"] = [
            "UIInterfaceOrientationPortrait",
        ]
    elif orientation == "landscape":
        additions["UISupportedInterfaceOrientations"] = [
            "UIInterfaceOrientationLandscapeLeft",
            "UIInterfaceOrientationLandscapeRight",
        ]
    else:
        additions["UISupportedInterfaceOrientations"] = [
            "UIInterfaceOrientationPortrait",
            "UIInterfaceOrientationPortraitUpsideDown",
            "UIInterfaceOrientationLandscapeLeft",
            "UIInterfaceOrientationLandscapeRight",
        ]

    # iPad always gets all orientations for multitasking / split-screen
    additions["UISupportedInterfaceOrientations~ipad"] = [
        "UIInterfaceOrientationPortrait",
        "UIInterfaceOrientationPortraitUpsideDown",
        "UIInterfaceOrientationLandscapeLeft",
        "UIInterfaceOrientationLandscapeRight",
    ]
    additions["UIRequiresFullScreen"] = False

    return additions


# ──────────────────────────────────────────────────────────────
# BUILD_IOS.md guide
# ──────────────────────────────────────────────────────────────

def get_build_ios_guide(app_name):
    """Return the content of BUILD_IOS.md."""
    return (
        "# Building %(name)s for iOS\n"
        "\n"
        "## Overview\n"
        "This archive contains a fully configured Xcode project generated by\n"
        "**WebToApp Studio** using Ionic Capacitor.  Because iOS apps can only\n"
        "be compiled on macOS with Xcode, follow one of the options below.\n"
        "\n"
        "---\n"
        "\n"
        "## Option 1 — Build on a Mac\n"
        "\n"
        "### Prerequisites\n"
        "| Tool | Version |\n"
        "|------|---------|\n"
        "| macOS | 13 (Ventura) or later |\n"
        "| Xcode | 15 or later (Mac App Store — free) |\n"
        "| CocoaPods | `sudo gem install cocoapods` |\n"
        "| Apple Developer Account | Free for device testing; \\$99/yr for App Store |\n"
        "\n"
        "### Steps\n"
        "\n"
        "1. **Extract** this archive and open the resulting folder.\n"
        "\n"
        "2. **Install CocoaPods dependencies:**\n"
        "   ```bash\n"
        "   cd App\n"
        "   pod install\n"
        "   ```\n"
        "\n"
        "3. **Open the workspace in Xcode:**\n"
        "   ```bash\n"
        "   open App.xcworkspace\n"
        "   ```\n"
        "   > ⚠️ Always open `.xcworkspace`, **not** `.xcodeproj`.\n"
        "\n"
        "4. **Configure Signing:**  \n"
        "   Select the **App** target → **Signing & Capabilities** →\n"
        "   choose your **Team**.\n"
        "\n"
        "5. **Select a target** (physical device or Simulator).\n"
        "\n"
        "6. **Build & Run** (⌘R) or **Archive** for distribution\n"
        "   (Product → Archive).\n"
        "\n"
        "### App Store Distribution\n"
        "Product → Archive → Window → Organizer → **Distribute App** →\n"
        "follow the upload wizard.\n"
        "\n"
        "---\n"
        "\n"
        "## Option 2 — Cloud CI (No Mac Required)\n"
        "\n"
        "### GitHub Actions\n"
        "\n"
        "Create `.github/workflows/ios-build.yml`:\n"
        "\n"
        "```yaml\n"
        "name: iOS Build\n"
        "on:\n"
        "  push:\n"
        "    branches: [main]\n"
        "\n"
        "jobs:\n"
        "  build:\n"
        "    runs-on: macos-latest\n"
        "    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "      - name: Select Xcode\n"
        "        run: sudo xcode-select -switch /Applications/Xcode.app\n"
        "      - name: Install CocoaPods\n"
        "        run: cd App && pod install\n"
        "      - name: Build archive\n"
        "        run: |\n"
        "          cd App\n"
        "          xcodebuild -workspace App.xcworkspace \\\\\n"
        "            -scheme App -configuration Release \\\\\n"
        "            -sdk iphoneos \\\\\n"
        "            -destination 'generic/platform=iOS' \\\\\n"
        "            -archivePath build/App.xcarchive archive\n"
        "      - uses: actions/upload-artifact@v4\n"
        "        with:\n"
        "          name: ios-archive\n"
        "          path: App/build/App.xcarchive\n"
        "```\n"
        "\n"
        "### Codemagic\n"
        "1. Sign up at [codemagic.io](https://codemagic.io).\n"
        "2. Connect your repository.\n"
        "3. Add your iOS code-signing certificates.\n"
        "4. Trigger a build.\n"
        "\n"
        "---\n"
        "\n"
        "## Included Configurations\n"
        "\n"
        "| Feature | Status |\n"
        "|---------|--------|\n"
        "| Camera permissions | ✅ Info.plist configured |\n"
        "| Photo library access | ✅ Info.plist configured |\n"
        "| Microphone access | ✅ Info.plist configured |\n"
        "| iPad multitasking | ✅ All orientations, split-screen |\n"
        "| Safe-area handling | ✅ viewport-fit=cover |\n"
        "| App icons | ✅ All required sizes generated |\n"
        "\n"
        "---\n"
        "\n"
        "## Troubleshooting\n"
        "\n"
        "| Problem | Fix |\n"
        "|---------|-----|\n"
        "| \"No signing certificate\" | Log into your Apple account in Xcode → Settings → Accounts |\n"
        "| `pod install` fails | Run `pod repo update` first |\n"
        "| \"Module not found\" | Open `.xcworkspace`, not `.xcodeproj` |\n"
        "| Camera not working in Simulator | Test on a physical device |\n"
        "\n"
        "---\n"
        "*Generated by WebToApp Studio*\n"
    ) % {"name": app_name}
