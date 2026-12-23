"""Merchant-name normalisation and a small catalogue of well-known services.

The catalogue is plain reference data (name, category, typical alternatives);
it contains no prices because those differ by country and change often.
"""
import re

# key (matched as a substring of the cleaned description) -> (display name, category)
KNOWN_SERVICES: dict[str, tuple[str, str]] = {
    "NETFLIX": ("Netflix", "Entertainment"),
    "SPOTIFY": ("Spotify", "Music"),
    "YOUTUBE": ("YouTube Premium", "Entertainment"),
    "GOOGLE YOUTUBE": ("YouTube Premium", "Entertainment"),
    "AMAZON PRIME": ("Amazon Prime", "Shopping"),
    "PRIME VIDEO": ("Amazon Prime", "Shopping"),
    "DISNEY": ("Disney+", "Entertainment"),
    "HOTSTAR": ("Disney+ Hotstar", "Entertainment"),
    "HULU": ("Hulu", "Entertainment"),
    "HBO": ("HBO Max", "Entertainment"),
    "APPLE.COM/BILL": ("Apple Services", "Cloud & Software"),
    "APPLE MUSIC": ("Apple Music", "Music"),
    "ICLOUD": ("iCloud", "Cloud & Software"),
    "GOOGLE ONE": ("Google One", "Cloud & Software"),
    "GOOGLE STORAGE": ("Google One", "Cloud & Software"),
    "DROPBOX": ("Dropbox", "Cloud & Software"),
    "MICROSOFT 365": ("Microsoft 365", "Cloud & Software"),
    "OFFICE 365": ("Microsoft 365", "Cloud & Software"),
    "ADOBE": ("Adobe", "Cloud & Software"),
    "NOTION": ("Notion", "Cloud & Software"),
    "GITHUB": ("GitHub", "Cloud & Software"),
    "OPENAI": ("OpenAI / ChatGPT", "Cloud & Software"),
    "CHATGPT": ("OpenAI / ChatGPT", "Cloud & Software"),
    "ANTHROPIC": ("Claude", "Cloud & Software"),
    "CANVA": ("Canva", "Cloud & Software"),
    "ZOOM": ("Zoom", "Cloud & Software"),
    "LINKEDIN": ("LinkedIn Premium", "Cloud & Software"),
    "AUDIBLE": ("Audible", "Music"),
    "KINDLE": ("Kindle Unlimited", "Entertainment"),
    "SONYLIV": ("SonyLIV", "Entertainment"),
    "ZEE5": ("ZEE5", "Entertainment"),
    "JIOCINEMA": ("JioCinema", "Entertainment"),
    "JIOSAAVN": ("JioSaavn", "Music"),
    "GAANA": ("Gaana", "Music"),
    "PLAYSTATION": ("PlayStation Plus", "Gaming"),
    "XBOX": ("Xbox Game Pass", "Gaming"),
    "NINTENDO": ("Nintendo Online", "Gaming"),
    "STEAM": ("Steam", "Gaming"),
    "DUOLINGO": ("Duolingo", "Education"),
    "COURSERA": ("Coursera", "Education"),
    "UDEMY": ("Udemy", "Education"),
    "SKILLSHARE": ("Skillshare", "Education"),
    "MEDIUM": ("Medium", "News & Reading"),
    "NYTIMES": ("NY Times", "News & Reading"),
    "NEW YORK TIMES": ("NY Times", "News & Reading"),
    "GYM": ("Gym Membership", "Health & Fitness"),
    "CULT FIT": ("Cult.fit", "Health & Fitness"),
    "CULTFIT": ("Cult.fit", "Health & Fitness"),
    "PELOTON": ("Peloton", "Health & Fitness"),
    "FITNESS": ("Fitness Membership", "Health & Fitness"),
    "NORDVPN": ("NordVPN", "Cloud & Software"),
    "EXPRESSVPN": ("ExpressVPN", "Cloud & Software"),
    "AIRTEL": ("Airtel", "Utilities"),
    "JIO": ("Jio", "Utilities"),
}

# Merchants whose repeated charges are habits/retail, not subscriptions.
NON_SUBSCRIPTION_HINTS = (
    "SWIGGY", "ZOMATO", "UBER", "OLA", "RAPIDO", "STARBUCKS", "MCDONALD", "DOMINO", "KFC",
    "GROCER", "SUPERMARKET", "BIGBASKET", "BLINKIT", "ZEPTO", "DMART", "WALMART", "TARGET",
    "PETROL", "FUEL", "SHELL", "ATM", "CASH", "RESTAURANT", "CAFE", "COFFEE", "MART", "STORE",
    "FLIPKART", "MYNTRA", "TRANSFER", "NEFT", "IMPS", "RENT", "EMI",
)

# Alternatives to suggest (no prices; savings are only ever *estimates*).
ALTERNATIVES: dict[str, str] = {
    "Netflix": "Switch to a cheaper or ad-supported plan, or share a family plan.",
    "Spotify": "Consider a Duo/Family plan if you can split the cost.",
    "YouTube Premium": "A family plan or YouTube Music-only tier is usually cheaper.",
    "Amazon Prime": "Check whether a monthly vs. annual plan, or a student/Prime Lite plan, fits better.",
    "Disney+": "Look for an annual or ad-supported tier.",
    "Disney+ Hotstar": "Look for an annual or mobile-only tier.",
    "Microsoft 365": "Family plan or free web versions of Office may be enough.",
    "Adobe": "Single-app plans are cheaper than the full suite.",
    "Google One": "A smaller storage tier may be enough.",
    "iCloud": "A smaller storage tier may be enough.",
    "Dropbox": "Compare with the free tier or a smaller plan.",
}

# Services that commonly offer family/duo/shared plans (generic guidance only - no prices).
FAMILY_SHARE_SERVICES = {
    "Spotify", "YouTube Premium", "Netflix", "Apple Music", "iCloud", "Google One", "Microsoft 365", "Amazon Prime",
    "Disney+", "Disney+ Hotstar", "Dropbox", "Audible",
}

_NOISE_PREFIXES =re.compile(
    r"^(?:(?:POS|ECOM|UPI|NEFT|IMPS|ACH|DEBIT CARD|CREDIT CARD|CARD|PURCHASE|PAYMENT TO|PAYMENT|PMT|"
    r"RECURRING|AUTOPAY|AUTO PAY|SI|MANDATE|E-?MANDATE|DIRECT DEBIT|DD|SQ|PAYPAL|TST|SP)\s*[*:/\-]*\s*)+"
)
_TRAILING_NOISE = re.compile(
    r"(?:\b(?:LTD|LIMITED|PVT|PRIVATE|INC|LLC|CORP|CO|COM|IN|US|UK|WWW|HTTPS?)\b|\.COM|\.IN|\.NET|\.ORG)",
)


def clean_description(desc: str) -> str:
    d = (desc or "").upper().strip()
    d = re.sub(r"\s+", " ", d)
    return d


def normalize_merchant(description: str) -> str:
    """Return a stable, human-readable merchant key for a raw bank description."""
    d = clean_description(description)
    for key, (name, _cat) in KNOWN_SERVICES.items():
        if key in d:
            return name
    d = _NOISE_PREFIXES.sub("", d)
    d = d.split("*")[0] if "*" in d[2:] else d.replace("*", " ")  # "NAME*REF123" -> "NAME"
    d = re.sub(r"\b\d{4,}\b", " ", d)  # reference numbers
    d = re.sub(r"\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b", " ", d)  # embedded dates
    d = re.sub(r"[#@]\S+", " ", d)
    d = _TRAILING_NOISE.sub(" ", d)
    d = re.sub(r"[^A-Z0-9&+ ]", " ", d)
    d = re.sub(r"\s+", " ", d).strip()
    words = d.split(" ")[:3]
    d = " ".join(w for w in words if w)
    return d.title() if d else "Unknown"


def guess_category(merchant: str) -> str:
    up = merchant.upper()
    for _key, (name, cat) in KNOWN_SERVICES.items():
        if name.upper() == up:
            return cat
    return "Other"


def is_known_service(merchant: str) -> bool:
    return any(name.upper() == merchant.upper() for name, _ in KNOWN_SERVICES.values())


def looks_non_subscription(merchant: str) -> bool:
    up = merchant.upper()
    return any(h in up for h in NON_SUBSCRIPTION_HINTS)
