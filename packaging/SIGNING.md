# macOS signing & notarization

PyBasicGDIC can be **Developer ID signed + notarized**, so macOS
Gatekeeper opens it without warnings. This requires an
[Apple Developer Program](https://developer.apple.com/programs/)
membership and a **Developer ID Application** certificate.

> Never commit certificates, `.p12`/`.p8` files, or passwords to git.
> Locally they belong in your keychain; in CI they belong in
> GitHub Actions Secrets.

## How the build uses them

`packaging/build_macos.sh` builds the app, then:

1. `packaging/sign_macos.sh <app> --app-only` signs all nested
   libraries/executables inside-out, then the bundle, with the
   hardened runtime and `packaging/entitlements.plist`
   (Python/PyInstaller needs library-validation/jit exceptions).
2. The DMG is created, signed, submitted to Apple via
   `xcrun notarytool … --wait`, and stapled (`xcrun stapler`).

Without the environment variables below, the build stays unsigned
(local development builds still work).

## Local build

Have the Developer ID certificate in your keychain, then:

```bash
export MACOS_SIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"
# one-time: store notary credentials (prompts for Apple ID + app-specific password)
xcrun notarytool store-credentials pybasicgdic-notary
export MACOS_NOTARY_PROFILE=pybasicgdic-notary
bash packaging/build_macos.sh
```

Verify:

```bash
codesign --verify --deep --strict dist/PyBasicGDIC.app
spctl --assess --type execute --verbose dist/PyBasicGDIC.app
```

## GitHub Actions Secrets

Set these under *Settings → Secrets and variables → Actions*:

| Secret | Content |
|---|---|
| `MACOS_CERT_P12_BASE64` | `base64 -i DeveloperID.p12` (exported cert + private key) |
| `MACOS_CERT_PASSWORD` | Password used when exporting the `.p12` |
| `MACOS_SIGN_IDENTITY` | e.g. `Developer ID Application: Your Name (TEAMID)` |
| `MACOS_NOTARY_KEY_P8_BASE64` | `base64 -i AuthKey_XXXXXXXXXX.p8` (App Store Connect API key) |
| `MACOS_NOTARY_KEY_ID` | The API key's Key ID |
| `MACOS_NOTARY_ISSUER` | The API key's Issuer ID (UUID) |

The release workflow imports the certificate into a temporary
keychain on the macOS runner, decodes the notary key, and
`build_macos.sh` does the rest. If `MACOS_CERT_P12_BASE64` is absent,
the workflow falls back to an unsigned build.

An App Store Connect API key is created at
*App Store Connect → Users and Access → Integrations → App Store
Connect API* (role: Developer is sufficient for notarization).

## Notes

- Ad-hoc/self-signed builds do **not** satisfy Gatekeeper for other
  users; only Developer ID + notarization removes the warning.
- `tools/install_desktop_shortcut.py` creates an unsigned local
  launcher shortcut — distribution should use the signed DMG.
- Windows SmartScreen is separate (Authenticode signing), not covered
  here.
