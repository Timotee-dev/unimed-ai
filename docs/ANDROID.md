# The UNIMED AI Android app

The app is the website's own pages, packaged with [Capacitor](https://capacitorjs.com) so they run as a real Android app. Every screen, rule and first-aid guide is shared with the website, so a fix in `frontend/` reaches both.

## What's different in the app

| | Website | App |
|---|---|---|
| Pages | Downloaded from the server | Stored on the phone, so they open instantly and offline |
| Sign-in | Session cookie | A token kept on the phone (`client: "mobile"` on sign-in and sign-up) |
| Offline first aid | Service worker (`frontend/sw.js`) | Guides, SOS settings and the places list saved on the phone (`api.js`) |
| Follow-up check-in | In-app card and email | Also a phone notification when it's due |
| Voice input | Chrome's speech recognition | The phone's own speech recogniser |
| Share | Browser share sheet | Android share sheet |
| Printing the nurse summary | Print button | Share button (phones can't print from the app) |

Location (SOS, Find care) and the microphone are only asked for the first time they're needed. The app turns off Android cloud backup so health details and the sign-in token never leave the phone.

## How it's put together

```
mobile/
  capacitor.config.json     app id (com.unimedai.health), name, splash and notification settings
  scripts/build-www.mjs     copies frontend/ into mobile/www and switches on app mode
  app-files/                the two files only the app needs (launcher, back button and notification taps)
  android/                  the Android Studio project (icons, permissions, signing)
.github/workflows/android.yml   builds the app on GitHub
```

`build-www.mjs` writes `assets/js/runtime-config.js` with the live server's address. Set it with the `UNIMED_API_URL` repository variable on GitHub (default `https://unimed-ai.onrender.com`).

**The app id `com.unimedai.health` is permanent once the app is on Google Play.** Change it in `capacitor.config.json`, `android/app/build.gradle` and `android/app/src/main/res/values/strings.xml` before the first upload if the team wants a different one.

## Building it

You don't need Android Studio. GitHub builds the app every time `mobile/` or `frontend/` changes on `main` (or the `mobile-app` branch). You can also start a build by hand under **Actions > Android app > Run workflow**.

1. **Set the server address once.** In the repository on GitHub, open Settings > Secrets and variables > Actions > Variables and add `UNIMED_API_URL` with your Render address, e.g. `https://unimed-ai.onrender.com`.
2. **Add the upload key once.** Add the four secrets listed in the upload key's `README-upload-key.txt` (Settings > Secrets and variables > Actions > Secrets). Keep the `.jks` file and its password outside the repository.
3. **Download the build.** Open the finished run under Actions. At the bottom, under Artifacts:
   * `unimed-ai-test-apk-…`: an APK to install straight onto a phone for testing (allow "install unknown apps" when asked).
   * `unimed-ai-release-…`: `app-release.apk` is the signed file for the website's download page, and `app-release.aab` is the Google Play bundle if the team ever uses Play. It only appears once the upload key secrets are set.

Each build's version number is the GitHub run number, so every upload to Google Play is automatically higher than the last.

## Offering the app on the website

The app is distributed from the website's download page, [unimedai.com.ng/download/](https://unimedai.com.ng/download/), not from Google Play. The page checks for `frontend/downloads/unimed-ai.apk`: if the file is there it shows the download button with the file size and date; if not, it tells visitors the app is coming soon.

To publish a new version:

1. Run the **Android app** workflow (or wait for the build after a push) and download the `unimed-ai-release-…` artifact. It is only made when the upload key secrets are set.
2. Unzip it and rename `app-release.apk` to `unimed-ai.apk`.
3. Put it in `frontend/downloads/`, replacing the old file, then commit and push. Render redeploys and the download page shows the new date.

Always use the **release** APK signed with the team's upload key. Android only installs an update over the old app when both are signed with the same key, so never put the test APK (`app-debug.apk`) on the website, and never lose the `.jks` file.

`frontend/downloads/` is left out of the app's own files by `build-www.mjs`, so the app never contains a copy of itself.

From 2027 Google requires apps installed outside the Play Store to come from a verified developer on certified Android phones. Register the app's package name (`com.unimedai.health`) and signing key at [developer.android.com/developer-verification](https://developer.android.com/developer-verification) before then.

## Building on your own computer (optional)

Needs Node.js 24 or newer, JDK 21 and Android Studio.

```
cd mobile
npm install
set UNIMED_API_URL=https://unimed-ai.onrender.com
npm run sync
npx cap open android
```

## Putting it on Google Play

See [PLAY_STORE.md](PLAY_STORE.md) for the account, D-U-N-S number and policy forms. When the account is ready:

1. In Play Console, create the app (name: UNIMED AI, app, free).
2. Accept **Play App Signing** when you upload the first `app-release.aab` to **Internal testing**.
3. Add testers' Gmail addresses, install from the testing link and check sign-in, a screening, SOS and first aid with mobile data off.
4. Fill in the store listing and policy forms, then promote the build to Production.

Store listing screenshots: take them on a phone with the test APK (at least two, portrait).
