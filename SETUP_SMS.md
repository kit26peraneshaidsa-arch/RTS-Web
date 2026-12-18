# Real SMS OTP Setup Guide (Under 2 Minutes)

This application sends **real 6-digit login and pickup OTPs** directly to citizens' mobile numbers using a **Local Android SMS Gateway** (zero cloud accounts or fees), **Twilio**, or **Fast2SMS**. Raw OTPs are never returned in API responses or shown on screen.

---

## Option A: Local Android SMS Gateway (Zero Cloud Accounts / Free Local Wi-Fi)

Uses the open-source **SMS Gateway for Android** app in **Local Server** mode on an Android phone connected to the same Wi-Fi network or mobile hotspot as this PC.

1. Install **SMS Gateway for Android** (`capcom6/android-sms-gateway`) on your Android phone and grant **SMS** permission.
2. Open the app, enable **Local Server**, and note the displayed **Local IP URL** (e.g. `http://192.168.1.50:8080`), **Username**, and **Password**.
3. Copy `.env.example` to `.env` in the project root:
   ```bat
   copy .env.example .env
   ```
4. Set these values in `.env`:
   ```env
   SMS_PROVIDER=android_gateway
   ANDROID_SMS_URL=http://192.168.1.50:8080
   ANDROID_SMS_USER=sms
   ANDROID_SMS_PASSWORD=your_app_password
   SESSION_SECRET=replace-with-random-64-char-hex
   ```
5. Restart `server.py` (`start.bat`), open `http://localhost:3000/`, register a real mobile number, and verify that Login & Pickup OTPs arrive straight from your Android device!

> **Troubleshooting:** If the server logs a connection or timeout error, confirm the phone and PC are on the **same Wi-Fi or hotspot**, the **Local Server** toggle is ON in the Android app, and the IP/port in `ANDROID_SMS_URL` matches the phone screen.

---

## Option B: Twilio (India `+91`, Sri Lanka `+94` & Global)

1. Sign in to [Twilio Console](https://console.twilio.com/) and copy your **Account SID**, **Auth Token**, and a **Twilio Phone Number** (capable of sending SMS).
2. Copy `.env.example` to `.env` in the project root:
   ```bat
   copy .env.example .env
   ```
3. Set these values in `.env`:
   ```env
   SMS_PROVIDER=twilio
   TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   TWILIO_FROM_NUMBER=+1XXXXXXXXXX
   SESSION_SECRET=replace-with-random-64-char-hex
   ```
4. If using a Twilio Trial account, add your test mobile number under **Verified Caller IDs** in Twilio Console.
5. Restart `server.py` (`start.bat`), open `http://localhost:3000/`, register your real phone number, and receive your real SMS OTP!

---

## Option C: Fast2SMS (India `+91` 10-Digit Numbers)

1. Sign in to [Fast2SMS](https://www.fast2sms.com/) and open **Dev API** to copy your **API Authorization Key**.
2. Copy `.env.example` to `.env` in the project root.
3. Set these values in `.env`:
   ```env
   SMS_PROVIDER=fast2sms
   FAST2SMS_API_KEY=your_fast2sms_api_key_here
   SESSION_SECRET=replace-with-random-64-char-hex
   ```
4. Restart `server.py` (`start.bat`).
5. Register any 10-digit Indian mobile number on `http://localhost:3000/` to receive real Login & Pickup SMS OTPs.
