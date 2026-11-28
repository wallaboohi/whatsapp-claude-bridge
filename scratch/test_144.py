import urllib.request, urllib.parse, json, ssl, re

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0",
    "Accept": "text/html,*/*",
    "Accept-Language": "he-IL,he;q=0.9",
}

phone = "0527210315"

# Playwright approach - render JS pages
# Try spamcalls international format
tests = [
    ("spamcalls il", f"https://spamcalls.net/il/phone/{phone}"),
    ("spamcalls 972", f"https://spamcalls.net/il/phone/972{phone[1:]}"),
    ("whorang IL", f"https://www.whorang.com/il/who-called-me/{phone}"),
    ("numberspam", f"https://www.numberspam.com/he/{phone}"),
    ("whodidthatcall", f"https://www.whodidthatcall.com/details/{phone}"),
    # Israeli-specific
    ("callermiddle", f"https://caller.guru/phone/IL/{phone}"),
    ("calleridtest", f"https://calleridtest.com/api/lookup/{phone}"),
]

for label, u in tests:
    try:
        req = urllib.request.Request(u, headers=headers)
        with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
            ct = resp.headers.get("Content-Type","")
            print(f"OK [{label}] ct={ct[:40]}")
            names = re.findall(r"[\u05d0-\u05ea]{2,15}(?:\s[\u05d0-\u05ea]{2,15})?", body[:5000])
            print(f"  Hebrew tokens: {list(set(names))[:8]}")
            # check if has name data
            if "name" in body.lower() or "caller" in body.lower():
                print(f"  *HAS NAME DATA*: {body[:400]}")
    except Exception as e:
        print(f"FAIL [{label}]: {e}")
    print("---")
