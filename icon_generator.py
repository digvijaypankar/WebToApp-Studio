"""
icon_generator.py — App-Icon Generator for WebToApp Studio
Uses Pillow to produce every density / size required by Android and iOS
from a single source PNG.
"""

import json
import os

from PIL import Image, ImageDraw


# ──────────────────────────────────────────────────────────────
# Size tables
# ──────────────────────────────────────────────────────────────

# Android launcher-icon sizes (dp × density)
ANDROID_MIPMAP_SIZES = {
    "mipmap-mdpi": 48,
    "mipmap-hdpi": 72,
    "mipmap-xhdpi": 96,
    "mipmap-xxhdpi": 144,
    "mipmap-xxxhdpi": 192,
}

# Adaptive-icon foreground: 108 dp, visible area 72 dp (centred)
ANDROID_ADAPTIVE_FG_SIZES = {
    "mipmap-mdpi": 108,
    "mipmap-hdpi": 162,
    "mipmap-xhdpi": 216,
    "mipmap-xxhdpi": 324,
    "mipmap-xxxhdpi": 432,
}

# iOS AppIcon catalogue  (filename, px, idiom, scale, size_pt)
IOS_ICON_SPECS = [
    # iPhone notification
    ("AppIcon-20x20@2x.png",   40,  "iphone",        "2x", "20x20"),
    ("AppIcon-20x20@3x.png",   60,  "iphone",        "3x", "20x20"),
    # iPhone settings
    ("AppIcon-29x29@2x.png",   58,  "iphone",        "2x", "29x29"),
    ("AppIcon-29x29@3x.png",   87,  "iphone",        "3x", "29x29"),
    # iPhone spotlight
    ("AppIcon-40x40@2x.png",   80,  "iphone",        "2x", "40x40"),
    ("AppIcon-40x40@3x.png",  120,  "iphone",        "3x", "40x40"),
    # iPhone app
    ("AppIcon-60x60@2x.png",  120,  "iphone",        "2x", "60x60"),
    ("AppIcon-60x60@3x.png",  180,  "iphone",        "3x", "60x60"),
    # iPad notification
    ("AppIcon-20x20@1x.png",   20,  "ipad",          "1x", "20x20"),
    ("AppIcon-20x20@2x~ipad.png", 40, "ipad",        "2x", "20x20"),
    # iPad settings
    ("AppIcon-29x29@1x.png",   29,  "ipad",          "1x", "29x29"),
    ("AppIcon-29x29@2x~ipad.png", 58, "ipad",        "2x", "29x29"),
    # iPad spotlight
    ("AppIcon-40x40@1x.png",   40,  "ipad",          "1x", "40x40"),
    ("AppIcon-40x40@2x~ipad.png", 80, "ipad",        "2x", "40x40"),
    # iPad app
    ("AppIcon-76x76@1x.png",   76,  "ipad",          "1x", "76x76"),
    ("AppIcon-76x76@2x.png",  152,  "ipad",          "2x", "76x76"),
    # iPad Pro
    ("AppIcon-83.5x83.5@2x.png", 167, "ipad",        "2x", "83.5x83.5"),
    # App Store marketing
    ("AppIcon-1024x1024@1x.png", 1024, "ios-marketing", "1x", "1024x1024"),
]


# ──────────────────────────────────────────────────────────────
# Validation
# ──────────────────────────────────────────────────────────────

def validate_icon(source_path):
    """Check whether *source_path* is a usable icon.

    Returns ``(is_valid: bool, message: str)``.
    """
    if not source_path or not os.path.isfile(source_path):
        return False, "Icon file not found."

    try:
        with Image.open(source_path) as img:
            fmt = (img.format or "").upper()
            if fmt not in ("PNG", "JPEG", "JPG"):
                return False, f"Icon should be PNG (got {fmt})."
            w, h = img.size
            if w != h:
                return False, f"Icon must be square ({w}×{h})."
            if w < 192:
                return False, f"Icon is too small ({w}×{w}); minimum 192×192."
            msg = f"{w}×{h} {fmt}"
            if w < 1024:
                msg += "  ⚠ 1024×1024 recommended"
            else:
                msg += "  ✓"
            return True, msg
    except Exception as exc:
        return False, f"Cannot read icon: {exc}"


# ──────────────────────────────────────────────────────────────
# Internal helpers
# ──────────────────────────────────────────────────────────────

def _ensure_rgba(img):
    return img.convert("RGBA") if img.mode != "RGBA" else img


def _resize(src, size, out_path):
    """High-quality Lanczos resize + save."""
    resized = _ensure_rgba(src.resize((size, size), Image.LANCZOS))
    resized.save(out_path, "PNG", optimize=True)


def _round_icon(src, size, out_path):
    """Create a circular (round) variant."""
    img = _ensure_rgba(src.resize((size, size), Image.LANCZOS))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    out.save(out_path, "PNG", optimize=True)


def _adaptive_foreground(src, canvas_size, out_path):
    """Place the icon inside the visible 66.67 % centre of the canvas."""
    visible = int(canvas_size * 72 / 108)
    pad = (canvas_size - visible) // 2
    icon = _ensure_rgba(src.resize((visible, visible), Image.LANCZOS))
    canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    canvas.paste(icon, (pad, pad), icon)
    canvas.save(out_path, "PNG", optimize=True)


# ──────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────

def generate_android_icons(source_path, android_res_dir, logger=None):
    """Create every Android mipmap asset from *source_path*.

    *android_res_dir* → ``android/app/src/main/res/``

    Returns ``True`` on success.
    """
    log = logger or (lambda _: None)
    try:
        src = _ensure_rgba(Image.open(source_path))

        # Standard launcher icons
        for bucket, px in ANDROID_MIPMAP_SIZES.items():
            d = os.path.join(android_res_dir, bucket)
            os.makedirs(d, exist_ok=True)

            _resize(src, px, os.path.join(d, "ic_launcher.png"))
            log(f"  ✓ {bucket}/ic_launcher.png  ({px}×{px})")

            _round_icon(src, px, os.path.join(d, "ic_launcher_round.png"))
            log(f"  ✓ {bucket}/ic_launcher_round.png  ({px}×{px})")

        # Adaptive-icon foregrounds
        for bucket, px in ANDROID_ADAPTIVE_FG_SIZES.items():
            d = os.path.join(android_res_dir, bucket)
            os.makedirs(d, exist_ok=True)
            _adaptive_foreground(src, px, os.path.join(d, "ic_launcher_foreground.png"))
            log(f"  ✓ {bucket}/ic_launcher_foreground.png  ({px}×{px})")

        # Adaptive-icon XML (anydpi-v26)
        anydpi = os.path.join(android_res_dir, "mipmap-anydpi-v26")
        os.makedirs(anydpi, exist_ok=True)
        adaptive_xml = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<adaptive-icon xmlns:android='
            '"http://schemas.android.com/apk/res/android">\n'
            '    <background android:drawable="@color/ic_launcher_background"/>\n'
            '    <foreground android:drawable="@mipmap/ic_launcher_foreground"/>\n'
            '</adaptive-icon>\n'
        )
        for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
            with open(os.path.join(anydpi, name), "w", encoding="utf-8") as fh:
                fh.write(adaptive_xml)
            log(f"  ✓ mipmap-anydpi-v26/{name}")

        # Background-colour resource
        vals = os.path.join(android_res_dir, "values")
        os.makedirs(vals, exist_ok=True)
        with open(os.path.join(vals, "ic_launcher_background.xml"), "w",
                  encoding="utf-8") as fh:
            fh.write(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<resources>\n'
                '    <color name="ic_launcher_background">#FFFFFF</color>\n'
                '</resources>\n'
            )
        log("  ✓ values/ic_launcher_background.xml")
        log("Android icons generated successfully.")
        return True

    except Exception as exc:
        log(f"Error generating Android icons: {exc}")
        return False


def generate_ios_icons(source_path, ios_appiconset_dir, logger=None):
    """Create every iOS AppIcon asset + Contents.json.

    *ios_appiconset_dir* → ``ios/App/App/Assets.xcassets/AppIcon.appiconset/``

    Returns ``True`` on success.
    """
    log = logger or (lambda _: None)
    try:
        os.makedirs(ios_appiconset_dir, exist_ok=True)
        src = _ensure_rgba(Image.open(source_path))
        images_entries = []

        for filename, px, idiom, scale, size_pt in IOS_ICON_SPECS:
            out = os.path.join(ios_appiconset_dir, filename)
            _resize(src, px, out)
            log(f"  ✓ {filename}  ({px}×{px})")
            images_entries.append({
                "size": size_pt,
                "idiom": idiom,
                "filename": filename,
                "scale": scale,
            })

        contents = {
            "images": images_entries,
            "info": {"version": 1, "author": "WebToApp Studio"},
        }
        with open(os.path.join(ios_appiconset_dir, "Contents.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(contents, fh, indent=2)
        log("  ✓ Contents.json")
        log("iOS icons generated successfully.")
        return True

    except Exception as exc:
        log(f"Error generating iOS icons: {exc}")
        return False
