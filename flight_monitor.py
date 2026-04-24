"""
Google Flights price monitor — checks every 5 minutes and sends
a Telegram message only when the price changes.

Setup:
    pip install playwright requests python-dotenv
    playwright install chromium

Configuration:
    Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in a .env file
    or as environment variables.
"""

import asyncio
import logging
import os
import re
import time
from pathlib import Path

import requests
from dotenv import load_dotenv
from playwright.async_api import async_playwright

load_dotenv()

# ── configuration ──────────────────────────────────────────────────────────
FLIGHT_URL = (
    "https://www.google.com/travel/flights/search?tfs=CBwQAhoeEgoyMDI2LTA2LTA0agcI"
    "ARIDR1JVcgcIARIDU1ZPGh4SCjIwMjYtMDYtMjdqBwgBEgNTVk9yBwgBEgNHUlVAAUgBcAGCAQsI"
    "____________AZgBAQ&tfu=EgYIABAAGAA&hl=pt-BR&gl=BR"
)
CHECK_INTERVAL_SECONDS = 5 * 60   # 5 minutes
NOTIFY_INTERVAL_SECONDS = 60 * 60  # 1 hour
PRICE_FILE = Path(__file__).parent / ".last_price"

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)


# ── telegram ────────────────────────────────────────────────────────────────

def send_telegram(text: str) -> bool:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        log.warning("Telegram credentials not set — skipping notification.")
        return False
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"},
            timeout=10,
        )
        resp.raise_for_status()
        log.info("Telegram message sent.")
        return True
    except Exception as exc:
        log.error("Failed to send Telegram message: %s", exc)
        return False


# ── scraper ─────────────────────────────────────────────────────────────────

async def scrape_price() -> str | None:
    """Return the lowest price found on the page as a plain string (e.g. '9.303'),
    or None if not found."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 900},
            locale="pt-BR",
        )
        # Mask navigator.webdriver so Google doesn't block the automated browser
        await context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        page = await context.new_page()

        try:
            log.info("Loading Google Flights page…")
            await page.goto(FLIGHT_URL, wait_until="domcontentloaded", timeout=60_000)

            # Wait for at least one price element to appear (JS renders after load)
            await page.wait_for_selector(
                "span[aria-label*='Reais brasileiros']", timeout=60_000
            )

            # Collect all BRL price labels
            elements = await page.query_selector_all(
                "span[aria-label*='Reais brasileiros']"
            )

            prices: list[int] = []
            for el in elements:
                label = await el.get_attribute("aria-label")
                if label:
                    # aria-label looks like "9303 Reais brasileiros"
                    match = re.search(r"(\d[\d\s]*)\s+Reais", label)
                    if match:
                        raw = match.group(1).replace(" ", "")
                        prices.append(int(raw))

            if not prices:
                log.warning("No BRL prices found on the page.")
                return None

            lowest = min(prices)
            # Format like the page: "9.303"
            formatted = f"{lowest:,}".replace(",", ".")
            log.info("Prices found: %s  →  lowest: R$ %s", prices, formatted)
            return formatted

        except Exception as exc:
            log.error("Scrape error: %s", exc)
            return None
        finally:
            await browser.close()


# ── persistence ──────────────────────────────────────────────────────────────

def load_last_price() -> str | None:
    if PRICE_FILE.exists():
        return PRICE_FILE.read_text(encoding="utf-8").strip() or None
    return None


def save_last_price(price: str) -> None:
    PRICE_FILE.write_text(price, encoding="utf-8")


# ── main loop ────────────────────────────────────────────────────────────────

async def main() -> None:
    log.info("Flight price monitor started.")
    log.info("URL: %s", FLIGHT_URL)
    log.info("Interval: every %d seconds", CHECK_INTERVAL_SECONDS)

    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        log.warning(
            "TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID are not set. "
            "Notifications will be skipped."
        )

    last_price = load_last_price()
    if last_price:
        log.info("Last known price loaded from disk: R$ %s", last_price)

    last_notified_at = 0.0  # force a notification on the first successful scrape

    while True:
        current_price = await scrape_price()
        now = time.monotonic()

        if current_price is None:
            log.warning("Could not retrieve price — will retry next cycle.")
        elif current_price != last_price:
            direction = ""
            if last_price is not None:
                try:
                    old_val = int(last_price.replace(".", ""))
                    new_val = int(current_price.replace(".", ""))
                    diff = new_val - old_val
                    direction = f" (📉 {diff:+,} BRL)".replace(",", ".") if diff < 0 else f" (📈 +{diff:,} BRL)".replace(",", ".")
                except ValueError:
                    pass

            msg = (
                f"✈️ <b>Preço do voo alterado!</b>\n"
                f"Antes: R$ {last_price or 'desconhecido'}\n"
                f"Agora: R$ {current_price}{direction}\n\n"
                f"<a href=\"{FLIGHT_URL}\">Ver no Google Flights</a>"
            )
            log.info("Price changed: %s → %s", last_price, current_price)
            send_telegram(msg)
            last_price = current_price
            last_notified_at = now
            save_last_price(current_price)
        else:
            log.info("Price unchanged: R$ %s", current_price)
            if now - last_notified_at >= NOTIFY_INTERVAL_SECONDS:
                msg = (
                    f"🔔 <b>Atualização horária</b>\n"
                    f"Preço atual: R$ {current_price} (sem alteração)\n\n"
                    f"<a href=\"{FLIGHT_URL}\">Ver no Google Flights</a>"
                )
                log.info("Sending hourly status notification.")
                send_telegram(msg)
                last_notified_at = now

        log.info("Next check in %d seconds…", CHECK_INTERVAL_SECONDS)
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    asyncio.run(main())
