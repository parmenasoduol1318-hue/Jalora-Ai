# Android Companion Build

## Verified environment

- JDK: OpenJDK 17
- Android SDK: `C:\Users\hp\AppData\Local\Android\Sdk`
- Android platforms: `android-35` and `android-37.0`
- Build tools: `34.0.0`, `35.0.0`, `36.0.0`
- Android Gradle Plugin: `8.7.3`
- Wrapper Gradle: `8.9`

## Build

Current source version: `0.2.2` (versionCode `4`).

Set the SDK environment and run:

```powershell
$env:ANDROID_HOME='C:\Users\hp\AppData\Local\Android\Sdk'
$env:ANDROID_SDK_ROOT=$env:ANDROID_HOME
Set-Location 'C:\Users\hp\PycharmProjects\JupyterProject\jalora\android-companion'
.\gradlew.bat assembleDebug
```

The wrapper requires network access to download Gradle. A cached Gradle 8.9
distribution can be used when distribution download is unavailable:

```powershell
C:\Users\hp\Downloads\gradle-8.9-bin\gradle-8.9\bin\gradle.bat assembleDebug
```

## Physical acceptance

ADB shell input is not reliable on a locked Android 16 device. Unlock the device,
open the companion app, allow notifications when prompted, enable Accessibility,
grant the pairing scope and approve pairing in the companion UI. Confirm the
ongoing notification is visible before relying on background polling. If
notifications were denied, use **Open Jalora notification settings**, enable
notifications, and return to the companion. Screen tasks must remain authorized
and unlocked; a successful build is not physical-device acceptance.
