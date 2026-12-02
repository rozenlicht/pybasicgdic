#!/usr/bin/env bash
# Build PyBasicGDIC.app and a .dmg in dist/.
# The disk image is named for the runner architecture (arm64 or x86_64).
# If MACOS_SIGN_IDENTITY is set (and notary credentials, optionally),
# the app/DMG are signed and notarized — see packaging/SIGNING.md.
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${PYBASICGDIC_VERSION:-$(python3 tools/release_version.py)}"
HOST="$(uname -m)"
case "$HOST" in
    arm64) ARCH_NAME=macos-arm64 ;;
    x86_64) ARCH_NAME=macos-x86_64 ;;
    *) echo "unsupported macOS architecture: $HOST" >&2; exit 1 ;;
esac

python3 -m pip install -e ".[packaging]"
# pip would keep the wheels built for this runner. Swap in the same
# versions built for older macOS, then refuse a library past that floor.
python3 packaging/macos_compat_wheels.py
python3 -m PyInstaller packaging/PyBasicGDIC.spec --noconfirm --clean

APP="dist/PyBasicGDIC.app"
BIN="$APP/Contents/MacOS/PyBasicGDIC"
got="$(lipo -archs "$BIN")"
if [[ "$got" != "$HOST" ]]; then
    echo "PyBasicGDIC binary is '$got', runner is $HOST" >&2
    exit 1
fi

# dyld refuses the whole app when any library asks for a newer macOS than
# the machine has, and Launch Services only says the application can't be
# opened. 12.3 is the floor the swapped wheels actually meet.
python3 packaging/macos_compat_wheels.py --check "$APP"
DMG="dist/PyBasicGDIC-${VERSION}-${ARCH_NAME}.dmg"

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
