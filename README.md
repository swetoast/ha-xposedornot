# XposedOrNot for Home Assistant

Keyless Home Assistant custom integration targeting **Home Assistant 2026.12.xx** for monitoring email addresses via the [XposedOrNot v1 API](https://xposedornot.com/api_doc).

## Marketplace / HACS Package
- Repository: `https://github.com/swetoast/ha-xposedornot`
- Includes `hacs.json` at the repository root with `"homeassistant": "2026.12.0"`.
- Configured `codeowners` (`@swetoast`) and `issue_tracker` (`https://github.com/swetoast/ha-xposedornot/issues`) in `custom_components/xposedornot/manifest.json`.
- Ships local brand icons (`brand/icon.png`, `brand/icon@2x.png`) served automatically by Home Assistant and the Marketplace.
- Uses `translations/en.json` (no redundant `strings.json` needed for Marketplace).

## Installation
1. Add `https://github.com/swetoast/ha-xposedornot` to the Home Assistant Marketplace (or copy `custom_components/xposedornot/` into `config/custom_components/`).
2. Restart Home Assistant completely.
3. Add **XposedOrNot** under **Settings → Devices & services → Add integration**.
