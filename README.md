# deals-refresh

Scheduled GitHub Actions menu refresh for Michigan Deals and Ohio Deals.

- Publishes encrypted `menu.enc`, `alpr.enc`, `manifest.json`, and public OpenStreetMap `map/` data to:
  - `itsb4685-arch/mi-deals-menu`
  - `itsb4685-arch/oh-deals-menu`
- Runs at **8:00 AM and 5:00 PM America/New_York** (DST-aware) plus manual `workflow_dispatch`.
- Stores zero secrets and zero decrypted menus in this repository. Intermediate last-good fallback data is stored encrypted with AES-256-GCM in GitHub Actions cache.
- Includes a sharp-drop guard (`scripts/guard.py`) that refuses to publish if item counts fall below the minimum floor or drop more than 40% below the currently published live menu.
- Brand Pages and Telegram alerts are not run from GitHub Actions.

## Required Repository Secrets
- `TELEGRAM_BOT_PASSWORD` — menu encryption password (same password used by the apps)
- `GH_PUSH_TOKEN` — GitHub token with write access to `itsb4685-arch/mi-deals-menu` and `itsb4685-arch/oh-deals-menu`

## Activating the Workflow
The workflow file is staged at `workflows/refresh-menus.yml`. Move or copy it to `.github/workflows/refresh-menus.yml` (requires a token with `workflow` scope or creating it in the GitHub web UI) to enable the schedule and manual `workflow_dispatch` button.
