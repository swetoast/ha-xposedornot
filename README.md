# XposedOrNot for Home Assistant

Keyless Home Assistant custom integration targeting **Home Assistant 2026.12.xx** for monitoring email addresses via the [XposedOrNot v1 API](https://xposedornot.com/api_doc).

## What's New in 0.4.0
- **Reconfigure flow** (`async_step_reconfigure`) to update label or email without losing history.
- **Diagnostics** (`diagnostics.py`) with email redaction via `async_redact_data`.
- **Translated exceptions** in `coordinator.py` and `translations/en.json`.
- **New entities:** `latest_breach_date` timestamp sensor and `refresh` button.
- **Clean text-only brand images:** `brand/icon.png`, `brand/icon@2x.png`, `brand/logo.png`, `brand/logo@2x.png`.

## Marketplace / HACS Package
- Repository: `https://github.com/swetoast/ha-xposedornot`
- Root `hacs.json` targeting `"homeassistant": "2026.12.0"`.
- Configured `codeowners` (`@swetoast`) and `issue_tracker` (`https://github.com/swetoast/ha-xposedornot/issues`).

## Installation
1. Add `https://github.com/swetoast/ha-xposedornot` to the Home Assistant Marketplace (or copy `custom_components/xposedornot/` into `config/custom_components/`).
2. Restart Home Assistant completely.
3. Add **XposedOrNot** under **Settings → Devices & services → Add integration**.
