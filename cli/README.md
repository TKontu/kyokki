# kyokki CLI

A command-line client for the Kyokki API, built for agents (and people) on the LAN.
It talks HTTP only; it shares no code with the backend.

## Install

```bash
pipx install ./cli          # or: pip install ./cli
export KYOKKI_URL=http://kyokki.lan:17300
export KYOKKI_TOKEN=...     # an API token from KYOKKI_API_TOKENS on the server
kyokki doctor
```

`--url` and `--token` override the environment. The URL is the server's base (a trailing
`/api` is dropped, so `http://kyokki.lan:17300/api` works too); one that does not parse is
a usage error (exit 2). The token is only ever sent as the `Authorization: Bearer` header,
and the CLI never prints it, whatever its length. Surrounding whitespace is stripped (a
token read from a CRLF file works); a token that still holds a control or non-ASCII
character is refused with exit 2 before anything is sent, without repeating it.

## Commands

| Command | What it does |
| ------- | ------------ |
| `kyokki doctor` | Reachability, then which token you are and whether auth is on |
| `kyokki stock list [--q NAME] [--location L] [--expiring DAYS] [--category ID]` | Stock per product, soonest to expire first |
| `kyokki stock add NAME QUANTITY [UNIT] [--category ID] [--location L] [--expiry YYYY-MM-DD] [--purchased YYYY-MM-DD]` | Add stock; a new product needs `--category` |
| `kyokki stock consume NAME AMOUNT UNIT [--location L] [--allow-partial] [--dry-run]` | Use up stock, first to expire first |
| `kyokki stock discard --expired [--location L] [--dry-run]` | Throw away everything past its expiry date |
| `kyokki product resolve NAME` | What a name means: a match, candidates, or a suggestion |
| `kyokki product name add PRODUCT_ID NAME` | Teach a product another name |
| `kyokki category list` | Category ids for `--category` |
| `kyokki shopping list [--all] [--priority P]` | Open shopping items, urgent first (`--all` adds the bought ones) |
| `kyokki shopping add NAME [AMOUNT UNIT] [--priority P] [--product-id UUID]` | Put an item on the list; a free-text item without AMOUNT UNIT is 1 pcs, `--product-id` needs AMOUNT UNIT |
| `kyokki shopping done ID [--undo]` | Tick an item off as bought, or put it back with `--undo` |
| `kyokki shopping remove ID` | Delete an item from the list |
| `kyokki shopping generate [--from SOURCE]... [--dry-run]` | Put what the kitchen is short of on the list (`low-stock`, `runout`, `recipe:RECIPE[:N]`) |
| `kyokki shopping export [--format text\|markdown]` | The open list as plain text or a Markdown checklist |
| `kyokki receipt upload FILE [--wait] [--timeout SECONDS]` | Upload a receipt image or PDF; `--wait` polls until it is read |
| `kyokki receipt status ID` | A receipt's status, and once read, its lines |
| `kyokki receipt confirm ID --all-matched [--assign LINE=PRODUCT_ID] [--new LINE=CATEGORY] [--skip-unmatched] [--purchase-date DATE] [--dry-run]` | Confirm the receipt's matched lines into stock |
| `kyokki recipe search [QUERY] [--product PRODUCT]` | Search recipes by name or linked product |
| `kyokki recipe show RECIPE [--servings N]` | Show a recipe's ingredients and steps (by UUID or unique name) |
| `kyokki recipe can-cook [--expiring] [--servings N]` | Rank recipes by stock availability or soon-expiring stock usage |
| `kyokki recipe cook RECIPE [--servings N] [--swap INGREDIENT=PRODUCT]... [--dry-run] [--allow-partial]` | Cook a recipe and deduct its ingredients FEFO |
| `kyokki recipe swaps RECIPE INGREDIENT [--suggest]` | List ranked substitution candidates for a recipe ingredient (`--suggest` adds model suggestions) |
| `kyokki recipe swap-confirm RECIPE INGREDIENT PRODUCT [--ratio RATIO]` | Remember a confirmed swap for a recipe ingredient (never modifies product links) |
| `kyokki recipe swap-forget RECIPE INGREDIENT SWAP_ID` | Forget a previously confirmed swap |
| `kyokki recipe import FILE [--format auto\|json_ld\|howtocook] [--source-url URL] [--source-hash HASH] [--dry-run] [--force]` | Import a recipe from JSON-LD or HowToCook Format 1 JSON (file or `-` for stdin; never creates products) |

A NAME that looks like a UUID is sent as a product id (`stock` commands). Units are `dl`,
`tsp`, `tbsp`, `g` and `pcs`; the server converts `l`, `kg` and the like on write.
Locations are `main_fridge`, `freezer` and `pantry`; priorities `urgent`, `normal` and
`low`. Every command has `-h` with examples.

The shopping commands call `/api/shopping/`:

| Command | Request | Exit codes beyond 0, 1, 2 and 7 |
| ------- | ------- | ------------------------------- |
| `shopping list` | `GET /api/shopping/?include_purchased=true&priority=P&limit=500&skip=N`, page after page | |
| `shopping add` | `POST /api/shopping/` `{name, quantity, unit, priority?, product_master_id?}` | 3 (unknown `--product-id`), 6 (reused key) |
| `shopping done` | `POST /api/shopping/{ID}/purchase?purchased=true\|false` | 3 (no such item), 6 (reused key) |
| `shopping remove` | `DELETE /api/shopping/{ID}` | 3 (no such item, also one already removed), 6 (reused key) |
| `shopping generate` | `POST /api/shopping/generate` `{sources: [...], dry_run}` (`low_stock`, `runout`, `{"recipe": {"id", "servings"?}}`) | 3 (unknown recipe), 4 (ambiguous recipe name), 6; any 400 or 422 is 2 |
| `shopping export` | `GET /api/shopping/export?format=text\|markdown` | |

- `list` shows every item: the server answers at most 500 rows a request, so the CLI
  asks again with `skip` until a page comes back short.
- `add`: a blank NAME, or AMOUNT without UNIT (or the reverse), is a usage error (exit
  2) and nothing is sent. A free-text item without AMOUNT UNIT is 1 pcs. With
  `--product-id`, AMOUNT UNIT are required (exit 2 without them, nothing sent): a
  linked item's amount must be in the product's unit, or `generate` skips the item.
  Options may come anywhere on the line, also between NAME and AMOUNT (`shopping add
  milk --priority urgent 1 l`). An unknown `--product-id` is a coded `not_found`,
  exit 3.
- `done` and `remove` report a 404 as `not_found` (exit 3) only when it carries the
  server's coded `not_found` detail. Any other 404 (a wrong route, a proxy's page)
  stays `http_404`, exit 1.
- `remove` sends an `Idempotency-Key` like the other mutations: a retry with the same
  key replays the first 204 instead of a second (harmless) delete. Removing is safe to
  repeat even without one — if a remove got no answer, run it again; exit 3 then means
  the first one already removed it.

The receipt commands call `/api/receipts`:

| Command | Request | Exit codes beyond 0, 1, 2 and 7 |
| ------- | ------- | ------------------------------- |
| `receipt upload` | `POST /api/receipts/scan` (multipart `file`); with `--wait`, `GET /api/receipts/{ID}` every few seconds until it is read | 2 (413 too large), 6 (409 duplicate, the existing receipt id in the message) |
| `receipt status` | `GET /api/receipts/{ID}` | 3 (no such receipt) |
| `receipt confirm` | `GET /api/receipts/{ID}`, then `POST /api/receipts/{ID}/confirm` `{items, non_food_indexes}` | 2 (an `--assign`/`--new` line is unknown, non-food or named twice, or the server rejected the confirm, 400), 3 (no such receipt), 6 (unmatched food lines, an unready receipt, or a confirm already applied, 409) |

- `upload`: a file that cannot be read, or is over the server's upload limit (413,
  mapped locally to usage: the caller must shrink the file, as with a bad argument), is
  exit 2 before anything is sent. `--wait` polls every few seconds, bounded by
  `--timeout` (default 2400 s / ~40 min: the server fails a stale read at 35 min, for a
  receipt the model has to re-read); a timeout that is never reached is exit 1.
- `confirm` sends every food line with a matched product, in its own quantity and
  unit, with the receipt's purchase date (or `--purchase-date`, required when the
  receipt has none: exit 2). Non-food lines are never stocked. If any food line is
  unmatched, nothing is sent and the exit is 6, unless `--assign LINE=PRODUCT_ID`
  attaches it to an existing product, `--new LINE=CATEGORY` creates one for it (named
  by the line's generic name, falling back to its printed name), or `--skip-unmatched`
  leaves it out — both options are repeatable and count their line as matched.
  `product name add` does not reach a receipt already read, so it cannot fix an
  unmatched line by itself; `--assign`/`--new` are the only way. A receipt that is not
  `completed` (still queued or processing, failed, or already confirmed) is exit 6,
  with its status in the message. `--dry-run` prints exactly what would be sent and
  sends nothing.
- `confirm` has **no Idempotency-Key**: the endpoint does not support one, unlike the
  stock and shopping mutations. A retried confirm therefore answers from the server
  instead of replaying the first answer: 409 (already confirmed) is `conflict`, exit 6;
  400 (the request was rejected, e.g. a product id that no longer exists — re-run
  `receipt status` and retry) is `invalid`, exit 2, the same as any other bad confirm.
- `upload` also has no Idempotency-Key (the server already deduplicates by content
  hash): a retried upload of the same bytes answers the same 409 duplicate, exit 6.

The recipe commands call `/api/recipes`:

| Command | Request | Exit codes beyond 0, 1, 2 and 7 |
| ------- | ------- | ------------------------------- |
| `recipe search` | `GET /api/recipes?q=&product_id=` (resolving `--product` by name if not a UUID) | 3 (unknown `--product`), 4 (ambiguous `--product`) |
| `recipe show` | `GET /api/recipes/{ID}?servings=` (resolving `RECIPE` via `GET /api/recipes?q=` if not a UUID) | 3 (no matching recipe), 4 (ambiguous recipe name) |
| `recipe can-cook` | `GET /api/recipes/cookable?strategy=all\|expiring&servings=` | |
| `recipe cook` | `POST /api/recipes/{ID}/cook` `{servings?, dry_run, allow_partial, swaps?}` | 3 (unknown recipe/ingredient/product), 4 (ambiguous recipe/ingredient/product), 6 (shortages without `--allow-partial`, or reused key) |
| `recipe swaps` | `GET /api/recipes/{ID}/ingredients/{IID}/swaps?suggest=false\|true` | 3 (no matching recipe or ingredient), 4 (ambiguous recipe or ingredient name) |
| `recipe swap-confirm` | `POST /api/recipes/{ID}/ingredients/{IID}/swaps` `{product_id, ratio?}` | 3 (unknown recipe/ingredient/product), 4 (ambiguous recipe/ingredient/product) |
| `recipe swap-forget` | `DELETE /api/recipes/{ID}/ingredients/{IID}/swaps/{SWAP_ID}` | 3 (no matching recipe, ingredient, or swap), 4 (ambiguous recipe or ingredient name) |
| `recipe import` | `POST /api/recipes/import` `{format, payload, dry_run, force, source_url?, source_hash?}` | 2 (unreadable file, invalid JSON, ambiguous format, or 400 invalid), 6 (edited recipe conflict without `--force`, or reused key) |

## Output

With `--json`, or whenever stdout is not a terminal, the CLI prints one JSON document on
stdout: the API's answer, or for an error its `detail` object (`{"code": ..., "message":
...}` plus any extra fields). Otherwise it prints short tables, and errors go to stderr.
When a name is ambiguous the candidates are printed in both modes.

Where the CLI adds to or builds the document itself:

- `stock add`, `stock consume`, `stock discard`, `product name add`, `shopping add`,
  `shopping done`, `shopping remove`, `shopping generate`, `recipe cook` and `recipe
  import` add `"replayed": true|false`: true when the server replayed the answer to an
  earlier request with the same Idempotency-Key instead of applying the change again.
- `shopping remove` answers 204 with no body; the JSON is `{"id": ..., "removed":
  true, "replayed": ...}`.
- `recipe swap-forget` answers 204 with no body; the JSON is `{"id": ..., "recipe_id":
  ..., "ingredient_id": ..., "forgotten": true}`.
- `shopping export` is the exception to "JSON whenever stdout is not a terminal": it
  writes the server's text/plain or text/markdown body unchanged, to a terminal, a
  file or a pipe (`shopping export --format markdown > list.md`), and prints
  `{"format": ..., "text": ...}` only with an explicit `--json`. A success that is not
  text/plain or text/markdown (an HTML login page, JSON) is `bad_response`.
- `shopping generate` prints the backend's `{added, updated, unchanged, skipped,
  dry_run}` object; on a terminal it groups the products under those headings, with
  the reason for each skipped one.
- `doctor --json` prints `{"url": ..., "reachable": true, "name": ..., "scopes": [...],
  "auth_enabled": ...}`, from `/api/health/live` and `/api/whoami`.
- A usage error (bad arguments, no URL, a malformed URL or token) prints
  `{"code": "usage", "message": ...}` on stdout as well as the text on stderr.

Error codes the CLI makes up itself, next to the API's own (`not_found`, `ambiguous`,
`insufficient_stock`, `conflict`, `invalid`, `auth`):

| Code | Exit | Meaning |
| ---- | ---- | ------- |
| `usage` | 2 | bad arguments, no or a malformed URL, or a token it will not send |
| `connection` | 1 | could not connect (nothing was sent), or no answer to a read |
| `unknown_outcome` | 1 | a change was sent but no answer came; it may have been applied. The detail carries `idempotency_key` and `retry`, the exact command that replays it |
| `bad_response` | 1 | a success whose body is not the JSON expected (a proxy or login page, a wrong URL) |
| `unreachable` | 1 | `doctor`: `/api/health/live` answered with an error status |
| `http_<status>` | 1, 2 or 6 | an error without a coded detail; a 400 is exit 2, a 409 exit 6, anything else 1 |

## Retries

Mutations send an `Idempotency-Key`: by default the SHA-256 of the command line (less
`--url` and `--token` and their values, and the output-only `--json` and `--verbose`) and
the current UTC minute, so re-running the same command within the minute, with or
without those flags, does not add or consume twice. `--idempotency-key KEY` sets one
explicitly. A dry run sends none. The keyed mutations are `stock add`, `stock
consume`, `stock discard`, `product name add`, `shopping add`, `shopping done`,
`shopping remove`, `shopping generate`, `recipe cook` and `recipe import`; `shopping done ID` and
`shopping done ID --undo` are different command lines, so they get different keys. Neither `receipt
upload` nor `receipt confirm` sends one (see above): upload is deduplicated by the
server's own content hash instead, and confirm has no Idempotency-Key support at all.

When a change was sent but no answer came back (a read timeout), the CLI exits 1 with
`unknown_outcome`, prints the key it used and the command to retry with
`--idempotency-key`, so a retry after the minute boundary still replays instead of
applying twice.

## Exit codes

| Code | Meaning |
| ---- | ------- |
| 0 | ok |
| 1 | error: cannot reach the server, a 5xx, an answer that is not the expected JSON, or a change sent that got no answer (it may have been applied) |
| 2 | usage: bad arguments, or the API rejected the request (400 invalid, 422) |
| 3 | not found: nothing matches the name, or no product has the id |
| 4 | ambiguous name: the candidates are printed on stdout |
| 5 | insufficient stock |
| 6 | conflict: the name belongs to another product, or a reused Idempotency-Key |
| 7 | auth: missing or unknown token (401), or a read token on a write (403) |

Exit 2 for a 400 `invalid` is the CLI's choice beyond the spec's "422 → 2": the server
understood the request and refused its content, which the caller must change, as with a
422. `stock add` and `stock consume` both answer an unknown product id with 404
`not_found` (since #112), so both map to exit 3 the ordinary way.

## Development

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e './cli[dev]'
.venv/bin/python -m pytest cli/tests
.venv/bin/python cli/tests/regen_golden.py   # after changing any -h text
```
