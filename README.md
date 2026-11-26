# WebToApp Studio

> Convert any responsive website into a native **Android APK** (and optional **iOS Xcode Project**) with a single click. Packages as a standalone Windows executable (`WebToAppBuilder.exe`) and automatically sets up all required SDKs.

---

## 🚀 Key Features

- **Zero Manual Setup / Automatic Bootstrapper:**
  - Automatically checks and configures `Node.js`, `npm`, `Java JDK 17` (via `winget`), and the `Android Command-Line Tools` SDK (downloaded & extracted to `C:\Android` with Build-Tools and platform licenses pre-accepted).
  - All environment variables (`JAVA_HOME`, `ANDROID_HOME`, `PATH`) are configured in-process and persisted so users never need to open a terminal.
- **Simple "Paste URL ➔ Build & Download APK" Workflow:**
  - Enter website URL and App Name (Package ID auto-populates).
  - Click **"Build & Download APK"** — the engine handles Capacitor scaffolding, native manifest patching, WebChromeClient camera injection, and Gradle build.
  - Click **"Save APK As..."** to save the debug APK directly to any folder or device.
- **Responsive Screen & Tablet Support:**
  - Auto-adjusts for mobile phones, foldables, and tablets (`resizeableActivity="true"`, `supports-screens` for small, normal, large, and xlarge, viewport safe-area fit).
- **Native Camera & Media Access:**
  - WebRTC (`getUserMedia`), `<input type="file" capture="environment">`, barcode/QR scanning pre-wired with runtime permission handling.
- **Offline Fallback & Cleartext HTTP:**
  - Built-in retry screen if offline; toggle for local LAN/ERP HTTP URLs.
- **Single-File Windows Executable:**
  - Ready to bundle as `WebToAppBuilder.exe` using PyInstaller (`--onefile --windowed`).

---

## 🛠️ Running the Application

### Option 1: Running from Python
```bash
pip install -r requirements.txt
python main.py
```

### Option 2: Building the Standalone `.exe`
Double-click `build_exe.bat` or run:
```bash
pyinstaller --noconfirm --clean --onefile --windowed ^
    --name "WebToAppBuilder" ^
    --collect-all PIL ^
    --hidden-import "PIL._tkinter_finder" ^
    --hidden-import "queue" ^
    --hidden-import "urllib.request" ^
    --hidden-import "plistlib" ^
    main.py
```
The compiled standalone executable will be placed in `dist\WebToAppBuilder.exe`.

---

## 📁 Project Architecture

- **`main.py`**: Modern tkinter + ttk UI with live streaming build log, auto-package naming, and direct APK save dialog.
- **`env_bootstrap.py`**: Background installer that downloads and configures Node, JDK 17, Android SDK tools, licenses, and packages without UI freeze.
- **`builder.py`**: Core compilation pipeline driving Capacitor project scaffolding, icon generation, manifest patches, and Gradle build.
- **`templates.py`**: Native template code generator for `MainActivity.java`, `AndroidManifest.xml`, `capacitor.config.json`, `package.json`, and offline fallback `www/index.html`.
- **`icon_generator.py`**: Pillow-based batch icon generator for all Android mipmap densities and iOS AppIcon specs.
- **`build_exe.bat`**: One-click batch build script for PyInstaller.
