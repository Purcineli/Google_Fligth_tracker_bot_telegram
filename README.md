# Flight Tickets Monitor

Monitors a Google Flights search page every 5 minutes and sends a Telegram notification when the price changes. Also sends an hourly status update so you always know the monitor is alive.

## How it works

- Opens the Google Flights URL in a headless Chromium browser (using Playwright)
- Reads all `aria-label="... Reais brasileiros"` spans and picks the lowest price
- Sends a Telegram message **immediately on any price change**
- Sends a **hourly heartbeat** message if the price hasn't changed
- Persists the last known price to `.last_price` so restarts don't trigger false alerts

## Telegram notifications

**Price changed:**
```
✈️ Preço do voo alterado!
Antes: R$ 9.303
Agora: R$ 8.950 (📉 -353 BRL)

Ver no Google Flights
```

**Hourly heartbeat:**
```
🔔 Atualização horária
Preço atual: R$ 8.950 (sem alteração)

Ver no Google Flights
```

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. Configure credentials

Copy the example env file and fill in your values:

```bash
cp .env.example .env
```

```env
TELEGRAM_BOT_TOKEN=123456789:ABCdefGhIJKlmNoPQRsTUVwxYZ
TELEGRAM_CHAT_ID=987654321
```

**Getting your credentials:**
- **Bot token** — message [@BotFather](https://t.me/BotFather) on Telegram, send `/newbot`, follow the steps
- **Chat ID** — message [@userinfobot](https://t.me/userinfobot) on Telegram, it replies with your ID

### 3. Run

```bash
python flight_monitor.py
```

The monitor runs indefinitely. Use `Ctrl+C` to stop it.

## Configuration

All tuneable constants are at the top of `flight_monitor.py`:

| Constant | Default | Description |
|---|---|---|
| `FLIGHT_URL` | Google Flights URL | The search page to monitor |
| `CHECK_INTERVAL_SECONDS` | `300` (5 min) | How often to scrape |
| `NOTIFY_INTERVAL_SECONDS` | `3600` (1 hour) | How often to send a heartbeat if price is unchanged |

## Requirements

- Python 3.10+
- A Telegram bot and your chat ID
