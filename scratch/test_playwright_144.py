"""
Final working test - Google/Bing search as phone lookup fallback
"""
import asyncio
from playwright.async_api import async_playwright

async def test_search_fallback(phone: str):
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--ignore-certificate-errors", "--no-sandbox",
                  "--disable-blink-features=AutomationControlled"]
        )
        context = await browser.new_context(
            ignore_https_errors=True,
            locale="he-IL",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.6099.109 Safari/537.36",
            viewport={"width": 1366, "height": 768},
        )
        await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        page = await context.new_page()

        # Use Google search as the universal phone reverse lookup (most robust)
        import urllib.parse
        queries = [
            (f"https://www.google.com/search?q={urllib.parse.quote(phone + ' מי מתקשר')}", "google-he"),
            (f"https://www.bing.com/search?q={urllib.parse.quote(phone + ' Israel phone lookup')}", "bing"),
        ]

        for url, label in queries:
            try:
                await page.goto(url, timeout=15000)
                await page.wait_for_load_state("domcontentloaded", timeout=8000)
                await page.wait_for_timeout(1500)
                title = await page.title()
                body = await page.inner_text("body")
                print(f"\n[{label}] Title: {title}")
                print(f"Body[:800]:\n{body[:800]}")
            except Exception as e:
                print(f"[{label}] Error: {e}")

        await browser.close()

asyncio.run(test_search_fallback("0527210315"))
