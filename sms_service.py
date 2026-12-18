"""Real SMS OTP Dispatch Service (Twilio, Fast2SMS & Local Android SMS Gateway)."""

import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request


def get_sms_provider() -> str:
    return os.environ.get("SMS_PROVIDER", "unconfigured").strip().lower()


def send_sms(phone_e164: str, message: str) -> dict:
    """
    Dispatch a real SMS using Twilio, Fast2SMS, or Local Android SMS Gateway via .env.
    Never returns the OTP or leaks it to any client response.
    """
    provider = get_sms_provider()

    if provider == "twilio":
        return _send_via_twilio(phone_e164, message)
    if provider == "fast2sms":
        return _send_via_fast2sms(phone_e164, message)
    if provider == "android_gateway":
        return _send_via_android_gateway(phone_e164, message)

    print(
        "[SMS SETUP REQUIRED] SMS_PROVIDER is 'unconfigured'. "
        "Configure .env with SMS_PROVIDER=android_gateway, twilio, or fast2sms (see SETUP_SMS.md). "
        f"SMS delivery to {phone_e164} was blocked without leaking OTP to browser."
    )
    return {
        "sent": False,
        "provider": "unconfigured",
        "error": "SMS gateway is not configured on the server. Administrator must configure android_gateway, twilio, or fast2sms in .env (see SETUP_SMS.md).",
    }


def _send_via_twilio(phone_e164: str, message: str) -> dict:
    sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
    token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
    from_num = os.environ.get("TWILIO_FROM_NUMBER", "").strip()

    if not (sid and token and from_num):
        print("[SMS ERROR] Missing TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, or TWILIO_FROM_NUMBER in .env.")
        return {
            "sent": False,
            "provider": "twilio",
            "error": "Twilio credentials incomplete in server .env configuration.",
        }

    url = f"https://api.twilio.com/2010-04-01/Accounts/{urllib.parse.quote(sid)}/Messages.json"
    body = urllib.parse.urlencode({"To": phone_e164, "From": from_num, "Body": message}).encode("utf-8")
    auth = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Basic {auth}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {"sent": True, "provider": "twilio", "sid": data.get("sid")}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        print(f"[TWILIO ERROR] HTTP {exc.code}: {err_body}")
        return {"sent": False, "provider": "twilio", "error": f"Twilio SMS delivery failed (HTTP {exc.code})."}
    except Exception as exc:
        print(f"[TWILIO ERROR] {exc}")
        return {"sent": False, "provider": "twilio", "error": "Unable to reach Twilio SMS API."}


def _send_via_fast2sms(phone_e164: str, message: str) -> dict:
    api_key = os.environ.get("FAST2SMS_API_KEY", "").strip()
    if not api_key:
        print("[SMS ERROR] Missing FAST2SMS_API_KEY in .env.")
        return {
            "sent": False,
            "provider": "fast2sms",
            "error": "Fast2SMS API key is missing in server .env configuration.",
        }

    # Fast2SMS expects 10-digit Indian mobile numbers
    digits = "".join(ch for ch in phone_e164 if ch.isdigit())
    if digits.startswith("91") and len(digits) == 12:
        indian_10 = digits[2:]
    elif len(digits) == 10:
        indian_10 = digits
    else:
        return {
            "sent": False,
            "provider": "fast2sms",
            "error": "Fast2SMS supports 10-digit Indian (+91) mobile numbers only. Use Twilio for international numbers.",
        }

    payload = json.dumps({
        "route": "q",
        "message": message,
        "language": "english",
        "numbers": indian_10,
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://www.fast2sms.com/dev/bulkV2",
        data=payload,
        headers={
            "authorization": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("return") is True:
                return {"sent": True, "provider": "fast2sms", "request_id": data.get("request_id")}
            print(f"[FAST2SMS ERROR] {data}")
            return {"sent": False, "provider": "fast2sms", "error": "Fast2SMS rejected the SMS request."}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        print(f"[FAST2SMS ERROR] HTTP {exc.code}: {err_body}")
        return {"sent": False, "provider": "fast2sms", "error": f"Fast2SMS API error (HTTP {exc.code})."}
    except Exception as exc:
        print(f"[FAST2SMS ERROR] {exc}")
        return {"sent": False, "provider": "fast2sms", "error": "Unable to reach Fast2SMS API."}


def _format_android_recipient(phone_input: str) -> str:
    """Convert 10-digit Indian numbers to +91XXXXXXXXXX; preserve existing E.164 numbers."""
    cleaned = re.sub(r"[\s\-()]", "", str(phone_input or "").strip())
    if re.fullmatch(r"\+\d{8,15}", cleaned):
        return cleaned
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 11 and digits.startswith("0"):
        return f"+91{digits[1:]}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    return cleaned


def _send_via_android_gateway(phone_e164: str, message: str) -> dict:
    base_url = os.environ.get("ANDROID_SMS_URL", "").strip()
    user = os.environ.get("ANDROID_SMS_USER", "").strip()
    password = os.environ.get("ANDROID_SMS_PASSWORD", "").strip()

    if not (base_url and user and password):
        print(
            "[ANDROID SMS ERROR] Missing ANDROID_SMS_URL, ANDROID_SMS_USER, or ANDROID_SMS_PASSWORD in .env."
        )
        return {
            "sent": False,
            "provider": "android_gateway",
            "error": "Android SMS Gateway credentials incomplete in server .env configuration.",
        }

    recipient_phone = _format_android_recipient(phone_e164)
    url = f"{base_url.rstrip('/')}/message"
    auth = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    payload = json.dumps({
        "textMessage": {"text": message},
        "phoneNumbers": [recipient_phone],
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Basic {auth}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw_body = resp.read().decode("utf-8", errors="ignore")
            if resp.status in (200, 201, 202):
                resp_id = None
                try:
                    resp_id = json.loads(raw_body).get("id")
                except Exception:
                    pass
                return {"sent": True, "provider": "android_gateway", "id": resp_id}
            print(f"[ANDROID SMS ERROR] Unexpected HTTP {resp.status} from {url}")
            return {
                "sent": False,
                "provider": "android_gateway",
                "error": f"Android SMS Gateway returned HTTP {resp.status}.",
            }
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        print(f"[ANDROID SMS ERROR] HTTP {exc.code} from {url}: {err_body}")
        return {
            "sent": False,
            "provider": "android_gateway",
            "error": f"Android SMS Gateway rejected the request (HTTP {exc.code}). Verify ANDROID_SMS_USER and ANDROID_SMS_PASSWORD.",
        }
    except Exception as exc:
        print(
            f"[ANDROID SMS ERROR] Could not connect to {url} ({exc}). "
            "Check that the Android phone's 'SMS Gateway for Android' Local Server is running "
            "and connected to the same Wi-Fi network or mobile hotspot as this PC."
        )
        return {
            "sent": False,
            "provider": "android_gateway",
            "error": "Unable to reach Android SMS Gateway Local Server. Check that the phone's Local Server is running on the same Wi-Fi/hotspot.",
        }

