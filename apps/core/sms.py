"""
SMS sending. Real SMS through Twilio's REST API when TWILIO_* is set in .env
(no extra package needed); otherwise the SMS is saved in the dev inbox and printed.
"""

import base64
import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

logger = logging.getLogger("apps.sms")


def send_sms(to, body):
    """Send one SMS. Returns (ok, error_text)."""
    from .models import OutboxMessage

    if not settings.SMS_CONFIGURED:
        OutboxMessage.objects.create(channel="sms", to=to, body=body, status="dev")
        logger.info("[DEV INBOX] SMS to %s: %s", to, body)
        return True, ""

    url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
    data = urllib.parse.urlencode({"To": to, "From": settings.TWILIO_FROM_NUMBER, "Body": body}).encode()
    token = base64.b64encode(f"{settings.TWILIO_ACCOUNT_SID}:{settings.TWILIO_AUTH_TOKEN}".encode()).decode()
    request = urllib.request.Request(url, data=data, headers={"Authorization": f"Basic {token}"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            json.loads(response.read() or b"{}")
        OutboxMessage.objects.create(channel="sms", to=to, body=body, status="sent")
        return True, ""
    except urllib.error.HTTPError as exc:
        try:
            error = json.loads(exc.read()).get("message", str(exc))
        except Exception:
            error = str(exc)
    except Exception as exc:  # network problem
        error = str(exc)
    OutboxMessage.objects.create(channel="sms", to=to, body=body, status="failed", error=error[:500])
    logger.error("SMS to %s failed: %s", to, error)
    return False, error
