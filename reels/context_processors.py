from pathlib import Path

# Logo is stored as a base64 data URI and inlined in templates (no extra request).
_LOGO_PATH = Path(__file__).resolve().parent / "logo_b64.txt"
LOGO_DATA_URI = _LOGO_PATH.read_text().strip()


def branding(request):
    return {
        "LOGO_DATA_URI": LOGO_DATA_URI,
        "BRAND_NAME": "NWX Global Services",
        "BRAND_SITE": "https://nwxglobalservices.com",
    }
