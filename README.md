# Ospyral — standalone demo

A working Django showcase of Ospyral with the **original beta interface**: the actual templates, CSS, JavaScript, menus, forms, dialogs and animations. Purchases use fictional OSP credits.

[Русская инструкция](README.ru.md) · [Architecture](docs/architecture.md)

![Ospyral home page](docs/screenshots/home.png)

## Try it locally

Requires **Python 3.12**. Run these commands from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python manage.py demo_setup
python manage.py runserver 127.0.0.1:8000
```

Open **http://127.0.0.1:8000/**. This is the original project home page and the starting point for the demo. On Windows, create the environment with `py -3.12 -m venv .venv` and activate it with `.venv\Scripts\Activate.ps1` in PowerShell.

Setup creates a fresh SQLite database, fictional accounts, three original sample texts and four locally generated illustrations. It is safe to repeat: existing purchases and balances are preserved. Once dependencies are installed, the application works offline. No API keys, `.env`, PostgreSQL, Redis, email service or blockchain node are required.

### Docker

```bash
docker compose up --build --wait
```

Open the same address. Compose binds to `127.0.0.1:8000` and stores demo state in a named volume. The local Python and Docker versions have separate databases. Keep port 8000 free before starting. Stop with `docker compose down`; the data volume is preserved.

## A two-minute walkthrough

1. Open **http://127.0.0.1:8000/**, select **Войти**, and sign in as `reader@demo.example` with password `OspyralDemo2026!`. Check the agreement box and submit the original login form.
2. Open the spiral menu and select **Библиотека**. Open a text: its full content is initially locked.
3. Follow the purchase link, agree to the rules and confirm. The original confirmation screen displays the order; the work is available on its original detail/reader screens and under **Кошельки → Покупки**.
4. Open the balance and ledger to see the debit. Switch to the author account to see the sale income.
5. Open **Мастерская** and choose a text or image album. Use **OSP** for a simulated sale. Texts support drafts and submission; albums use the original cover/page upload workflow. Demo submissions are approved locally.

The interface is in Russian. Original beta page layout and responsive behavior are retained, including its page-specific mobile scaling. Web fonts are vendored locally with their licenses; no Google Fonts request is needed at runtime.

| Role | Email | Password |
| --- | --- | --- |
| Reader | `reader@demo.example` | `OspyralDemo2026!` |
| Creator | `creator@demo.example` | `OspyralDemo2026!` |

Both shared test accounts start with **1,000 fictional OSP**. Use these credentials in the original email/password login form; changes persist until reset. You can register a separate fictional account with its own starting balance.

## What is implemented

- Original separate text library, image gallery and academy, with their native filters and sorting.
- Original dashboard, profiles, portfolios, workshop, publication forms, settings, notifications, wallet, ledger, purchase and sales screens.
- Original home, email/password login and registration screens. The single starting point is `/`; the old `/demo/` address redirects there.
- Server-enforced access to purchased text and original images; smaller watermarked previews are public.
- Atomic purchases, integer balance arithmetic, a 10% platform fee, seller settlement and an operation ledger.
- Repeat purchases are idempotent. Limited image stock cannot be oversold by competing demo requests.
- Private original downloads, encrypted text storage, CSRF protection and escaped user content.

![Original dashboard](docs/screenshots/dashboard.png)

![Original text library](docs/screenshots/catalog.png)

![Original gallery](docs/screenshots/gallery.png)

<details>
<summary>Purchased collection and mobile view</summary>

![Purchased collection](docs/screenshots/library.png)

<img src="docs/screenshots/mobile.png" width="390" alt="Ospyral catalog on a 390px mobile viewport">

</details>

Screenshots are captured in real browser viewports, enlarged to the page content where needed. This keeps fixed backgrounds and canvas effects visible throughout the image. To regenerate them with locally installed Chrome or Chromium:

```bash
python scripts/capture_screenshots.py
```

The capture script uses a temporary database and browser profile. It leaves your demo accounts and purchases intact. Capture settings are recorded in [the screenshot report](docs/screenshot-capture.json).

## Demo boundaries

**OSP credits here have no monetary value.** All purchases are simulated and settled immediately. This repository contains no live deposits, withdrawals, TON connections, Telegram bots, email verification, external exchange-rate requests or production moderation workflows.

The demo retains the original Ospyral domain models, original UI templates and static assets, form definitions and local page views. `demo/original_urls.py` preserves the beta route paths and names. Payment, email, captcha, Telegram and wallet connection boundaries use explicit offline adapters. The initial database migration is independent of production history. Administration and live external operations are outside the demo scope.

All **282 source UI files** are recorded by SHA-256 in [the source manifest](docs/original-ui-manifest.json). A browser comparison of 14 screens against the actual beta template/static directories using the same demo data found matching element geometry and computed fonts/colors. [Comparison details](docs/ui-comparison.json). The copied templates and source CSS/JS are unchanged; response middleware resolves remote assets locally and supplies two invisible compatibility fixes for the reader JSON attribute and native purchase form submission.

The session secret and content encryption key have public demo-only defaults. This configuration and Django's development server are for a local showcase, not a production deployment. Do not put private data in the shared demo accounts.

## Reset local state

This deliberately **erases all records in the isolated demo database**, including accounts you registered, works and purchases, and recreates the samples:

```bash
python manage.py demo_setup --reset --yes
```

For the Docker database:

```bash
docker compose exec demo python manage.py demo_setup --reset --yes
```

Uploaded files remain inside the local `var/` directory or Docker volume; a database reset does not delete those files.

## Checks

```bash
python -m pip check
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --noinput
```

The 31 automated tests cover purchases and settlement, retries, simultaneous purchases, last-copy stock, private content, registration, publication, escaping, CSRF, search, fractional balances, repeatable setup, source UI hashes, local assets, source confirmation/reader behavior, the canonical home-page redirect and disabled external operations. Tests use a separate SQLite file and temporary media directories.

GitHub Actions runs these checks, verifies repeatable setup and static collection, then builds and starts the Docker version with a health check. It runs after this folder is pushed to a GitHub repository.

## Repository layout

```text
demo/                  Offline adapters, settlement, original route map, seed command and tests
mysite/                Isolated Django configuration
users/                 Original models, forms, local views, templates and template tags
users/migrations/      Fresh demo schema; no production migration history
static/                Original beta static assets plus licensed offline dependencies
docs/                  Architecture notes and browser screenshots
var/                   Generated local state (ignored by Git and Docker builds)
```

The source beta's environment files, database, user uploads, bot code, deployment configuration and Git history are excluded. All sample content is fictional and generated locally. Dependencies are pinned to the versions used for verification; review updates before any broader deployment.
