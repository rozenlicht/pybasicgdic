#!/usr/bin/env bash
# Build PyBasicGDIC.app (Apple Silicon) and a .dmg in dist/.
# If MACOS_SIGN_IDENTITY is set (and notary credentials, optionally),
# the app/DMG are signed and notarized — see packaging/SIGNING.md.
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${PYBASICGDIC_VERSION:-$(python3 tools/release_version.py)}"
python3 -m pip install -e ".[packaging]"
python3 -m PyInstaller packaging/PyBasicGDIC.spec --noconfirm --clean

APP="dist/PyBasicGDIC.app"
DMG="dist/PyBasicGDIC-${VERSION}-macos-arm64.dmg"

# Sign the app before packaging so the DMG contains the signed bundle.
bash packaging/sign_macos.sh "$APP" --app-only

python3 -m pip install 'dmgbuild>=1.6'
python3 packaging/make_dmg_background.py

rm -f "$DMG"
dmgbuild -s packaging/dmg_settings.py -D app="$APP" -D root="$(pwd)" "PyBasicGDIC" "$DMG"

if [[ -n "${MACOS_SIGN_IDENTITY:-}" ]]; then
    keychain_args=()
    if [[ -n "${MACOS_KEYCHAIN_PATH:-}" ]]; then
        keychain_args=(--keychain "$MACOS_KEYCHAIN_PATH")
    fi
    codesign --force --timestamp "${keychain_args[@]}" --sign "$MACOS_SIGN_IDENTITY" "$DMG"
    if [[ -n "${MACOS_NOTARY_PROFILE:-}" || ( -n "${MACOS_NOTARY_KEY_ID:-}" && -n "${MACOS_NOTARY_ISSUER:-}" && -n "${MACOS_NOTARY_KEY_PATH:-}" ) ]]; then
        if [[ -n "${MACOS_NOTARY_PROFILE:-}" ]]; then
            xcrun notarytool submit "$DMG" --keychain-profile "$MACOS_NOTARY_PROFILE" --wait
        else
            xcrun notarytool submit "$DMG" \
                --key "$MACOS_NOTARY_KEY_PATH" \
                --key-id "$MACOS_NOTARY_KEY_ID" \
                --issuer "$MACOS_NOTARY_ISSUER" \
                --wait
        fi
        xcrun stapler staple "$DMG"
        xcrun stapler validate "$DMG"
    fi
fi
echo "built $DMG"
