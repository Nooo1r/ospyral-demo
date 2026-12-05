# Standalone demo architecture

The demo preserves the beta's `users/models.py` unchanged, including `CustomUser`, `Profile`, `TextProduct`, `Artwork`, their order models, `CryptoWallet` and `LedgerEntry`. It uses a new initial migration rather than the beta's historical PostgreSQL/data migrations. The demo database cannot be used as a replacement for the beta database.

The original model module also defines additional domains. The demo now reuses the original forms, template tags, context processors, local page views and their domain services. It does not import production settings, bot modules, blockchain clients or original payment settlement code. `demo/original_urls.py` preserves the beta's URL paths/names and explicitly routes external operations to offline boundaries.

```mermaid
flowchart LR
    Browser[Browser] --> Routes[Original routes and local page views]
    Routes --> Auth[Django sessions + CSRF]
    Routes --> Forms[Original publication forms]
    Routes --> Access[Author or completed purchase]
    Routes --> Settlement[demo.services.purchase]
    Forms --> Models[Original Ospyral domain models]
    Access --> Models
    Settlement --> Models
    Models --> DB[(Isolated SQLite database)]
    Access --> Private[Private originals / encrypted text]
    Routes --> UI[Original templates, CSS and JS]
```

## Purchases

`demo.services.purchase` retrieves the server-side price, checks listing state, currency, ownership, existing orders and available balance, then creates the order and three ledger entries in one transaction. Prices and balances use integer millionths of OSP. The buyer pays the full amount, the seller receives 90%, and the fictional platform account receives 10%.

SQLite is configured with `transaction_mode=IMMEDIATE` and a 20-second lock timeout. This serializes competing writes before product and balance checks. `select_for_update` documents the rows that would need locks on PostgreSQL. Separate-connection tests verify that parallel retries charge once and competing buyers cannot both buy the last artwork copy. This is suitable for a small local demo; it is not a performance claim for a production marketplace.

Text orders store price/title snapshots. Artwork orders use the original artwork-order schema and record their charged amount in minor units. A completed order grants access. Demo purchases settle immediately: no live payment, quote, hold, dispute or refund workflow is invoked.

## Content access

Text content uses the original Fernet encryption helpers, with an explicitly public demo key. Views render full content only for its author or a completed purchaser. Originals live in `var/media/`; the app does not mount that storage as public `/media/` files. Original templates use `ImageField` URLs under `/private-media/`; an authenticated handler resolves each file against model records and checks the purchase or ownership before serving an original. Source page/image viewer and download endpoints also check access.

`demo.art.prepare_preview` creates JPEG previews with a maximum side of 480px and a demo watermark. Uploads use the beta's actual forms and their image validation/normalization. Sample album pages point to locally generated files; no beta user uploads are copied.

## Startup and state

`python manage.py demo_setup` applies migrations and seeds missing sample records. Starting balances use unique ledger references to avoid repeated credits. `--reset --yes` explicitly flushes the isolated database before reseeding. Reset does not delete stored files, so it may leave unused local media. All generated state is under ignored `var/` or the Docker volume.

The runtime includes Django, Pillow, cryptography and the beta's form/template dependencies (`widget_tweaks`, crispy forms/Bootstrap, CSP tags, bleach and pyotp), with transitive dependencies captured in `requirements-lock.txt`. No Celery or Redis process runs. All browser assets are local. Docker uses a non-root user, a loopback-only published port, a persistent volume and an HTTP health check.

## Scope

## Interface fidelity

The beta's entire `users/templates/` and `static/` trees were copied without changing their contents. This includes the actual home/login/registration screens, dashboard, library, gallery, academy, profiles, portfolio, workshop, publication forms, settings, wallet, dialogs and animations. `docs/original-ui-manifest.json` records SHA-256 hashes for all 282 original UI files. Git attributes preserve their original line endings. Automated tests verify the manifest after checkout.

`demo.middleware.OfflineAssetsMiddleware` replaces remote font/SortableJS URLs in rendered responses with local copies, without editing source templates. Font licenses and source URLs are included under `static/vendor/offline/`. Captcha and TON SDK URLs resolve to explicit offline adapters, so live integrations are not initialized.

Two compatibility repairs happen outside the unchanged source files: reader JSON originally escaped for JavaScript is converted to a correctly escaped HTML data attribute, and a small checkout adapter uses the source form's native POST/`purchase_done` flow (the beta AJAX script expects receipt IDs absent from its template). No new checkout layout is introduced.

`docs/ui-comparison.json` records a browser comparison of 14 pages against the actual beta template/static directories on identical isolated demo data at a 1440×1050 viewport. DOM geometry and computed font/color/background styles matched with animations held to a deterministic frame. Screenshots cover those screens, the native purchase receipt, reader and a 390px phone viewport. Original page-specific viewport/scaling behavior is retained, including a 980px layout viewport on the text catalog at phone size.

README images are regenerated by `scripts/capture_screenshots.py` using a disposable database, local server and Chrome profile. The capture enlarges the actual desktop viewport to fit the document, up to 4,000px, then captures only that viewport. It never requests a screenshot clip beyond the viewport: that caused the original dashboard/workshop images to show white regions below fixed backgrounds. This capture-only change leaves the source templates, CSS and JavaScript untouched. Actual viewport sizes and image hashes are recorded in `docs/screenshot-capture.json`.

Small local view fixes initialize the beta catalog's missing NSFW default, support Unicode case-insensitive search on SQLite, and retain access to a purchased last artwork copy. These affect server behavior, not templates, styles or source JavaScript. Creation keeps the original draft/upload/submit forms, with local automatic approval on submission.

No production secrets, `.env` files, source database, user uploads, bots, deployment credentials or original Git history are included. Static assets belonging to the original public pages, including the resume page/photo, are retained to preserve that interface. The public defaults and shared accounts are deliberate demo fixtures. The original home page at `/` is the sole demo entry point. The old `/demo/` route permanently redirects to `/`, and its standalone launcher template has been removed. Test accounts use the original email/password login form. No banner or replacement design is injected into the original pages.
