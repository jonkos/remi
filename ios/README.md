# Remi iOS companion — shared Swift kit

`ios/RemiCompanionKit/` is a small, dependency-free Swift package (Foundation only) that implements
the parts of the iOS **companion** app that talk to Remi OS:

- `RemiPairing` — parses pairing payloads from the wizard QR / links:
  - `remi://pair?host=<ip>&port=<port>&token=<token>`
  - `http://<ip>:<port>/companion?token=<token>` (parent panel)
  - `http://<ip>:<port>/sim?token=<token>` (browser robot simulator)
  and builds `companion`/`sim` URLs with the token.
- `CompanionState`, `ParentalSettingsPatch`, `ParentalPatchResponse`, … — Codable models matching
  the server's `/api/companion/state` and `/api/companion/settings` JSON
  (see `docs/PROTOCOL.md` §4.1).
- `CompanionClient` — async/await client for the two token-protected companion endpoints
  (`GET /api/companion/state`, `POST /api/companion/settings`, `Authorization: Bearer <token>`).

The JSON fixture `Tests/RemiCompanionKitTests/Fixtures/companion_state.json` is the cross-language
contract: Swift tests decode it, and `remi-os/tests/test_companion_contract.py` checks that the
running server returns the same shape (keys + types).

## Run the tests

```bash
cd ios/RemiCompanionKit
swift test
```

Requires Swift 5.9+ (Xcode 15+); targets iOS 16+ and macOS 13+. CI runs `swift test` on a macOS
runner (job `ios-swift`).

## How this becomes the M1 SwiftUI app (next step, needs Xcode/macOS)

1. Create a SwiftUI app target (iOS 16+) and add this package as a local Swift package dependency.
2. **Pairing screen:** `AVCaptureSession` QR scanner → `RemiPairing.parse(scannedCode)`; store the
   token in the Keychain (not UserDefaults).
3. **Dashboard:** `CompanionClient(pairing:)` → `fetchState()` for usage, limits, bedtime, recent
   turns, connected robots, and pairing links.
4. **Settings:** edit daily limit / bedtime → `updateSettings(ParentalSettingsPatch(...))`.
5. **Panel web view (optional):** `WKWebView` pointing at `pairing.companionURL` for the existing
   mobile panel UI.
6. Info.plist: `NSLocalNetworkUsageDescription` (LAN access) and an ATS exception for local
   `http://` (or document it); no cloud, no accounts.

The native **brain** app (M2: llama.cpp + whisper + TTS on the iPhone) is described in
`docs/PLATFORMS.md` and `docs/IOS.md`; it stays foreground/charging only by iOS design.
