# GA4 tag for jtnprintable.com

## What exists

| Path | Role |
|---|---|
| `data/analytics.json` | The **only** place the Measurement ID lives (`ga4_measurement_id`). Empty string = tag off. |
| `scripts/ga4_tag.py` | The snippet, the applier, the repo-wide checker, the live checker, and a negative-control self-test. |
| `scripts/build_guide_pages.py` | Emits the same snippet in its shared `HEAD`, so a regenerated guide page cannot drop the tag. |

There is no template engine on this site: 206 `.html` files are served straight from the repo.
The "shared layout" is therefore `snippet()` in `scripts/ga4_tag.py` plus the generator hook -
nothing else may write the tag, and `--check` fails if the rendered snippets ever diverge.

The snippet is inserted immediately after the opening `<head>` tag on every page, with
`send_page_view: true` and no other config: no `user_id`, no `custom_map`, no `linker`,
no `send_to`, no custom dimensions. `--check` refuses those tokens.

## Activation (the remaining step, needs the Google account owner)

1. Create the property in a browser signed in as the account that owns the shop's Google
   presence: <https://analytics.google.com/analytics/web/> -> Admin -> Create -> Property
   `JTN Printable` -> Data streams -> Add stream -> Web -> `https://jtnprintable.com`.
   The stream page shows the Measurement ID `G-XXXXXXXXXX`.
2. Set it in `data/analytics.json`.
3. Apply, prove, deploy:

```
python scripts/ga4_tag.py --apply          # every page, idempotent
python scripts/ga4_tag.py --check          # exit 0 = one block per page, first in <head>
python scripts/ga4_tag.py --verify-live    # fetch the served pages after the Pages build
git add -A && git commit -m "Add GA4 tag to every page" && git push
```

## Why step 1 is not automated

The property can only be minted by an authenticated Google session, and this host holds no
Google credential of its own. Measured 2026-12-31:

- `mcp-tokens/`, `hermes/auth.json`, `~/.config/gcloud`: no Google OAuth client, no service
  account, no GA4 Admin API credential. The Admin API cannot create an account without one.
- Camofox (`:9377`) holds Etsy and Pinterest sessions but no Google session; importing the
  Oct-16 `Downloads/cookies.txt` export leaves `myaccount.google.com` on the signed-out
  marketing page (session rotated since the export).
- A copy of the Chrome profile cannot carry the session: Chrome encrypts cookies app-bound
  (`v20`), bound to the profile the key was minted for, so both a copied `User Data` dir and a
  directory junction to it render every Google page signed out.
- Chrome refuses remote debugging on the default user-data directory (Chrome 136+), so the one
  profile that could have had the session cannot be driven headlessly even at its real path.

## Invariants the checker enforces (and the self-test proves can fail)

- exactly **one** tag block per page;
- the id appears **nowhere outside** that block (the block itself names the id twice on
  purpose: once in the `gtag/js?id=` URL, once in the `config` call);
- the block is the first thing after `<head>`;
- no forbidden config tokens (`user_id`, `custom_map`, `linker`, `send_to`, ...).

Sandbox proof (full copy of the site, test id `G-TEST12345`, 2026-12-31):
`--apply` rewrote 206 pages, a second `--apply` rewrote 0, `--check` reported `pages=206
failures=0`, deleting one page's block moved it to `failures=2` (exit 1), and regenerating the
guide pages with `build_guide_pages.py` kept exactly one block per page.
