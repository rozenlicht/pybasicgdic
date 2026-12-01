#!/usr/bin/env bash
# Sign (and optionally notarize) the PyInstaller-built PyBasicGDIC.app/.dmg.
#
# Required for signing:
#   MACOS_SIGN_IDENTITY   e.g. "Developer ID Application: Your Name (TEAMID)"
#                         (certificate must already be in a searchable keychain)
# Optional for notarization (App Store Connect API key, recommended for CI):
#   MACOS_NOTARY_KEY_ID, MACOS_NOTARY_ISSUER, MACOS_NOTARY_KEY_PATH (.p8 file)
# …or a stored notarytool profile:
#   MACOS_NOTARY_PROFILE  (from: xcrun notarytool store-credentials <name>)
#
# Without MACOS_SIGN_IDENTITY this is a no-op (unsigned local build).
set -euo pipefail
cd "$(dirname "$0")/.."

APP="${1:-dist/PyBasicGDIC.app}"
DMG="${2:-}"
ENTITLEMENTS="packaging/entitlements.plist"
IDENTITY="${MACOS_SIGN_IDENTITY:-}"

if [[ -z "$IDENTITY" ]]; then
    echo "MACOS_SIGN_IDENTITY not set — leaving $APP unsigned (local build)."
    exit 0
fi
if [[ ! -d "$APP" ]]; then
    echo "error: app bundle not found: $APP" >&2
    exit 1
fi

sign() {
    local target="$1"; shift
    local keychain_args=()
    if [[ -n "${MACOS_KEYCHAIN_PATH:-}" ]]; then
        keychain_args=(--keychain "$MACOS_KEYCHAIN_PATH")
    fi
    codesign --force --options runtime --timestamp \
        "${keychain_args[@]}" \
        --sign "$IDENTITY" "$@" "$target"
}

echo "Signing nested code in ${APP} ..."
# Inside-out: dynamic libraries, shared objects and helper executables first.
while IFS= read -r -d '' f; do
    sign "$f"
done < <(find "$APP/Contents" -type f \( -name '*.so' -o -name '*.dylib' \) -print0)

while IFS= read -r -d '' f; do
    if file "$f" | grep -q 'Mach-O.*executable'; then
        [[ "$f" == "$APP/Contents/MacOS/PyBasicGDIC" ]] && continue
        sign "$f"
    fi
done < <(find "$APP/Contents" -type f -perm -u+x -print0)

# Framework / nested app bundles.
while IFS= read -r -d '' f; do
    sign "$f"
done < <(find "$APP/Contents" -type d \( -name '*.framework' -o -name '*.app' \) -print0)

echo "Signing main bundle…"
sign "$APP" --entitlements "$ENTITLEMENTS"
codesign --verify --deep --strict --verbose=2 "$APP"
codesign -dv --verbose=4 "$APP" 2>&1 | grep -E 'Authority|TeamIdentifier|Runtime|Identifier=' || true

notarize() {
    local target="$1"
    echo "Notarizing ${target} ..."
    if [[ -n "${MACOS_NOTARY_PROFILE:-}" ]]; then
        xcrun notarytool submit "$target" --keychain-profile "$MACOS_NOTARY_PROFILE" --wait
    elif [[ -n "${MACOS_NOTARY_KEY_ID:-}" && -n "${MACOS_NOTARY_ISSUER:-}" && -n "${MACOS_NOTARY_KEY_PATH:-}" ]]; then
        xcrun notarytool submit "$target" \
            --key "$MACOS_NOTARY_KEY_PATH" \
            --key-id "$MACOS_NOTARY_KEY_ID" \
            --issuer "$MACOS_NOTARY_ISSUER" \
            --wait
    else
        echo "No notary credentials configured — skipping notarization of $target."
        return 1
    fi
    xcrun stapler staple "$target"
    xcrun stapler validate "$target"
}

if [[ "$DMG" == "--app-only" ]]; then
    echo "Done: $APP signed (app only)."
    exit 0
fi

if [[ -n "$DMG" && -f "$DMG" ]]; then
    echo "Signing DMG ${DMG} ..."
    codesign --force --timestamp --sign "$IDENTITY" "$DMG"
    if notarize "$DMG"; then
        spctl --assess --type open --context context:primary-signature --verbose=2 "$DMG" || true
    fi
else
    # No DMG supplied: notarize a zip of the app itself.
    ZIP="${APP%.app}.zip"
    ditto -c -k --keepParent "$APP" "$ZIP"
    if notarize "$ZIP"; then
        spctl --assess --type execute --verbose=2 "$APP" || true
    fi
    rm -f "$ZIP"
fi

echo "Done: $APP signed${DMG:+ (+ $DMG)}."
