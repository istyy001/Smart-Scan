# Smart Scan Android App

Native Android WebView shell for the **Smart Scan** mobile web app (`com.smartscanner.app`), built with Kotlin, AndroidX, SwipeRefresh, native camera/gallery memo capture, and Excel download support.

## Cloud Release APK Build (GitHub Actions)

No local Android SDK is required. Push this repository to GitHub and run the **Build Smart Scan Android Release APK** workflow (`.github/workflows/build-android-apk.yml`):

1. Go to **Actions -> Build Smart Scan Android Release APK -> Run workflow**.
2. Optionally enter your live server URL (e.g. `https://your-app.up.railway.app`) in `server_url`, or leave it blank to enter the URL inside the app on first launch.
3. Download **Smart-Scanner-Android-APK** from the workflow run artifacts (`.apk` ready to install on Android).
4. Push a tag like `v1.2.0` to publish an official GitHub Release with the `.apk` attached.

### Optional Production Play Store Signing

Add these repository secrets in GitHub (**Settings -> Secrets and variables -> Actions**):

- `KEYSTORE_BASE64`: Base64-encoded `.jks` / `.keystore` file
- `KEYSTORE_PASSWORD`: Keystore password
- `KEY_ALIAS`: Signing key alias
- `KEY_PASSWORD`: Signing key password

When omitted, the workflow falls back to signing the release APK with the standard debug key so it installs directly on test/team devices.

## Local Build (If Android Studio / Gradle Is Installed)

```bash
cd android-app
gradle assembleRelease -PserverUrl="https://your-app.up.railway.app"
```
