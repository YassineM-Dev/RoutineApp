<p align="center">
  <img src="assets/logo_ui.png" alt="JOYBOY Routine Logo" width="160" />
</p>

<h1 align="center">JOYBOY Routine</h1>

<p align="center">
  Simple, clean, minimalist daily routine organizer for <strong>Windows (.exe)</strong>, <strong>Android (.apk)</strong>, and <strong>iOS (iPhone / iPad)</strong>.<br/>
  Supports <strong>Arabic (AR)</strong>, <strong>French (FR)</strong>, and <strong>English (EN)</strong>.
</p>

---

## Features

- **Build Your Own Programs (`برامجي` / `Programmes` / `Programs`)**: Create multiple custom daily schedules with start/end times, edit or delete tasks anytime, and switch between programs.
- **Custom Tasks (`المهام` / `Tâches` / `Tasks`)**: Add, edit, check off, and delete your own tasks freely.
- **Prayer Tracker (`الصلاة` / `Prière` / `Prayer`)**: Dedicated clean tracker for the 5 daily prayers plus custom adhkar or extra prayers.
- **Study (`القراية` / `Études` / `Study`)**: Dedicated list for subjects, revisions, and homework.
- **Notes (`الملاحظات` / `Notes`)**: Simple space to save, edit, and organize personal notes.
- **3 Languages (`AR` / `FR` / `EN`)**: One-click language switcher with automatic RTL/LTR layout.
- **Discord Rich Presence (Windows `.exe`)**: Automatically displays your active JOYBOY Routine status on Discord when the desktop app is open.

---

## Downloads & Usage

### Windows (`.exe`)
Download and run [`JoyboyRoutine.exe`](JoyboyRoutine.exe). Requires [.NET 8 Desktop Runtime](https://dotnet.microsoft.com/download/dotnet/8.0) (built-in on most Windows 10/11 systems). Automatically connects to Discord Desktop for Rich Presence.

### Android (`.apk`)
Download and install [`JoyboyRoutine.apk`](JoyboyRoutine.apk) on any Android 5.0+ device (works 100% offline).

### iOS (iPhone / iPad)
- **Instant Home Screen App (PWA, no Mac required)**:
  - Run `Install_On_iPhone.bat` on your PC, scan the QR code with your iPhone camera, open in **Safari**, and tap **Share -> Add to Home Screen** (works offline afterwards).
  - Or host the `ios_pwa/` folder directly on GitHub Pages.
- **Native `.ipa` Build (for AltStore / Sideloadly / TrollStore)**:
  - Built automatically via GitHub Actions (`.github/workflows/build-ios-ipa.yml`). Download the `JoyboyRoutine-iOS-IPA` artifact from the **Actions** tab.

---

## Project Structure

```text
├── JoyboyRoutine.exe              # Ready-to-run Windows executable
├── JoyboyRoutine.apk              # Signed Android APK (v1 + v2)
├── Install_On_iPhone.bat          # Local QR installer for iOS PWA
├── ios_pwa/                       # iOS Home Screen offline PWA bundle
├── assets/                        # Optimized UI & launcher icons
├── src/
│   ├── web/                       # Clean HTML/CSS/JS source
│   ├── JoyboyRoutine.Desktop/     # .NET 8 WPF Windows app + Discord IPC
│   └── ios/                       # Native SwiftUI + WKWebView iOS project
├── build_apk.py                   # Android APK builder & v1/v2 signer
├── build_ios.py                   # iOS PWA & Swift asset generator
└── .github/workflows/             # Automated macOS .ipa build workflow
```
