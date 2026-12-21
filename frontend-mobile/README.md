# ICT BMC Express: mobile app for passengers

The Flutter version of the passenger website (`frontend-web`), for Android and iPhone. It is for customers only: staff
accounts cannot sign in here. It uses the same server and the same `/api/v1` addresses as the website.

A passenger can search buses (one way or round trip), choose seats, pay, show the QR ticket (also without internet),
share the PDF ticket, change or cancel a trip, open a booking with its code, and manage their account. English, Khmer
and Chinese; light and dark.

## Run it

Start the server first (`docker compose up -d` in the main folder), then:

```powershell
flutter pub get
```
```powershell
flutter run
```

The app looks for the server at `http://10.0.2.2:8080` on an Android emulator and at `http://localhost:8080` elsewhere.
`--dart-define=API_BASE_URL=http://192.168.1.10:8080` starts it with another address.

## The first start

1. **Language.** The phone's own language is already chosen.
2. **Sign in.** A phone number or e-mail address, then the 6-digit code that is sent to it. There is no password. A new
   customer gets an account at once and is asked for a name. **Skip for now** goes to the app without an account.

This is shown once. Afterwards the same form is under **Account**, and customers who have a password can still use it.

The server sends the codes. Until it has a real SMS and e-mail provider, no customer receives one: a test server shows
the code in the app instead. The country codes in the phone field are in `lib/core/dial_codes.dart`.

## Put a test app on your own phone

```powershell
flutter build apk --profile
```

The file is `build/app/outputs/flutter-apk/app-profile.apk`. Copy it to the phone and install it. Then open
**Account > Server address > Change server** and type the address of your computer (`ipconfig` shows it), for example
`192.168.1.10`. The phone must be on the same Wi-Fi. When the address changes, type the new one: no new APK is needed.

Only debug and profile builds have this setting, and only they connect without HTTPS. Do not give them to passengers.

## Build it for passengers

```powershell
flutter build appbundle --dart-define=API_BASE_URL=https://your-booking-address
```

- The address must be HTTPS. Release builds do not connect to plain HTTP.
- Android needs the Android SDK. iPhone needs a Mac with Xcode: `flutter build ipa` with the same `--dart-define`.
- Before the first upload to a store: choose the final app id (`applicationId` in `android/app/build.gradle.kts`, bundle
  id in Xcode), because it can never change afterwards, and set your own signing key. The project still signs with the
  debug key.

## Where things are

| Folder | What |
| --- | --- |
| `lib/core` | Server connection, sign-in state, storage, languages, colours |
| `lib/models` | The purchase in progress: search, seats, holds, travelers |
| `lib/screens` | One file for each page |
| `lib/widgets` | Buttons, fields, cards, and forms used on several pages |
| `assets/locales` | `km.json` and `zh.json` are copies of `frontend-web/src/lib/locales`. Texts only the app uses are in `app_km.json` and `app_zh.json`. |

## Check it

```powershell
flutter analyze
```
```powershell
flutter test
```

A test fails when a text has no Khmer or Chinese translation.
