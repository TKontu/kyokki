# Kyokki — Development TODO

> **Priority rule (2026-09-13):** everything is ordered by distance to *MVP running on the
> kitchen iPad*. Work the Critical Path top to bottom. Items under "Deferred" are not to be
> started until the MVP is live on the device, regardless of how far along their specs are.
>
> **Amendment (2026-09-17):** the reviews under `docs/reviews/` added a hardening track after
> MVP-P3 in this file. Its wave H0 is MVP work and runs before the acceptance week; wave H1
> repairs MVP-R1b/R2 matching behaviour; H2 to H4 follow MVP-P3 and precede the agent track.

## Current frontier

> **Priority (operator, 2026-12-13):** first make what exists work well - receipt review, adding items,
> matching, Finnish. Only then expand: recipes, shopping lists, messages about shopping. This section
> decides what is next; it replaces the priority rules above and the order of "Post-MVP frontier".
> Everything below it is detail and history. Found in source on 2026-12-13 unless marked otherwise.

### Phase 1 - The system works well

Phase 1 is done when, on the iPad in Finnish, a normal weekly receipt of known foods is confirmed with
one tap on Confirm, with a tap on a line only to correct it, and no English text is seen.

| ID | What | Size | Status |
| --- | --- | --- | --- |
| OP1 | Operator: `main` was deployed on 2026-12-20 about 11:17 UTC, with LU1, RV3 and SL1 but without UI1, FI2, LU2, FI3 and FI4. First reload each device once by hand, if not done since that deploy. Then deploy `main` again without reloading: the idle iPad should load it by itself (#226). Then check on the iPad: sheets do not scroll the page (#200), the item sheet stays usable after a product save (#202), the fridge scene (Q40-Q42, #206); and send one small receipt photo through Telegram (#208); split items off under an old product name and undo it (#212); confirm a receipt line whose name already exists, and search "maito" (#214); confirm one real receipt on the new review screen and count the taps (#217); open one receipt and Quick Add in Finnish and verify category & product names (#220); leave the iPad untouched overnight and check the home screen shows the right items next morning (#227); add one item with Quick Add and one missed item on a receipt (#225); add one fresh food straight to the freezer and check its date is months away (#229); double tap Add for a missed receipt item and check that nothing behind the sheet reacts (#230); in Finnish, switch Wi-Fi off, try to use up an item and read the messages (#231); leave it idle for an hour on an area page and check that no "last updated" line shows (#233); in Finnish, read Undo, an item's sheet, the products page and "Luo ostoslista" (#234); in Finnish, open the sheet of an item that came from a receipt, and a product's printed names, and check that the shop reads "S-ryhmä" or "K-ryhmä" (#236); read the wording list, the 14 marked rows first ([`reviews/FI3-finnish-wording.md`](reviews/FI3-finnish-wording.md)); run the matching report (command in `items/RV0.md`, updated in #219) and send the totals; turn on the GPU queue (`docs/DEPLOY.md`, "GPU queue"), send a receipt while the GPUs are busy, and check that the iPad and Telegram say it waits and that it is then read (#238, #239); send a receipt photo from the iPad or Telegram and check that table-OCR receipts read line by line with no header lines as products (#242) | - | operator |
| LU1 | An open page keeps itself current: the day change, changes made elsewhere, and a new app version. [`items/LU1.md`](items/LU1.md) | M | merged (#226, #227); not yet seen on the iPad |
| LU2 | Leftovers of LU1: a stale Undo button, a false "last updated" line, old grey tiles, missing broadcasts, and two wrong messages when a load fails. [`items/LU2.md`](items/LU2.md) | S | merged (#233, #234); not yet seen on the iPad |
| RV1 | Every line gets its best match, a same name joins by itself, and search finds Finnish names. [`items/RV1.md`](items/RV1.md) | M | merged (#214); not yet seen on the homelab |
| RV2 | Review screen: matches pre-selected, uncertain ones highlighted, one Confirm. [`items/RV2.md`](items/RV2.md) | M | merged (#217); not yet seen on the iPad |
| RV0 | Measure matching on the real receipts, to tune it after RV1. [`items/RV0.md`](items/RV0.md) | S | merged (#213); not yet seen on the homelab |
| CL8-S1 | Splitting under one of the source's old names moves that name. [`items/CL8-S1.md`](items/CL8-S1.md) | S | merged (#212); not yet seen on the homelab |
| FI1 | Category and product names in Finnish on review, add, products and Gone. [`items/FI1.md`](items/FI1.md) | M | merged (#220); not yet seen on the iPad |
| RV3 | One way to add an item, the same on Quick Add and for a missed receipt line. [`items/RV3.md`](items/RV3.md) | M | merged (#225); not yet seen on the iPad |
| UI1 | A tap just after a sheet closes reaches nothing behind it, on every screen. [`items/UI1.md`](items/UI1.md) | S | merged (#230); not yet seen on the iPad |
| SL1 | An item added straight to the freezer gets a freezer date, and the add sheet shows it. [`items/SL1.md`](items/SL1.md) | S | merged (#229); not yet seen on the iPad |
| SL2 | Taking an item out of the freezer keeps its freezer date, so food thawed, or put in the freezer by mistake and corrected, can claim months in the fridge. Ruled (2026-12-22): restore the date it had before when moved back the same day, else cap at 3 days (including SL1 direct freezer adds). | S | merged (#266); not yet seen on the iPad |
| RV4 | Tune matching from RV0's numbers (shortlist, selection prompt, catalog hint) | M | after RV0 has run on the homelab |
| RV5 | The matching report knows the new outcomes: a same-name join, a match left untouched (not a tap), and the cook's own pick | S | merged (#219); not yet seen on the homelab |
| FI2 | Errors, toasts and status messages in Finnish. [`items/FI2.md`](items/FI2.md) | M | merged (#231); not yet seen on the iPad |
| FI3 | The English that FI2 left, a test that fails on new untranslated text, and one wording list for the operator. [`items/FI3.md`](items/FI3.md) | S | merged (#234); not yet seen on the iPad; the wording list waits for the operator |
| FI4 | First part: shops and missing dates are named in Finnish on every screen ("S-ryhmä", "K-ryhmä", "Tuntematon kauppa"). Second part: the operator's answers to the wording list. [`items/FI4.md`](items/FI4.md) | S | first part merged (#236), not yet seen on the iPad; the second waits for the operator's answers |
| RV6 | A receipt photo that OCR returns as a table is read line by line, and a header line never becomes a product. Found live on the K-market sample. [`items/RV6.md`](items/RV6.md) | M | merged (#242); read the K-market sample live under a lease (45 unpacked lines, cents style, 0 header products); not yet seen on the homelab |
| GQ1 | With `GPUQUEUE_URL` set, Kyokki uses the shared GPUs only in its turn, and waiting counts against no timeout. Off by default. [`items/GQ1.md`](items/GQ1.md) | L | merged (#239); read one sample photo twice, live, in a test setup; not yet on the homelab |
| GQ2 | A receipt that waits for the GPU says so on the iPad and in Telegram, with the expected start. [`items/GQ2.md`](items/GQ2.md) | M | merged (#238); not yet seen on the iPad |

**What is wrong today**
- **Matching (RV4).** How often matching misses and how many proposals are wrong is not measured on
  real receipts yet (RV0/RV5 were deployed on 2026-12-20; the report has not been run).
- **Finnish (FI4).** Known English left: the crash screen's one technical line, the browser tab's title, the
  install prompt, and any product that has no Finnish name yet. 14 Finnish texts are marked as doubtful in the
  wording list and wait for the operator.

**Ruled (operator, 2026-12-14)**, recorded in `PRODUCT_IDENTITY_SPEC.md`, "Rulings (2026-12-14)":
- **D1:** the system pre-selects its best match for every line and highlights the uncertain ones. The
  cook reviews; Confirm puts everything in as shown.
- **D2 (Q43):** a name that already exists joins that product by itself, with no question.
- Every product in the database can be picked on a line.

### Phase 2 - Expand

Starts when Phase 1 is done. The three tracks touch mostly separate code, so they can share rounds.

| ID | What | Size | Status |
| --- | --- | --- | --- |
| RC1 | Recipe model and API (`recipes_TODO.md`; holds the round's migration lane) | L | merged (#245); not yet seen on the homelab |
| RC2-RC4 | Recipe import, what can be cooked now, cook with undo | L | RC2 (#260), RC3 (#248), and RC4 (#252) merged (not yet seen on the homelab) |
| RC7 | Recipes on the iPad, in Finnish from the start | L | merged (#247 initial UI, #250 availability/filters, #255 cook/undo/shopping, #259 swaps/fridge entry, #263 file import); not yet seen on the iPad |
| SH1 | Ticking an item bought offers to add it to stock | M | merged (#265); not yet seen on the iPad |
| RC5 | Missing recipe ingredients to the shopping list | M | merged (#251); not yet seen on the homelab |
| MS1 | Telegram bot replies and commands in Finnish (all replies are English today) | S | merged (#244); not yet seen on the homelab |
| MS2 | Plain messages about shopping: "lisää maitoa ja leipää", "mitä kauppalistalla on?", "ostin maidon" | M | merged (#267); not yet seen on the homelab |
| MS3 | Plain questions about stock: "onko meillä maitoa?", "mikä vanhenee?" | M | merged (#269); not yet seen on the homelab |
| CL1 | Confirm a fully matched receipt from Telegram | M | merged (#271); not yet seen on the homelab |
| RC6, AG8 | Substitutions; recipe commands for the agent | M | merged (#256 RC6; #254 AG8, #258 AG8b swaps CLI/skill, #262 AG8c import CLI/skill); not yet seen on the homelab |

**Already there:** the shopping screen, generate from low stock and run-out, restock ticks items bought,
and the bot's `/list`, `/add`, `/bought` and `/used`.

**Ruled (operator, 2026-12-22)**, recorded in Decisions Log:
- **D3 (`SH1`):** offer to add a bought shopping item to stock, never automatically (a receipt would add the same food again).
- **D4 (`MS2`–`MS3`):** Telegram bot may use the local model to understand plain Finnish messages for choosing existing commands only; repeats what it understood, applies with undo, asks when unclear, product names resolve by exact key.
- **SL2:** when food is taken out of the freezer, restore the date it had before if moved back the same day, else cap expiry at most 3 days.

**Ruled (operator, 2026-12-23)**, recorded in Decisions Log:
- **D5 (`CL1`):** Telegram bot may confirm a receipt where every line matched by an exact key, without the iPad.

### Not now
Android (on hold), Q18-S3 icons, CL4 shared catalog, barcode and GS1 scanning, meal plans, meal
sections, analytics, and the hardening left in H2-H4 except where a Phase 1 item needs it.

## 🎯 Milestone: MVP live on the iPad

### What "MVP" means here

Kyokki is valuable on the day the household stops needing anything else to answer
"what do we have, what is going off, what did we just buy". That requires exactly three
capabilities working together on the kitchen iPad, over the LAN, with no laptop involved:

| Capability | Definition | Value it delivers |
| --- | --- | --- |
| **Stock** | See what is in the fridge/freezer/pantry, sorted by urgency; add or fix an item by hand in under 10 seconds | Trust. If the list is wrong and cannot be fixed on the spot, nobody will use it. |
| **Consume** | Tap an item, tap ¼ ½ ¾ or Done, list updates instantly | Keeps stock true with near-zero effort. |
| **Receipt** | Photograph a receipt, wait, review the extracted items, fix a few, confirm; items land in stock with sensible expiry dates | The bulk-input that makes "Stock" fill itself. |

**MVP acceptance (all must hold on the iPad, from the Home Screen icon):**
1. Inventory loads in < 2 s over LAN, shows product names, expiry badges, quantity bars,
   grouped by location, urgent items first. Empty and discarded items are hidden by default.
2. Any item can be consumed (¼ ½ ¾ Done), adjusted (quantity, expiry, location), marked gone,
   or deleted. Each action reflects in the list within one second.
3. An item can be added by hand: pick an existing product or type a new name and category;
   expiry is pre-filled from category shelf life and can be overridden.
4. A receipt (e-receipt PDF, loyalty-app receipt or screenshot, or a photo of a paper receipt)
   can be shared from the phone to the Kyokki Telegram bot, or uploaded from the iPad.
   Processing runs in the background; the bot replies when it is done, and the receipt can be
   reopened later from the iPad Receipts list.
5. The review screen lists each extracted item with its matched product (or "new"), quantity
   and unit. Every field is editable, items can be skipped, a different product can be picked.
6. Confirm creates inventory items for all kept rows, auto-creating products for new ones with
   a category so that expiry defaults are meaningful. The home list refreshes.
7. Five real Finnish receipts (S-Market, K-Market, Lidl, Prisma, Tokmanni or similar) go
   through the pipeline end to end from the iPad, each completing in under two minutes.
8. Backend and frontend CI are green on `main`; no secrets tracked; a written runbook takes the
   prod compose stack from zero to "iPad shows inventory".

> **Amendment (2026-09-24, wave V):** in items 1 and 2, "quantity bars" becomes "a staleness
> colour per tile" and "¼ ½ ¾ or Done" becomes "a consumed toggle". Amounts leave the UI only;
> the backend keeps them. See "Operator friction log — the stock screen should look like a fridge".

**Explicitly outside MVP:** offline mode and service worker, HTTPS/Traefik, WebSocket live
updates (polling is the MVP answer), GS1 DataMatrix, barcode camera scanning, hardware scanner
stations, shopping list UI, minimum-stock automation, Home Assistant, batch receipts,
analytics, Mealie, multi-user, agent interface (CLI, skill, recipes; `docs/agent_TODO.md`).

### Increment plan

PR-sized, each with tests, each independently mergeable. IDs are stable; reference them in
branch names (`feat/mvp-c2-consumption-sheet`) and PR titles. Estimates are planning hours,
not promises. "Wave" groups increments that can run in parallel; a wave starts when the
previous wave is merged. Backend and frontend increments inside a wave are independent.

| ID | Wave | Side | Increment | Est. | Depends on |
| --- | --- | --- | --- | --- | --- |
| MVP-F1 | 1 | repo | Green CI and secrets out of git | 3h | — |
| MVP-F2 | 1 | infra | Deployable prod stack + runbook, iPad loads inventory | 5h | F1 |
| MVP-R0 | 1 | pipeline | Extraction feasibility spike: text LLM vs vision model on a real receipt | 2h | — |
| MVP-S1 | 2 | backend | `product_name` and `category` on inventory responses | 3h | F1 |
| MVP-R1a | 2 | backend | Extraction layer: R0 request on muse-glimmer, vision fallback, inline category | 4h | F1, R0 |
| MVP-R1b | 2 | backend | Typed extracted items with per-item match, aliases, units, status enum | 5h | R1a |
| MVP-U1 | 2 | all | Unit vocabulary migration to `dl \| tsp \| tbsp \| g \| pcs` (data, OFF parser, frontend) | 3h | R1b |
| MVP-R2 | 2 | backend | Confirm creates products for new items; expiry/location overrides | 5h | R1b, U1 |
| MVP-C1 | 2 | frontend | BottomSheet and Toast primitives | 5h | — |
| MVP-C2 | 2 | frontend | ConsumptionSheet wired to consume mutation | 6h | C1 |
| MVP-S2 | 3 | frontend | Stock view: urgency sort, location groups, hide inactive, uses `product_name` | 5h | S1 |
| MVP-S3 | 3 | frontend | Quick Add item (product search or new product) | 8h | C1, S1 |
| MVP-S4 | 3 | frontend | Item edit sheet: adjust quantity/expiry/location, mark gone, delete | 5h | C1 |
| MVP-R3 | 3 | backend | Background receipt processing, status transitions, 202 response | 5h | R1 |
| MVP-T1 | 3 | backend | Telegram receipt drop-in bot (share PDF, screenshot or photo from the phone) | 5h | R1a |
| MVP-R3b | 3 | backend | Generic heuristic line-parser fallback when extraction fails | 3h | R1 |
| MVP-R4 | 3 | pipeline | Real-receipt validation on the homelab, LLM settings that finish | 6h | F2, R0, R1 |
| MVP-R5 | 4 | frontend | Receipt types, API module, hooks with status polling | 5h | R1, R2, R3 |
| MVP-R6 | 4 | frontend | Upload page on the iPad: file picker (PDF or image), processing status | 3h | R5 |
| MVP-R7 | 4 | frontend | Receipt review page: edit, re-match, skip, confirm | 12h | R5, R6, C1 |
| MVP-R8 | 4 | frontend | Receipts list: reopen unconfirmed receipts | 3h | R5 |
| MVP-P1 | 5 | frontend | AppShell: navigation, persistent Scan button, landscape layout | 5h | S2, R6 |
| MVP-P2 | 5 | frontend | PWA manifest, icons, Home Screen install, polling refresh | 4h | P1 |
| MVP-P3 | 6 | all | Acceptance week on the iPad, friction log | — | everything |

Total planned: ~105h across 20 increments. Critical path through the backend receipt work
(R1 → R2 → R3 → R5 → R7) is ~35h, so frontend Stock/Consume work fills the gaps in waves 2–3.

Amended 2026-09-13 from `docs/PLAN_REVIEW_2026-09-13.md` (sections 6 and 8): R0 and R3b
added, alias learning folded into R1/R2, serialisation and unit decisions surfaced as DECs.

### Decisions needed before Wave 2

Operator-gated. An agent may lay out options but must not pick one and proceed.

| ID | Question | Blocks | Recommended | Status |
| --- | --- | --- | --- | --- |
| DEC-1 | Canonical unit vocabulary: `ml \| g \| pcs` with R1 normalising `kg→g`, `l→ml`, `unit→pcs`, or keep receipt-native units with display conversion | R1, C2, S3 | `ml \| g \| pcs` | **decided 2026-09-13**: `dl \| tsp \| tbsp \| g \| pcs`. ml, l and kg are not canonical; conversion factors for R1 still to confirm (see R1) |
| DEC-2 | Quantities on the wire: backend serialises `Decimal` as JSON number, or frontend types become `string` and parse at the API boundary (today the API sends `"750.00"` and the TS types say `number`) | S1, C2 | JSON number | **decided 2026-09-13**: JSON number, applied to every Decimal field in API schemas in MVP-S1 |
| DEC-3 | Frontend→API path: same-origin Next.js rewrite `/api/*` → `kyokki-api:8000` (no CORS, no build-time LAN IP), or keep `NEXT_PUBLIC_API_URL` + `ALLOWED_ORIGINS` | F2 | rewrite | **decided 2026-09-13**: rewrite; shipped in MVP-F2 (#26) |
| DEC-4 | If the R0 spike cannot finish a 60-line receipt: heuristic parser becomes primary with the LLM only categorising; switch model; or accept chunked multi-call extraction | R1, R4 | decide the fallback order now | **not needed**: R0 passed on 2026-09-14 |

### Increment detail

#### MVP-F1 — Green CI and secrets out of git
- [x] `git rm --cached stack.env`; `stack.env` and `local.env` ignored; `stack.env.example`
  committed; `CLAUDE.md` corrected (branch `fix/mvp-f1-green-ci-secrets`).
- [ ] Operator: rotate the exposed Postgres password and LLM key on the homelab, then purge
  `stack.env` from history with `git filter-repo` and force-push (runbook in `HANDOFF.md`).
  The repo is public, so rotation is what closes the exposure; the purge is hygiene.
- [x] `ruff` pinned to `0.12.12` in `requirements.txt` and installed from that pin in CI;
  `ruff format --check` is now a blocking step; `UP038` in `broadcast_helpers.py` fixed.
- [x] Backend CI `Test with pytest` job had failed on every run since April (never green).
  Reproduced against Docker Postgres + Redis: fixture `sample_category` collided with seeded
  categories; the app's pooled engine and cached Redis client leaked across pytest-asyncio
  event loops; `requires_ollama` tests ran in CI; `POST /api/shopping/` always 500'd because
  `logger.info(extra={"name": ...})` overwrites a reserved LogRecord field. All fixed; 247
  tests pass locally with `KYOKKI_TEST_REQUIRE_DB=1` (CI now sets it). Confirm green on the PR.
- [ ] Known debt, not in F1: `mypy backend/app/` reports 171 strict-mode errors and the CI step
  is `continue-on-error`. Track as QUAL work after MVP.
- **Acceptance:** both CI workflows green on `main`; `git ls-files | grep -E '\.env'` lists only
  `.env.example` and `stack.env.example`.

#### MVP-F2 — Deployable prod stack + runbook
Amended 2026-09-13 with the deployment findings of `PLAN_REVIEW_2026-09-13.md` (S1, S5, S6, S10).
- [x] Same-origin API (decision: rewrite over CORS). `next.config.mjs` proxies `/api/*` to
  `API_INTERNAL_URL` (compose service name, build arg); `lib/api/client.ts` defaults to `/api`.
  No LAN IP in the frontend image, no `ALLOWED_ORIGINS` needed in production.
- [x] `docker-compose.prod.yml`: crash-looping `celery-worker` removed (`app.tasks` never
  existed); `celery_app.py` and the `celery` dependency deleted; Postgres and Redis host ports
  unpublished. Dev compose loses the worker too.
- [x] Migration drift: new revision adds `uq_product_master_off_product_id` (model had it since
  PR #21, schema did not); CI runs `alembic upgrade head && alembic check` before pytest.
  Root cause found on the way: `app/db/base.py` never imported the models, so Alembic
  autogenerate compared against an empty schema (and would have proposed dropping every
  table). Fixed with a registry test.
- [x] `docker-compose.prod.yml` read `POSTGRES_PASSWORD` via `${...}` interpolation, which
  Compose takes from the shell or `.env`, not from `stack.env`; Postgres now gets it via
  `env_file`. Smoke-tested locally with the real compose file under a separate project name.
- [x] Found by that smoke: the API container never started with a comma-separated
  `ALLOWED_ORIGINS` in `stack.env` (pydantic-settings JSON-decodes `list[str]` env values before
  the split validator runs). Field is now `Annotated[list[str], NoDecode]`, with tests in
  `tests/core/test_config.py`. This means the prod API had not been startable with CORS
  configured since PR #21.
- [x] Also found by the smoke (review finding C3): with one item in stock the page crashed
  with `toFixed is not a function` because Decimal quantities arrive as JSON strings.
  `lib/api/inventory.ts` now coerces `initial_quantity`/`current_quantity` to numbers at the
  API boundary (with tests). The number-vs-string wire decision (DEC 2) stays open for S1.
- [x] `python -m app.db.seed_categories` entry point for the runbook (with test).
- [x] `docs/DEPLOY.md` runbook; README Quick Start and ARCHITECTURE.md "as built" note updated.
- [ ] **Operator:** deploy on the homelab following `docs/DEPLOY.md` verbatim (rebuild the
  frontend image; `ALLOWED_ORIGINS` can go from `stack.env`), open `http://<host>:17301` on the
  iPad, confirm the inventory list renders. That ticks F2.
- **Acceptance:** iPad Safari shows the inventory list from the prod stack; runbook followed
  verbatim by someone who did not write it.

#### MVP-R0 — Extraction feasibility spike (Wave 1, time-boxed 2 h)
- Paper receipts are the common case, so OCR + extraction is on the critical path for most
  input. Prove it before Wave 2 instead of in R4. Needs only the homelab endpoints and the
  60-line S-kaupat text in `docs/vLLM_MANUAL_TEST.md`; no code merge required.
- Candidate A, text LLM after OCR (current design): `chat_template_kwargs:
  {"enable_thinking": false}` (or `/no_think`), `max_tokens` 4096, prompt trimmed to the
  fields the MVP reads (`name`, `quantity`, `unit`, `weight_kg`, `volume_l`), skip-pattern
  pre-filter on OCR lines (`YHTEENSÄ`, `ALV`, `Kortti:`, `Viite:`, `TOIMITUSMAKSU`, `NORM.`,
  `ALENNUS`, VAT table), then retry `response_format` json_schema with thinking off. If still
  failing, chunk product lines in batches of ~15 and merge.
- Candidate B, vision model straight from the image (Qwen2.5-VL class via the same
  OpenAI-compatible endpoint): one step, sees layout, no OCR language setting.
- Both are store-agnostic. The winner becomes the primary path; the other stays wired as
  a fallback. Record timings and the working `curl` in `docs/vLLM_MANUAL_TEST.md`.
- **Acceptance:** one candidate completes the 60-line receipt in under 60 s with ≥ 80 % of
  product lines. Otherwise file DEC-4's ruling before Wave 2 starts.
- [x] **Passed 2026-09-14** (details and working request in `docs/vLLM_MANUAL_TEST.md`,
  harness in `docs/spikes/r0_extraction_spike.py`). On the llama-swap gateway
  (`192.168.0.94:9292/v1`, one RTX 3090 usable), `muse-glimmer` extracted 49/49 products with
  all quantities and weights correct in 40–43 s from text and 47–52 s from a rendered image,
  using compact output keys, `json_schema` and `reasoning_strength: low` (lowest supported value). It is the
  always-loaded model, so no cold load. From text the names were exact (49/49); from a clean
  rendered image ~8 names per receipt were misspelt. Primary path (MinerU OCR → text vs.
  photo → vision) is decided in R4 with real photos once MinerU is back; R1 wires both.

#### MVP-S1 — `product_name` and `category` on inventory responses
- `InventoryItemResponse` gains `product_name: str` and `category: str` (from
  `ProductMaster` via the relationship; `selectinload` in `crud/inventory_item.py`). The
  consume endpoint already looks the name up for broadcasts; reuse that path.
- Also expose `category_icon` so S2 needs no products or categories fetch at all.
- Quantities per DEC-2. Recommended: `field_serializer` emitting `float` for
  `initial_quantity`, `current_quantity` (and `ProductMasterResponse.default_quantity`), with a
  test asserting the JSON type. Today pydantic emits `"750.00"` and the TS types say `number`.
  Since F2 the frontend already coerces both quantities to numbers at the API boundary
  (`lib/api/inventory.ts`), so DEC-2 only settles the wire format; the UI no longer depends on it.
- Server-side default filter: `GET /api/inventory` hides `empty` and `discarded` unless
  `include_inactive=true`. Keeps the 30 s polling payload small on an always-on device.
- Write a `consumption_log` row on consume and on discard (`crud/inventory_item.py` writes
  none today), so P3's acceptance week produces waste and usage history.
- Frontend `types/inventory.ts` updated; `InventoryList` drops the `productNames` prop path
  once S2 lands (keep it optional until then).
- **Acceptance:** `GET /api/inventory` returns names without an extra products request;
  inactive items hidden by default; quantity JSON type asserted; existing inventory tests extended.
- As built (branch `feat/mvp-s1-inventory-product-fields`):
  - [x] Response gains `product_name`, `category`, `category_icon` and also `category_name`
    (display text for the card subtitle, so S2 needs no categories fetch). Every create,
    update, consume and get path eager-loads product and category.
  - [x] DEC-2 via one shared `JsonDecimal` type in `schemas/types.py`, applied to inventory,
    product, shopping list and consumption log schemas. Scanner responses and WebSocket
    payloads still send quantities as strings; they build their own dicts. Follow-up debt.
  - [x] `include_inactive` query parameter. An explicit `status` filter always wins.
  - [x] `consumption_log` rows: `use_partial` / `use_full` on consume (API and scanner),
    `discard` once on the transition to `discarded`, staged in the same transaction.
  - [x] Frontend types mirror the new fields; `InventoryList` prefers `item.product_name` and
    shows the category name. The `productNames` prop and products fetch go in S2.

#### MVP-R1 — split into R1a, R1b and U1 (operator ruling 2026-09-14)
Rulings: two PRs; category suggested **inline** in the extraction call (a second call on
`muse-glimmer` costs ~40 s); unit conversions `l→dl ×10`, `ml→dl ÷100`, `kg→g ×1000`,
`unit→pcs` (tsp/tbsp only from manual entry); migrating existing `ml` data is its own
increment U1 after R1b, before R2 creates products.

#### MVP-R1a — Extraction layer (branch `feat/mvp-r1a-extraction-layer`)
- [x] Settings: gateway `http://192.168.0.94:9292/v1`, `LLM_MODEL=muse-glimmer`,
  `LLM_MAX_TOKENS`, `LLM_TIMEOUT`, `LLM_REASONING_STRENGTH` (`xhigh|high|medium|low`, empty to
  omit), `MINERU_LANG=latin` (PaddleOCR has no `fi`), `MINERU_TIMEOUT=120` (empty env value
  accepted). Example env files and `docs/DEPLOY.md` updated.
- [x] `llm_extractor.py` rewritten to the R0 request: compact contract
  `{"s","d","p":[{"n","q","w","c"}]}` (since grown `g` in MVP-R2, and `pw`/`sl` in Q2/Q6),
  strict `json_schema` with `c` limited to the DB
  category ids (listed with display names in the prompt), text pre-filter, trailing-price
  stripping, one `LLMExtractionError`. `extract_from_text` and `extract_from_image`. The
  store-hint duplicate and the deprecated flat extraction fields are gone.
- [x] `ocr_service.py`: `OCRUnavailableError` on connect errors, timeouts and 5xx; real
  content type; configurable language; pdfplumber off the event loop.
- [x] Pipeline: PDF → text; image → MinerU text, or the vision model when MinerU is
  unavailable or finds nothing. `ocr_structured` stores `method`, `store_chain`,
  `purchase_date`, `lines`; store and date fill the receipt when the user left them empty.
- Measured before committing to the schema (R0 harness with `s`, `d`, `c` added): 49/49
  products, all quantities and weights, store and date correct; text 45–53 s, vision
  48–52 s; household items get no category, eggs initially did because only ids were listed.

#### MVP-R1b — Typed extracted items with per-item match
- New schema `ExtractedItem` in `schemas/receipt.py`: `name`, `quantity`, `unit`,
  `product_id | None`, `match_score | None`, `match_confidence | None`,
  `suggested_category | None`, `location`, `storage_type`. `ReceiptResponse` exposes
  `items: list[ExtractedItem]` (derived from `ocr_structured.lines`), plus `store_chain` and
  `purchase_date`.
- `ReceiptProcessingService` writes the match result *per item* (today only the count
  survives). Unmatched items keep `product_id = null`.
- Alias-first matching (the general learning mechanism): before RapidFuzz, look up
  `store_product_alias` by normalised `receipt_name` (scoped to `store_chain` when known);
  a hit is `exact`. Alias names also join the fuzzy candidate set so OCR-noise variants of a
  known line still land on the right product. The table and model exist and are unused today.
- Unit normalisation in one backend function with tests: weight lines → `g` (`kg ×1000`),
  volumes → `dl` (`l ×10`, `ml ÷100`), counts → `pcs`. `ExtractedItem.unit` and
  `ConfirmedItemCreate.unit` use it.
- One `ReceiptStatus` enum in `schemas/receipt.py`: `uploaded | processing | completed |
  failed | confirmed`; model default and `crud/receipt.py` use it (today three values disagree).
- `suggested_category` comes from the inline `c` field (R1a). `location` and
  `storage_type` are derived from it (`frozen→freezer`; `pantry`, `condiments`, `snacks`,
  `beverages→pantry`; else `main_fridge` / `refrigerator`); fix the existing map in
  `crud/product_master.py`, which uses non-seeded ids (`seafood`, `bakery`, `grains`).
- Frontend `types/receipt.ts` rewritten to mirror the schema (the current `ParsedProduct`
  type describes fields the backend never produced).
- **Acceptance:** per-item `product_id` and `suggested_category` round-trip through
  `GET /receipts/{id}`; an alias hit wins over a fuzzy candidate; unit normalisation and the
  status enum are covered.
- As built (branch `feat/mvp-r1b-receipt-items`), rulings of 2026-09-14:
  - [x] **Pack sizes are not parsed from names**: a weight line becomes grams, everything else
    pieces (`GLÖGI 1L` ×2 → 2 pcs). Pack size becomes the product default quantity in R2/U1.
  - [x] Pure rule modules: `services/units.py` (`to_canonical`: kg/g → g, l/dl/cl/ml → dl,
    pcs/kpl/unit/st → pcs), `services/storage.py` (category → storage → location, every
    seeded id explicit; unknown → fridge; `crud/product_master.py` and the scanner use it, which
    fixes the non-seeded `seafood`/`bakery`/`grains` ids), `services/store_chain.py`
    (`S-KAUPAT`/`Prisma`/… → `s-group`, `K-Citymarket`/… → `k-group`, else a slug).
  - [x] `MatchingService.prepare()` loads products and aliases once per receipt; `match_line()`
    runs without queries: store alias exact (same chain, then any chain, verified and most
    seen first) → canonical exact → WRatio over canonical **and alias** names keyed by index.
    `MatchResult.source` is `alias | exact | fuzzy | fuzzy_alias`. Aliases are only **read**
    here; R2 writes them on confirm.
  - [x] Each stored line carries `product_id`, `product_name`, `product_storage_type`,
    `match_score`, `match_confidence`, `match_source`; `receipt.store_chain` gets the chain key.
  - [x] `ReceiptStatus` enum everywhere (model default `uploaded`, crud, processing, confirm,
    broadcast type, list filter rejects unknown values with 422). No migration: the column stays
    a string.
  - [x] `ReceiptResponse.items: list[ExtractedItem]` and `extraction_method`, derived from
    `ocr_structured` and tolerant of older shapes. `name_en`/`price` dropped (not extracted).
  - [x] Frontend `types/receipt.ts` mirrors the schema (`ExtractedItem`, `ReceiptStatus`, …).
  - [x] Only matches scoring at least `FUZZY_MATCH_THRESHOLD` (80, previously unused) are stored.
    Found in the end-to-end run: without it `CHEDDAR PUNAINEN` matched `PUNASIPULI` at 50 and
    `LIME` at 60. With it, the rendered receipt kept exactly the three right matches (canonical
    exact, a vision misread at 97.8, a misread alias at 98.2). R7 can still offer weaker
    candidates through `match_all` when the user searches.
  - Known, not fixed here: a failed re-process keeps the previous run's `ocr_structured`, so the
    items of a `failed` receipt can be stale; R3 owns error persistence and retries.

#### MVP-U1 — Unit vocabulary migration
- Alembic data migration for existing rows: `ml → dl` (÷100), `l → dl` (×10), `kg → g`
  (×1000), `unit → pcs`, on `inventory_item`, `product_master.default_unit/default_quantity`
  and `shopping_list_item`.
- `off_service.parse_off_quantity` returns `dl`/`g`/`pcs`; `crud/product_master._unit_type`
  knows `dl`, `tsp`, `tbsp`.
- Frontend `Unit` type becomes `dl | tsp | tbsp | g | pcs`; fixtures and `isCountable`
  updated; quantity display unchanged (it prints the unit string).
- **Acceptance:** migration up/down tested on a copy with mixed units; tsc and all suites green.
- As built (branch `feat/mvp-u1-unit-migration`), rulings of 2026-09-14:
  - [x] **Convert on write**: inventory, product (create and update), shopping list (create and
    update) and receipt-confirm requests accept `ml`, `cl`, `l`, `kg`, `kpl`, `unit`, `st` and the
    canonical units; amounts are scaled and stored canonical; unknown units return 422. Product
    `unit_type` is derived from the unit (`volume | weight | count`). Response schemas never
    convert, so a stray legacy row cannot break reads.
  - [x] **tsp and tbsp are canonical on their own**, never converted to dl.
  - [x] One conversion table in `services/units.py` (`canonical_factor`,
    `to_canonical_decimal`, `unit_type_for`); OFF barcode quantities use it (`1 L` → 10 dl).
  - [x] Data migration `a4f8c2d91e37` scales `consumption_log` (via its item's unit, first),
    `inventory_item`, `product_master` (amounts, unit, unit_type) and `shopping_list_item`;
    unknown units are left and reported. Downgrade only restores `dl → ml` (lossy by design).
    Tested in pytest and up/down/up on a throwaway database with legacy rows.

#### MVP-R2 — Confirm creates products for new items; overrides
- `ConfirmedItemCreate`: `product_id: UUID | None`, `name: str | None`, `category: str | None`,
  `quantity`, `unit`, `purchase_date`, `expiry_date: date | None`, `location: str = "main_fridge"`.
  Rule: `product_id` or (`name` and `category`) required.
- When `product_id` is null: create `ProductMaster` (canonical_name = name, category, shelf
  life from the category default, `unit_type`/`default_unit` derived from `unit`,
  `storage_type` from the category mapping in R1), then the inventory item. Expiry =
  override if given else purchase_date + product shelf life. `location` = override if given
  else the category-derived default (never a blanket `main_fridge`).
- Learning: for every confirmed item upsert a `store_product_alias` row (`receipt_name` =
  extracted name, `store_chain` = receipt chain or `unknown`, `product_master_id`,
  `manually_verified = true`, `occurrence_count += 1`). This is what makes the second receipt
  from a store arrive mostly pre-matched.
- Broadcast `inventory created` for each item (rule: mutating endpoints broadcast).
- **Acceptance:** confirm with a mix of matched, new, and skipped items yields the right
  product, inventory and alias rows with category-derived locations; duplicate confirm of
  the same receipt is rejected (409).
- As built (branch `feat/mvp-r2-confirm-generic-products`), rulings of 2026-09-14:
  - [x] **Products are generic.** SNELLMAN and ATRIA NAUDAN JAUHELIHA are one product; brand,
    fat content and cut do not matter. Names are **English** first (language options later).
  - [x] Extraction contract gains `g` (generic English name, required in the schema) with
    examples in the prompt; the catalog's product names (up to 300) are listed so the model
    reuses them. Stored per line as `generic_name`; `ExtractedItem.generic_name`.
  - [x] Matching: alias of the printed name → exact generic name → exact printed name → best
    fuzzy of generic-vs-products and printed-vs-products-and-aliases (threshold 80).
  - [x] `services/receipt_confirm.py`; the endpoint maps its errors (404, 409, 400). One
    transaction with a row lock on the receipt; any invalid item writes nothing.
  - [x] Items: `index` (line; learns the alias), `product_id`, or `name` (defaults to the line's
    generic name) with `category` (defaults to the line's). A name is reused
    case-insensitively, including within one confirm; new products take shelf life from the
    category, storage from the category mapping, units from the confirmed unit.
  - [x] `expiry_date` (source `manual`) and `location` overrides; default location follows the
    product's storage type.
  - [x] **Only `completed` receipts can be confirmed**; confirmed → 409 "already confirmed",
    others → 409 "not ready". The `200 success: false` error path is gone.
  - [x] Aliases keyed by printed name and chain: created verified, or reinforced
    (`occurrence_count + 1`) and corrected to the chosen product.
  - [x] Broadcasts after commit: `inventory created` per item, then the receipt status.
  - [x] `LLM_MAX_TOKENS` default 8192: the 49-line receipt with generic names used 3758.
  - [x] Frontend types: `generic_name`, `ConfirmedItemCreate`, `ReceiptConfirmRequest`,
    `ReceiptConfirmResponse` (no UI; R7).
  - [x] E2E with `muse-glimmer` recorded in `docs/vLLM_MANUAL_TEST.md`: a second receipt with
    other brands arrived 11/12 pre-matched.

#### MVP-R3 — Background receipt processing
- `POST /receipts/{id}/process` sets `processing_status = "processing"`, schedules the
  pipeline via FastAPI `BackgroundTasks` with its own DB session, returns `202` with the
  receipt. `GET /receipts/{id}` reflects `processing → completed | failed` with `error`
  persisted on failure. Existing WebSocket broadcasts unchanged.
- Migration adds `error` and `processing_started_at` to `receipt`.
- Stale-state recovery: a receipt `processing` for more than 10 minutes is treated as
  `failed` on read and on `/process` (a container restart or a hung OCR call must not leave it
  stuck behind the 409). `/process` is allowed on `failed`.
- Celery is removed in F2; nothing here depends on it.
- **Acceptance:** endpoint returns within 200 ms in tests with the pipeline mocked; status
  transitions and stale recovery covered; a second `/process` while processing returns 409;
  `/process` on a `failed` receipt re-runs.
- As built (branch `feat/mvp-r3-receipt-queue-worker`), rulings of 2026-09-14:
  - [x] **Postgres queue + one worker service** instead of `BackgroundTasks`: the model serves
    one request at a time, the API runs two uvicorn workers, and the queue must survive
    restarts. `services/receipt_queue.py` (enqueue, FIFO claim with `FOR UPDATE SKIP LOCKED`,
    stale failure, queue position); `app/worker/` (`python -m app.worker`, `kyokki-worker`
    service in both compose files).
  - [x] **Uploads queue automatically** on both channels (`/scan` returns `queued`).
    `/process` returns 202 and only re-queues `failed` or pre-queue `uploaded` receipts; 409 for
    queued/processing ("already queued or processing") and completed/confirmed ("already read").
  - [x] New status `queued`; migration `c3e9a7b5d1f2` adds `queued_at`,
    `processing_started_at`, `error` (last failure, max 500 characters, cleared on success).
  - [x] Stale recovery: `processing` for more than `RECEIPT_STALE_MINUTES` (10) becomes `failed`
    with an error, checked by the worker loop and on `GET /receipts`, `GET /receipts/{id}`,
    `/process`. Settings `RECEIPT_WORKER_POLL_SECONDS` (2) and `RECEIPT_STALE_MINUTES`.
  - [x] Telegram bot: no in-memory processing queue; the handler reports the queue position
    from the database and a `ResultNotifier` edits the acknowledgement when the receipt is
    finished. A bot restart loses only pending message edits.
  - [x] Shared `core/service_runner.py` for SIGTERM handling in the worker and the bot.
  - [x] E2E with `muse-glimmer` (API + worker processes): two uploads answered `queued` in
    281 ms and 32 ms and were read back to back (62 s, then 28 s); a worker killed mid-read
    left the receipt `processing`, back-dated 11 minutes it read as `failed` with the error,
    `/process` re-queued it (202, a second call 409), a restarted worker completed it, and
    `/process` on the completed receipt answered 409.

#### MVP-R3b — Generic heuristic fallback
- When extraction fails or times out, a deterministic, store-agnostic line parser turns
  `NAME … PRICE` lines (with an optional following `n KPL` / `x,xxx KG` line) into
  `ExtractedItem` rows, so `completed` always has rows on the review screen. Marks the receipt
  `extraction_method = "heuristic"` so R7 can show a hint. The grammar in the
  `ARCHITECTURE.md` appendix is the reference; chain-specific rules stay post-MVP.
- **Acceptance:** the 60-line S-kaupat text yields ≥ 80 % of product lines with no LLM
  call; a failing LLM call degrades to heuristic rows rather than `failed`.
- As built (branch `feat/mvp-r3b-heuristic-fallback`), 2026-09-14:
  - [x] `app/parsers/heuristic.py` `parse_receipt_text`: `NAME PRICE [PRICE] [VAT code]`
    product lines, `n KPL` / `n x` quantity and `x,xxx kg` weight lines after them, negative
    prices (leading or trailing minus) skipped as discounts, header store and first valid date.
    Skip list shared with the LLM prefilter (`app/parsers/receipt_lines.py`) and extended with
    deposits, Plussa, Lidl Plus savings and card payment lines.
  - [x] S-kaupat order: 49/49 names, 11/11 quantities, 10/10 weights (fixtures in
    `backend/tests/fixtures/receipts/`, expected values checked against the R0 ground truth);
    K-Group and Lidl appendix snippets parse too.
  - [x] Fallback only when there is text (PDF or OCR): on `LLMExtractionError` or when the
    model returns no lines. Unreadable text or the vision path still fail as before.
    `extraction_method = "heuristic"`, `fallback_reason` stored and returned.
  - [x] `/process` re-queues a completed heuristic receipt (until confirmed) so the model can
    read it later; other completed receipts stay 409. The Telegram summary says when a receipt
    was read without the model.
  - [x] E2E: worker with the gateway unreachable read the S-kaupat PDF in ~4 s as heuristic
    (49 items, 11 quantities, 10 weights, store and date); `/process` with `muse-glimmer` back
    re-read it as `text` (49 generic names, 40 categorised); a second `/process` was 409.

#### MVP-T1 — Telegram receipt drop-in bot
Operator input 2026-09-14: receipts are mostly digital (online grocery order PDFs, S-Group /
K-Plussa app receipts) plus some photos of paper receipts; the phone is Android. The easiest
drop-in is sharing the file to a private Telegram bot from the phone's share sheet, at home or
away, with no port forwarding.
- Separate compose service `kyokki-telegram` running `python -m app.telegram_bot` from the API
  image: Telegram Bot API over `httpx` with `getUpdates` long polling (outbound only, no new
  dependency). Starts only when `TELEGRAM_BOT_TOKEN` is set.
- Settings: `TELEGRAM_BOT_TOKEN` (secret, `stack.env` only, never logged),
  `TELEGRAM_ALLOWED_CHAT_IDS` (comma-separated). Messages from other chats are ignored except
  `/start`, which replies with the chat id so setup needs no guessing.
- Accepts documents (`application/pdf`, `image/*`) and photos (largest size). Telegram
  recompresses photos, so the `/start` help says to send paper-receipt photos "as file" for best
  OCR. Files are downloaded with `getFile` (Bot API limit 20 MB) and stored through the same
  path as `POST /api/receipts/scan` (`crud/receipt.create_receipt`).
- Duplicate guard: a SHA-256 of the file content is stored on the receipt (migration adds
  `content_sha256`, indexed); sharing the same file twice replies "already received" with the
  earlier result instead of creating a second receipt.
- Processing: calls `ReceiptProcessingService` (after R3, schedules the background job
  instead). Replies immediately "Received, reading the receipt…", then edits or follows up with
  the result: store, date, `n` items (`m` matched) and a pointer to review on the iPad; on
  failure a short reason. Loyalty-app screenshots are clean images and take the MinerU/vision
  path; PDFs take the pdfplumber text path.
- Privacy note in `docs/DEPLOY.md`: receipts pass through Telegram's servers (they include the
  last card digits); the allowlist keeps the bot private.
- **Acceptance:** tests with a mocked Bot API for allowlist, `/start`, PDF and photo handling,
  duplicate detection and failure replies; manual check sharing an S-kaupat order PDF and a
  loyalty-app screenshot from the Android phone to the bot on the homelab stack.
- As built (branch `feat/mvp-t1-telegram-bot`), rulings of 2026-09-14:
  - [x] **Shared ingest** `services/receipt_ingest.py` for both channels: allowed types (PDF,
    JPEG, PNG, WebP), SHA-256, duplicate lookup; a unique-index race returns the existing receipt.
    Migration `b7d3e5f1a2c4` adds `receipt.content_sha256` (unique, nullable for old rows).
  - [x] **Duplicates rejected on both channels**: `POST /api/receipts/scan` answers 409 with
    `{"message": "Receipt already uploaded", "receipt_id": ...}`; the bot answers "Already
    received" plus the earlier summary when it was read.
  - [x] **Reply** is a summary plus unmatched names: "S-group, 2.1.2026: 49 items, 3 matched.
    New: … (+38). Review on the iPad." Up to 8 names; the "Received" message is edited in place.
  - [x] Package `app/telegram_bot/` (client, messages, handlers, worker, runner). One sequential
    worker because the model serves one request at a time; the acknowledgement reports the queue
    position. Queued jobs are in memory: receipts not read before a restart stay `uploaded`.
  - [x] Token is a `SecretStr`; `httpx`/`httpcore` loggers set to WARNING because Bot API URLs
    carry the token; `TelegramError` messages never include the URL. Strangers get only their
    chat id on `/start`, and their messages are not logged.
  - [x] `kyokki-telegram` service in both compose files (no port; idles without a token);
    `.env.example`, `stack.env.example` and the `docs/DEPLOY.md` "Telegram bot" section.
  - [ ] Manual check with a real bot on the homelab (needs the operator's @BotFather token).

#### MVP-R4 — Real-receipt validation on the homelab
- Run at least five real receipts through the deployed stack via the API. Record per receipt:
  OCR time, LLM time, items extracted, items matched, failures. Append to
  `docs/vLLM_MANUAL_TEST.md`.
- Apply R0's winning settings in `llm_extractor.py`. Whatever works becomes the single
  documented default in `config.py`, `.env.example` and `stack.env.example`. Include OCR
  language as a measured variable.
- Settled 2026-09-16: **the model drift is gone.** `config.py`, `.env.example`,
  `stack.env.example` and `docker-compose.prod.yml` all say `c2.muse-glimmer`,
  `http://192.168.0.94:9292/v1`, MinerU `http://192.168.0.94:8008`, `MINERU_LANG=latin`,
  `LLM_MAX_TOKENS=8192`. Only older design docs still name Qwen; do not chase them.
- Measurement is in place (branch `feat/mvp-p1-r6-r8-app-shell`): every read logs one line with
  `receipt_id`, `ocr_seconds`, `llm_seconds`, `total_seconds`, `method`, `items_extracted` and
  `items_matched`. `JSONFormatter` used to drop unknown extras, so nothing could be timed from
  the logs before this. What is left for R4 is five real receipts and the write-up.
- **Acceptance:** 5/5 receipts reach `completed` in under 120 s each with ≥ 80 % of line
  items extracted. If this cannot be met, stop and file a DEC before building R6/R7.
- Prep done 2026-09-16 (branch `fix/homelab-endpoints-and-generic-naming`): MinerU is back at
  `192.168.0.94:8008` and the gateway now serves per-GPU copies; `c0` is reserved for the
  operator's agent, so the default model is `c2.muse-glimmer`. Compared against `c2.gemma-26b`
  and `c2.qwen3.8-27b` on the real contract: all three extract 49/49 lines, muse-glimmer wins on
  generic-name quality (singular, correct Finnish). Prompt now demands singular names and names
  household products. Numbers in `docs/vLLM_MANUAL_TEST.md`. R4 itself still needs the deployed
  homelab stack.

#### MVP-C1 — BottomSheet and Toast primitives
- `components/ui/BottomSheet.tsx`: portal, backdrop, slide-up, ESC and backdrop close, focus
  trap, 44 pt controls. `components/ui/Toast.tsx` + `hooks/useToast.ts`: success/error,
  auto-dismiss, stacking. React context; no Zustand needed for MVP.
- **Acceptance:** RTL tests for open/close, focus, dismiss; used by C2, S3, S4, R7.
- As built (branch `feat/mvp-c1-bottomsheet-toast`):
  - [x] `BottomSheet`: portal, `role="dialog"` named by its title, ESC / backdrop / close
    button, Tab wrap, focus restored to the trigger, body scroll lock, optional footer,
    safe-area bottom padding. Slide-up is a CSS keyframe (`animate-sheet-up`), not a
    frame-driven transition: a hidden tab or resuming PWA pauses `requestAnimationFrame`, and
    the first version left the sheet stuck off-screen in that case (found in the browser check).
  - [x] `ToastProvider` + `useToast()`: `success` / `error` with an optional action (e.g. a
    future Undo), 3 s / 5 s auto-dismiss, at most 3 stacked, top centre above sheets. Mounted in
    `app/providers.tsx` inside the query client, so any component or hook can raise toasts.
  - [x] Demo sections in `/components-demo`. Dropped for MVP: sheet sizes, warning/info toasts.

#### MVP-C2 — ConsumptionSheet
- Tap an `InventoryItemCard` → BottomSheet with ¼ ½ ¾ Done. Amount = fraction of
  `initial_quantity`, capped at `current_quantity`; Done = `current_quantity`.
- Calls `useConsumeInventoryItem` (optimistic update exists), toast on success, rollback plus
  error toast on failure. Wire `onConsume` from `page.tsx` through `InventoryList`.
- **Acceptance:** calculation tests (¼ of 10 dl = 2.5 dl; cap when 1 dl left), flow test
  with msw, rollback test.
- As built (branch `feat/mvp-c2-consumption-sheet`), with operator rulings of 2026-09-13:
  - [x] `components/inventory/ConsumptionSheet.tsx` opened from the card's Consume button (the
    card has no whole-card tap: `Card` renders a `<button>` and would nest the action buttons).
    ¼ ½ ¾ Done for measured units; **−1 −2 −3 Done for `pcs`/`unit`** (ruling), counts not less
    than what is left disabled. Rules and rounding live in `lib/consumption.ts`.
  - [x] **No Undo** (ruling): the backend has no clean reversal. Mistakes are fixed in S4.
  - [x] `useConsumeInventoryItem` now updates every cached inventory list optimistically (it
    only touched the detail cache, which the home page never reads), rolls all of them back on
    error, invalidates on settle, and **never retries**: `app/providers.tsx` retries mutations
    once, consuming is not idempotent, and TanStack pauses retries in a hidden tab, which left
    the optimistic value up with no error (found in the browser check against the real API).
  - [x] `lib/api/client.ts` reads FastAPI's `detail` (string or validation list) for
    `APIError.message`. The sheet shows 4xx messages as-is and "Could not update <name>" for
    5xx and network errors.
  - [x] msw is set up for Jest: `jest.polyfills.js`, `customExportConditions: ['']`, an ESM
    transform exception for `until-async`, and `test/msw/server.ts` (opt-in per test file).
    `app/__tests__/consume-flow.test.tsx` covers the optimistic update, the POST body, the
    toast and the rollback.
  - Items with equal expiry dates came back in varying order, so cards swapped places after
    refetches. Resolved in S2 (stable sort on client and server).

#### MVP-S2 — Stock view
- Default query hides `empty` and `discarded`. Sort by `expiry_date` ascending. Group by
  `location` (Fridge / Freezer / Pantry) with counts. "Expiring soon" (≤ 3 days) pinned on top.
- Uses `product_name` from S1; remove the products list fetch from `page.tsx`.
- **Acceptance:** tests for sort, grouping, hiding; visual check in iPad landscape.
- As built (branch `feat/mvp-s2-stock-view`), with the operator ruling of 2026-09-14:
  - [x] `lib/stock.ts` `buildStockView`: hides empty/discarded (so an optimistic Done removes
    the card at once), pins items expiring in ≤ 3 days (expired included) **only** in
    "Expiring soon" (ruling: no duplicate cards), then groups Fridge / Freezer / Pantry and an
    "Other" group for unknown location strings (the API accepts any string). Empty groups hidden.
  - [x] Stable order everywhere: expiry, then `created_at`, then `id`, in `compareStock` and in
    `crud/inventory_item.py` (list and scanner consume). The backend test rewrites rows first,
    because Postgres only reshuffles ties after an UPDATE.
  - [x] `InventoryList` renders labelled sections with count chips, two-column grid from `lg`
    (iPad landscape); grouped cards drop the location from the subtitle, pinned cards keep it.
  - [x] Products fetch, name map and "Could not load product names" banner removed from the
    home page. `hooks/useProducts.ts` stays for S3.
  - Checked in Chrome at 1280 px against the real API: section order and counts, two columns,
    tie order unchanged after a consume rewrote a row, Done on a pinned item removes it.
    Not yet checked on the iPad itself.

#### MVP-S3 — Quick Add item
- "+ Add" opens a BottomSheet: product search (`GET /api/products?search=`) with
  "Create new: <typed name>" fallback that asks for category (from `GET /api/categories`),
  then quantity, unit, location; expiry pre-filled from category shelf life, editable.
- New product → `POST /api/products` then `POST /api/inventory`. `lib/api/categories.ts`,
  `hooks/useCategories.ts`, `hooks/useProducts.ts` create mutation.
- **Acceptance:** add existing and add new both land in the list; validation for quantity > 0.
- As built (branch `feat/mvp-s3-quick-add`), rulings of 2026-09-14:
  - [x] **One backend call** `POST /api/inventory/quick-add` instead of `POST /products` then
    `POST /inventory` (no orphan products, no "milk"/"Milk" duplicates). Takes `product_id` or
    `name` (+ `category` for a new product), quantity, unit (convert on write), optional
    location, purchase date (default today) and expiry (source `manual`).
  - [x] R2's product rules moved to `services/generic_products.py` (`ProductResolver`,
    `build_inventory_item`) and are shared by confirm and quick add. New hand-typed names get a
    capital first letter ("oat drink" -> "Oat drink").
  - [x] `GET /api/categories` returns `default_storage`, so the sheet preselects the location
    without a frontend copy of the mapping.
  - [x] `QuickAddSheet` from "+ Add" on the home page: debounced product search with
    "Create new: <name>", category grid, quantity (must be > 0), unit, location, expiry
    prefilled from shelf life (sent only when edited). Errors keep the sheet open.
  - [x] E2E in Chrome against a throwaway DB: new product, reuse by different case, new frozen
    product with edited expiry landing in the Freezer group, quantity 0 blocked.

#### MVP-S4 — Item edit sheet
- Long-press or "⋯" on a card: adjust current quantity, change expiry date, move location,
  "Mark as gone" (`PATCH status=discarded`), "Delete" (confirmation step, then `DELETE`).
- **Acceptance:** each action has a test; list refreshes; gone items disappear from default view.
- As built (branch `feat/mvp-s4-item-edit-sheet`), rulings of 2026-09-14:
  - [x] "Edit" on each card opens `ItemEditSheet`: quantity (in the item's unit), expiry,
    location, Save (only changed fields), Mark as gone (`status=discarded`, logged once),
    Delete with a confirmation step. Errors keep the sheet open. No long-press: the visible
    button is enough on the iPad.
  - [x] **Delete removes the item and its history**: `consumption_log` FK is now
    `ON DELETE CASCADE` (migration `d5f1b8c2e4a6`). Before this, deleting any consumed or
    discarded item returned 500. "Mark as gone" is the path that keeps history.
  - [x] **A quantity change is a correction, not logged**: 0 makes the item `empty`; lower
    amounts use the consume status rules (shared `apply_quantity_status`); an empty item
    brought back becomes active; above the full amount raises `initial_quantity`.
  - [x] A new expiry date without `expiry_source` becomes `manual`. `InventoryItemUpdate`
    rejects unknown `status`, `location` and `expiry_source` (422).
  - [x] Shared `components/ui/ChoiceGroup` (radio buttons, hidden inputs kept inside labels)
    and `LOCATION_OPTIONS`, used by Quick Add and the edit sheet. Delete removes the item from
    cached lists at once and is never retried.
  - [x] E2E in Chrome: consume ½ then delete (item and log gone), correct to 0 (empty, hidden),
    correct 4 -> 6 pcs + Pantry + expiry (initial 6, manual), mark as gone (one discard log).

#### MVP-R5 — Receipt types, API module, hooks
- `lib/api/receipts.ts`: `scan(file, meta)` multipart upload (do not set JSON content type),
  `get`, `list`, `process` (retry), `confirm`. `hooks/useReceipts.ts`: `useReceipt(id)` polls
  every 3 s while `queued | processing`, stops on `completed | failed | confirmed`; `useReceiptList`,
  `useUploadReceipt`, `useConfirmReceipt` (invalidates inventory lists).
- Status union copied from the single backend `ReceiptStatus` enum; quantity types follow DEC-2.
- **Acceptance:** msw tests including polling stop conditions and multipart body.
- As built (branch `feat/mvp-r5-r7-receipt-review`), 2026-09-16:
  - [x] `lib/api/receipts.ts` (`list`, `get`, `confirm`, `process`) and `hooks/useReceipts.ts`
    (`useReceipt`, `useReceiptList`, `useConfirmReceipt` with `retry: false`,
    `useReprocessReceipt`). Polling lives in pure helpers (`detailPollInterval`,
    `listPollInterval`): 3 s while a receipt is queued or processing, off once it is finished,
    30 s heartbeat for the list. `scan()` waits for R6, which is the only thing that uploads.

#### MVP-R6 — Scan page
- Re-scoped 2026-09-14: the Telegram bot (T1) is the primary drop-in from the phone, so the
  iPad page is a simple fallback upload rather than a camera flow.
- `/scan`: one "Choose a file" input (`accept="image/*,application/pdf"`; the file picker also
  offers the camera), optional store and date, Upload → scan (queued since R3) → navigate to
  `/receipt/[id]`. `ProcessingStatus` shows queued/processing with elapsed time and a failure
  state with retry.
- Client-side downscale before upload (canvas, long edge ≤ 2000 px, JPEG q 0.85); a 12 MP
  camera capture is 3–5 MB and inflates OCR time and prompt length.
- **Acceptance:** tests for the happy path and the failure path; manual test on the iPad.
- As built (branch `feat/mvp-p1-r6-r8-app-shell`), 2026-09-16:
  - [x] `/scan`: one file input (`image/*,application/pdf`), optional store and purchase date,
    Upload. Success goes straight to `/receipt/[id]`, which already shows the reading state and
    polls, so **no separate `ProcessingStatus` component was needed**.
  - [x] `lib/images.ts` downscales a photo to a 2000 px long edge at JPEG q 0.85 before upload
    and returns the original for PDFs, for images that already fit, and on any failure. The
    endpoint has no size limit of its own, so this is the only guard.
  - [x] Uploading a file already in the system opens the receipt that is there instead of
    reporting an error: the 409 carries `receipt_id`. `errorMessage()` in `lib/api/client.ts`
    learned to read an object `detail`, and `APIError.details` now carries it.
  - [x] `apiClient.upload` already existed and was called by nothing; it is now used and tested.

#### MVP-R7 — Receipt review page
- `/receipt/[id]`: one row per `ExtractedItem`: name (editable), quantity + unit (editable),
  matched product with confidence badge or "New product" with category picker
  (pre-filled from `suggested_category`), "Change product" search, include/skip toggle.
  Footer: n items to add, Confirm. On success: toast, invalidate inventory, go home.
- Confirmed receipts open read-only with a summary.
- A receipt with `extraction_method = "heuristic"` shows a hint ("read without the AI model",
  `fallback_reason`) and a "Read again with the model" action (`POST /process`).
- **Acceptance (as built covers all of this but re-matching):** tests for editing, re-matching,
  skipping, payload shape sent to confirm, and the read-only state.

- As built (branch `feat/mvp-r5-r7-receipt-review`), rulings of 2026-09-16:
  - [x] `/receipt/[id]`: one row per read line with the generic name (printed name beneath),
    quantity, unit and a category picker; include/skip per row; sticky footer with "Add n items"
    and the skipped count. A matched line shows "→ product" with its confidence and needs no
    category.
  - [x] **Lines with no category start skipped** and say why; choosing a category includes them.
    Household items stay out unless the cook wants them.
  - [x] Confirm sends `product_id` for matched lines and `name` + `category` for new ones, with
    the receipt's date (today when it has none); success toasts and returns to the stock list.
    Errors (409 included) keep the page with the edits intact.
  - [x] States: reading, failed with "Read again", confirmed read-only, not found. A heuristic
    receipt (MVP-R3b) says so and offers a re-read with the model.
  - [x] `ReceiptsBanner` on the home page: "n receipts waiting to review" links to the newest,
    "Reading a receipt…" while the worker has one, and a failed receipt links to its page.
  - [x] Not built here: per-line search to attach an existing product (needs a catalog first),
    the receipts list (R8) and the iPad upload page (R6); the Telegram bot covers drop-off.
  - [x] E2E in Chrome against a local stack: a 49-line receipt showed 40 included and 9 skipped;
    giving a compost bag a category made it 41; confirm created 41 items from 39 products
    (duplicate names merged), the banner disappeared, the receipt became read-only, and
    consuming an item from the list worked.

#### MVP-R8 — Receipts list
- `/receipts`: recent receipts with status chip, item counts, date; tap opens review. Lets the
  user leave during processing and come back.
- **Acceptance:** list renders all statuses; completed-unconfirmed are visually flagged.
- As built (branch `feat/mvp-p1-r6-r8-app-shell`), 2026-09-16:
  - [x] `/receipts`: store and date, what was read ("41 items, 3 already known") or the failure
    reason, and a `ReceiptStatusChip`. A receipt that has been read but not confirmed says
    **"Waiting for review"** in warning colours; the rest are Reading / Could not read / Added
    to stock. The whole row opens the receipt.
  - [x] **The list response was slimmed** (`ReceiptSummary`): no `ocr_raw_text`, no
    `ocr_structured`, no `items`, plus `limit` (1-200, default 50) and `offset`. The home banner
    polls this endpoint every 30 s, so it was shipping every receipt's full OCR text to the iPad.
  - [x] `ReceiptsBanner` now sends you here when more than one receipt is waiting; a single one
    still opens directly.

#### MVP-P1 — AppShell
- Persistent header/side rail: Inventory, Scan (primary, always visible), Receipts. Remove the
  `/components-demo` link from the header (page may stay for development). Landscape-first
  layout with a two-column inventory grid on iPad width; 44 pt targets everywhere.
- **Acceptance:** navigation tests; every MVP flow reachable within two taps from home.
- As built (branch `feat/mvp-p1-r6-r8-app-shell`), ruling of 2026-09-16 (**left side rail**):
  - [x] `components/layout/AppShell.tsx` in `app/layout.tsx`, so every route has it: Stock,
    Scan, Receipts, 56 pt targets, `aria-current` on the open one, and `/receipt/[id]` counting
    as Receipts. A rail down the left from `lg` (where the stock grid goes two-column), a bar
    across the top below it.
  - [x] Pages keep their own header and their own actions: the home "+ Add" did not move.
  - [x] `app/layout.tsx` gained `viewport: { viewportFit: 'cover' }`. Without it
    `env(safe-area-inset-*)` resolves to 0, so the safe-area padding already written into the
    sheets, the toasts and the receipt footer was doing nothing on the iPad.
  - [x] The "Components" link is gone from the home header; `/components-demo` still answers.
    `/receipt/[id]` now offers "Back to receipts".

#### MVP-P2 — PWA manifest and always-on refresh
- `app/manifest.ts` (Next 14 metadata route): name, icons 192/512, `display: standalone`,
  `orientation: landscape`, theme color; `apple-touch-icon` and `apple-mobile-web-app-*` meta.
- Inventory queries: `refetchInterval` 30 s, `refetchOnWindowFocus`, `staleTime` 10 s.
- Verify "Add to Home Screen" over HTTP on the iPad. If iOS refuses standalone mode without
  HTTPS, file a DEC to pull Traefik/TLS into MVP; otherwise TLS stays deferred.
- **Acceptance:** app launches from the Home Screen icon without browser chrome; list updates
  within a minute after a change made elsewhere; the runbook states the iPad setting that
  keeps the screen on (Auto-Lock: Never, or Guided Access), since a home-screen web app
  cannot do that itself.
- As built (branch `feat/mvp-p2-pwa-dark-refresh`), rulings of 2026-09-17:
  - [x] `app/manifest.ts` (`/manifest.webmanifest`) plus `metadata.appleWebApp` and
    `metadata.icons` in `app/layout.tsx`, and a `themeColor` light/dark pair. The manifest asks
    for landscape; **iOS ignores `orientation` for home-screen web apps**, so the mount decides.
  - [x] Icons: a drawn fridge mark, `public/icons/{icon-192,icon-512,apple-icon-180}.png`,
    generated by `frontend/scripts/make_icons.py` (pure stdlib, no dependencies). The stock
    `app/favicon.ico` is gone. Colours and paths live in `lib/brand.ts`.
  - [x] **Reversed the "no committed binaries" ruling**: `ImageResponse`/`next/og` cannot
    prerender on Windows (`fileURLToPath` "Invalid URL" in `@vercel/og`), so `npm run build`
    failed locally though CI would have passed. Three PNGs totalling ~5 kB instead.
  - [x] **`frontend/Dockerfile` now copies `public/`.** Standalone output does not include it,
    so the icons would have 404'd in production. Verified by building the image and listing
    `/app/public/icons`.
  - [x] Inventory polls: `INVENTORY_POLL_MS` 30 s and `staleTime` 10 s on `useInventoryList`.
    Before this only receipts polled, so a wall-mounted iPad showed stale stock indefinitely -
    `ARCHITECTURE.md` already claimed otherwise.
  - [x] **Dark mode now works** (operator ruling: follow the iPad's appearance). Tailwind
    `darkMode: ['variant', ...]` fires on `prefers-color-scheme: dark` and still honours a
    `.dark`/`.light` class; `globals.css` and `color-scheme` follow. 175 `dark:` variants were
    already written and had never once applied.
  - [x] Two latent bugs found by the visual pass: **`lib/` was missing from Tailwind's `content`
    globs**, so class strings built in `lib/` were only generated when a component happened to
    use the same string; and `getExpiryColor` had no dark variants at all.
  - [x] Not done: no service worker, because plain HTTP on the LAN is not a secure context, so
    registration is refused. Confirms rather than changes the post-MVP deferral.

#### MVP-P3 — Acceptance week
- Use it for a week. Scan every receipt, consume from the iPad, fix stock by hand when wrong.
  Log friction in this file under "Post-MVP frontier". Tick the eight acceptance items above.
- Wave H0 of the hardening track below runs before or alongside this week: it removes the
  data-loss and dead-display failures the reviews found, which would otherwise be logged as
  friction and then have to be fixed under acceptance pressure.

### Hardening track — findings of the 2026-09-17 reviews
Five reviews traced every surface at `23b83ad`: `docs/reviews/pipeline-receipt-processing.md`,
`pipeline-receipt-confirm.md`, `pipeline-foundations.md`, `pipeline-foundations-2.md` and
`pipeline-foundations-3.md`. Each finding there has a `file:line` and a failure scenario; the
items here are the PR-sized work that closes them, grouped into waves by what they unblock.
The matching redesign has its own spec, `docs/PRODUCT_RESOLUTION_SPEC.md`; wave H1 is that
spec's PR-1 to PR-7 under stable ids.

How this fits the priority rule: **H0 is MVP work** (the acceptance week cannot be run safely
without it), **H1 repairs MVP-R1b/R2 behaviour** (the matcher pre-selects wrong products and
confirm makes that permanent), and **H2 to H4 come after MVP-P3** unless the acceptance week
hits one of them, in which case that item moves up. The agent track (`docs/agent_TODO.md`)
starts after H2, because it needs the status machine, the vocabularies and the access key. (Amended 2026-09-25: the operator started it early; H23 and H24 are in, and AG1 is the access key.)

#### Decisions the track needs (operator-gated)

| ID | Question | Blocks | Recommended | Status |
| --- | --- | --- | --- | --- |
| DEC-5 | Access control for the LAN API: a shared secret header checked on every mutating route and the WebSocket (one env var, sent by the frontend proxy and the CLI), or Traefik forward-auth later, or stay open | H31, AG1 | shared header now; forward-auth when HTTPS lands | **settled 2026-09-25: AG1's named Bearer tokens** (`docs/agent_TODO.md`); every `/api` route needs one once configured, the iPad proxy adds a server-side token, the API port stays published for the agent. H31 folds into AG1 |
| DEC-6 | Next.js major upgrade (14 is unsupported; 1 critical, 2 high on paths this app has): before or after the acceptance week | H33 | right after P3; React 19 and the caching changes should not land during acceptance | open |
| DEC-7 | Scanner and Open Food Facts surface (~700 lines, no frontend caller, three known 500s): quarantine behind a flag, or route through `ProductResolver` now | H41 | quarantine until GS1/barcode work starts | open |
| DEC-8 | Receipt retention: delete the file N days after confirm and keep the structured lines; keep or drop `ocr_raw_text` after confirm | H35 | 90 days, drop the raw text on file deletion | open |
| DEC-9 | Categories: seed-only (remove POST and DELETE, storage stays a code map) or user data (storage becomes a column, delete becomes RESTRICT) | H22 | seed-only | open |
| DEC-10 | Expiry when an item is moved to the freezer: leave the product's shelf life (today: mince frozen on day one reads expired on day six), or a frozen-shelf-life rule per category | none yet | **settled 2026-09-19: a frozen-shelf-life rule per category** (Q12, PR #74). Taking it back out stays manual | closed |

#### Wave H0 — before the acceptance week

| ID | Side | Increment | Est. | Closes |
| --- | --- | --- | --- | --- |
| H01 | backend | **Test database isolation.** `conftest` derives `<POSTGRES_DB>_test`, creates it if missing, runs each test in a rolled-back transaction, imports settings lazily; `requires_db` applied automatically from fixture use in `pytest_collection_modifyitems`, the four decorative markers either meaningful or gone | 3h | F2 Critical #1, F3 Critical #2, F3 misjudgement 8 |
| H02 | repo | **Settings and commands that work on the workstation.** `extra="ignore"` in `Settings`; `ENV_FILE` moves to `backend/.env` with `backend/.env.example`; the CLAUDE.md table pins the interpreter (`backend/.venv` via `python -m`); `typecheck` compares against a committed baseline until H21 takes it to zero; the three undocumented settings get example lines | 2h | F1 Important (settings echo values), F3 Critical #2, F3 Minor (env examples) |
| H03 | infra | **Deploy runbook and liveness.** `--env-file` on the Telegram steps, the volumes claim fixed, `/health` checks Postgres and Redis with a 1 s budget, `kyokki-api` gets a healthcheck and `frontend` waits on it, `TZ=Europe/Helsinki` on every backend service | 2h | F3 Critical #1, F2 Minor (`/health`), F1 Minor (healthcheck, TZ) |
| H04 | frontend | **The display cannot go blank.** `error.tsx` and `global-error.tsx`; `StatusBadge` and every vocabulary-indexed map render unknown values as their raw string; `normalizeInventoryItem` narrows at the API boundary | 3h | F2 Critical #3, F1 Minor (no error boundary), F2 misjudgement 2 |
| H05 | backend | **No 500 on a reachable route.** Shopping and categories under `handle_integrity_errors`; product and category DELETE answer 409 naming what references them; OFF category ids mapped to seeded ids | 3h | F1 Critical #1-#3, F2 Critical #2 |
| H06 | frontend | **Green, not flaky.** Fake timers around the search debounce, `findBy` timeouts above debounce plus msw latency, `--detectOpenHandles` to find the leaked worker, real sleeps removed | 2h | F3 Critical #3, F3 Minor (sleeps) |
| H07 | backend | **Receipt pipeline seams.** `enqueue` is a conditional `UPDATE … WHERE processing_status IN (…)`; `/process` may re-read a completed receipt with zero lines; an image-only PDF goes through OCR then vision; the stored extension comes from the validated content type (also closes the NUL/long-suffix 500); upload byte cap at the API | 4h | Processing Important #1-#2, Confirm Important #1, F3 Minor (suffix) |
| H08 | both | **A receipt can always be finished.** Confirm with zero included lines is allowed and dismisses the receipt; a remembered non-food line that the cook includes with an `index` deletes its `non_food_name` row; only lines the cook has seen folded are sent as `non_food_indexes` | 3h | F1 Important (undismissable), Confirm Important #2 |

#### Wave H1 — product resolution (`docs/PRODUCT_RESOLUTION_SPEC.md`)

| ID | Spec | Side | Increment | Est. | Depends on |
| --- | --- | --- | --- | --- | --- |
| H11 | PR-1 | backend | `product_name` table (canonical plus synonyms), unique normalised canonical name after a dedupe migration, `ProductResolver` resolves by name, confirm learns synonyms | 4h | — |
| H12 | PR-2 | backend | `line_id` and `resolution` on stored lines; `ExtractedItem.match_source` becomes alias/name/selected/none plus `verified`; old blobs tolerated and tested | 3h | — |
| H13 | PR-3 | backend | `product_resolution.py`: deterministic tiers, `pg_trgm` candidate retrieval, one selection call per receipt validated against the offered candidates; fuzzy decision path, `match_all`, `match_product` and `FUZZY_MATCH_THRESHOLD` removed | 8h | H11, H12 |
| H14 | PR-4 | backend | Alias provenance (`source`), unique (chain, printed name), the learning table from spec 3.4, precedence verified before unverified | 3h | H13 |
| H15 | PR-5 | frontend | Review row: provenance chip (known / auto), **Change** control on the existing product search with a "New product" entry, detach | 6h | H12, H14 |
| H16 | PR-6 | backend | `POST /products/{id}/merge`; FKs to `product_master` become RESTRICT with a 409 naming the references (DEC-9 for categories) | 4h | H11 |
| H17 | PR-7 | pipeline | Catalog list leaves the extraction prompt behind a setting; measured on the 49-line fixture; default once quality holds | 2h | H13 |
| H18 | — | both | **Product editor**: rename, piece weight, shelf life, opened shelf life, unit; the Q2/Q4 leftover, and the only safe answer to a wrong first guess | 5h | H16 |

#### Wave H2 — foundations: state, schema, types, dates

| ID | Side | Increment | Est. | Closes |
| --- | --- | --- | --- | --- |
| H21 | backend | **Typed models.** `Mapped[]` and `DeclarativeBase`, the `row: Any` casts removed, mypy baseline to zero, CI gate fails on lint and type | 6h | F1 Important (CI gate), F1 misjudgement 4 |
| H22 | backend | **Delete semantics.** Every FK gets an explicit rule (RESTRICT with 409, or cascade where history belongs to the parent); category API per DEC-9 | 3h | F1 Critical #1-#2, F1 misjudgement 5, F2 Minor (spices) |
| H23 | backend | **One status machine.** `transition(item, event)` with an allowed-transition table: discard freezes quantity and blocks writes, correction above full re-labels, create enforces `current ≤ initial`, consume quantised to 2 dp with a unit and a zero-result refused, expiry ≥ purchase; `SELECT … FOR UPDATE` on consume and update | 6h | F1 Important (lost update), F2 Important #1-#2, F2 Minor (create, consume, expiry), F2 misjudgement 1 |
| H24 | both | **Closed vocabularies.** One `StrEnum` per vocabulary (inventory status, expiry source, location, shopping priority and source) used by the schemas and the crud rules; the TS types regenerated or checked against the schemas in CI (`avg_piece_grams` added, phantom list params removed) | 3h | F1 Minor (free strings, types drift), F2 misjudgement 2 |
| H25 | frontend | **One source of truth while a sheet is open.** Edit sheet diffs against the mounted snapshot; quick add derives location and unit from the resolved product, never from the chosen category, and hides "Create new" while the search is pending; the consumption mirror either follows the opened clock or stops predicting expiry | 4h | F2 Important #3, F2 Minor (quick add), F1 misjudgement 6 |
| H26 | backend | **An honest model boundary.** Every failure at the boundary is an `LLMExtractionError` with a kind (transport, format, truncated); JSON found with `raw_decode`, `finish_reason == "length"` stored as such, `w`/`q` coerced like `pw`/`sl`, receipt text fenced as data | 3h | F2 Important (non-httpx errors), F2 Minor (extractor), F2 misjudgement 5 |
| H27 | backend | **A structural heuristic parser.** A skipped line resets the current product, weights accept 1-3 decimals, `säästö` anchored to the loyalty forms, tests on the fixtures for each | 2h | F2 Important (deposit count), F2 Minor (parser) |
| H28 | both | **Dates have an owner.** The client sends `opened_date`, `purchase_date` and the "today" it used; the server validates and stores; `dates.ts` parses `YYYY-MM-DD` as local; the expiry badge and the quick-add default agree with the server | 3h | F1 Minor (two clocks), F1 misjudgement 8 |

#### Wave H3 — exposure, dependencies, retention

| ID | Side | Increment | Est. | Closes |
| --- | --- | --- | --- | --- |
| H31 | both | **Folded into AG1 (DEC-5, 2026-09-25).** ~~**The LAN is not the boundary** (DEC-5).~~ Shared secret header on every mutating route and the WebSocket handshake, `Origin` checked on the WebSocket, the upload route behind the same header, `API_PORT` no longer published by default (the frontend proxy is the door) | 4h | F3 Important (WebSocket, upload), F3 misjudgement 5, F1 Minor (API_PORT) |
| H32 | repo | **Reproducible builds.** `uv lock` or `pip-compile` for the backend, exact pins for React and react-query, `pip-audit` and `npm audit --omit=dev` in CI, dev dependencies out of the prod image, `.dockerignore` in both packages, non-root user | 3h | F3 Important (unpinned), F2 Minor (Dockerfiles), F1 Minor (root) |
| H33 | frontend | **Next.js 15/16** (DEC-6): React 19, async request APIs, caching defaults; the rewrite and the standalone Dockerfile re-verified; audit clean | 8h | F3 Important (Next 14 line) |
| H34 | backend | **Bounded work per receipt.** Page cap and byte cap before parsing, pdf parsing in a subprocess with a timeout, Redis client with socket and connect timeouts, broadcasts fire-and-forget with a timeout | 4h | F3 Important (large PDF), F1 Minor (Redis), F3 misjudgement 6 |
| H35 | both | **Things can be forgotten** (DEC-8). `DELETE /receipts/{id}`; a retention job that deletes the file N days after confirm; the Redis-listener log line carries type and id only; log rotation and a `pg_dump` plus `kyokki_data` backup script in the runbook | 4h | F3 Minor (retention, log payload), F1 Minor (backup), F3 misjudgement 7 |
| H36 | operator | **Rotate and purge.** Postgres password and gateway key rotated on the homelab; `stack.env` purged from the public history (open since MVP-F1) | 1h | F3 Important (history) |

#### Wave H4 — scanner, tests, docs, hygiene

| ID | Side | Increment | Est. | Closes |
| --- | --- | --- | --- | --- |
| H41 | backend | **Scanner quarantine or repair** (DEC-7). Quarantine: `SCANNER_ENABLED=false` leaves the router unmounted and its tests behind a marker. Repair: route through `ProductResolver`, validate quantity > 0, fail the scan when the mode cannot be read, mode state in Postgres | 3h / 8h | F1 Important (scanner), F2 Important (scanner), F1 misjudgement 7, F2 misjudgement 4 |
| H42 | backend | **Concurrency and tolerance tests.** Two sessions under `asyncio.gather` for `claim_next`, confirm and consume; `items_from_structured` on pre-R1b blobs; `requires_mineru` instead of bare skips; the Ollama integration tests deleted and the CI integration job made blocking | 4h | F3 Important (locks untested), F3 Minor (markers) |
| H43 | docs | **One owner for status.** The sprint block owns what is built; the ARCHITECTURE as-built note rewritten and pointed at it; README features trimmed to what exists; the two style profiles rewritten for this codebase or deleted; SETUP_SUMMARY deleted; FRONTEND_PLAN and SCANNER_ARCHITECTURE get status banners; CLAUDE.md rules either made true (products and categories broadcast, categories use `handle_integrity_errors`, shopping validation moves to the schema) or reworded, with a grep check per rule in CI | 3h | F3 Important (docs), F3 misjudgements 1-2, F3 Minor (rules, layout, stale docs) |
| H44 | repo | **Line endings.** `.gitattributes` with `* text=auto eol=lf`, one normalising commit | 1h | F3 Minor (CRLF) |
| H45 | frontend | **A status surface for an unattended display.** A persistent banner for last sync, worker or gateway unreachable, and failed actions with a retry chip; toasts stay for the happy path; icon buttons named with the product; sheet focus lands on the primary action; empty-stock copy names the real ways in | 4h | F2 Minor (toast, a11y, copy), F2 misjudgement 8 |
| H46 | backend | **A consumption history that can be read back.** Event vocabulary (consume, correct, discard, restore), `consumed_at` written, corrections logged, `meal_contexts` wired or dropped; prerequisite for post-MVP item 8 | 3h | F2 misjudgement 8 (log), F2 Minor (dead fields) |
| H47 | backend | **Telegram hygiene.** Exit non-zero on the 409 conflict from a second instance, `failure_text` without gateway internals, a separate dev token documented | 1h | F2 Important (two instances), F2 Minor (failure text) |

#### Wave H5 — data quality: what the first four receipts got wrong (operator report 2026-09-24)

Ordered by how far each is from the kitchen: H56 needs no code and fixes most of the catalog
today; H51 stops the matcher memorising its own mistakes; the rest follow. Findings under
"Operator friction log — matching, categories and shelf lives after four receipts".

| ID | Side | Increment | Est. | Closes |
| --- | --- | --- | --- | --- |
| H56 | operator | **Run the estimate.** Products → *Estimate the guesses*, dry run, then apply. On the homelab 54 of 65 products still carry their category's placeholder and 60 have no opened shelf life; the route exists since Q11 and has never been applied | 10 min | Q15 |
| H51 | backend | **A model guess never becomes a key.** ✅ A kept selection is still learned as a `model` synonym (operator ruling 2026-09-24: learn, do not silence), but tier 4 resolves a `model` row `verified = False` (the "auto" chip); the generic name is the cook's word only when the cook changed the product or typed the name; a `cook` or `canonical` claim re-points a `model` row (the cook's correction, or creating the product by that name, moves the key); "New product: <name>" looks the name up without model synonyms; the four reported pairs as confirm-then-resolve tests. No migration | 2h | Q13 |
| H52 | both | **The product is re-configurable.** ✅ (operator ask 2026-09-24: category, shelf life, frozen life, matching names). The editor gains a category picker (`ChoiceGroup` over `useCategories`, PATCH already accepts it); **frozen life per product, falling back to the category** (nullable `product_master.frozen_shelf_life_days` + migration, `_start_frozen_clock` prefers it, field in schema, type and sheet); `GET /products/{id}/names` listing learned names and printed receipt names with their source, `DELETE` for either, listed in the sheet with a remove control, canonical rows not removable. The cleanup path for keys already written | 5h | Q13, issue 3 |
| H53 | backend | **A shortlist that contains the answer.** ✅ The same-category fill in `TrigramRetriever` ranks by trigram over the whole category instead of taking the first five names alphabetically (a fruits line sees Apple, Banana, Grape, Kiwi, Lime and never Melon); an exact word hit on a canonical name is always offered; the selection prompt carries a null example; the reported pairs pinned as a fixture, deterministic parts unit-tested, the model part behind `requires_vllm` | 3h | Q14 |
| H54 | pipeline | **A Finnish glossary for extraction.** A short list of terms the model misreads (rypäle = grape, not raisin; tikkuperunat = french fries, not potato; mehu = juice; riisipiirakka = Karelian pasty; valmisruoka / ateria = ready meal) in `_INSTRUCTIONS`, measured on the 49-line fixture before and after: two prompt edits have silently killed the shelf-life estimates (Q7, Q8), so the fixture run is the merge gate | 2h | Q14 |
| H55 | backend | **A `ready_meals` category** (issue 2). ✅ Seed row (fridge, 4 days, frozen 90), `CATEGORY_STORAGE`, `PLAUSIBLE_DAYS`, the OFF mapping, `test_seed_categories`. Seed-only per DEC-9; `kyokki-migrate` reseeds on every deploy, so it ships itself and the extraction prompt offers it at once. The one existing ready meal (fish soup, filed under frozen) is moved by hand | 1h | issue 2 |
| H57 | backend | **Placeholders that are not wrong.** ✅ Seed defaults revisited per category (today carrot and potato inherit 5 days, tea 30, tortilla 5, egg 7); a migration updates category rows still at the old value and leaves edited ones alone; products already created keep theirs, which is what H56 is for | 1h | Q15 |
| H58 | frontend | **A shelf-life audit view.** ✅ Products sorted by provenance, values at the edge of their category band flagged, so a wrong estimate is caught on the iPad rather than in a spreadsheet | 2h | Q15 |

#### Wave V — the fridge view (operator ask 2026-09-24)

Frontend only, and independent of the backend H5 items, so it can run beside them; its order
against H52/H53 is the operator's call. Order V1 → V2 and V3 in parallel → V4. Findings and
rulings under "Operator friction log — the stock screen should look like a fridge". **Done
2026-09-25** (#92, #93, #94); see "Wave V as built". Not yet looked at on the iPad.

| ID | Side | Increment | Est. | Depends on |
| --- | --- | --- | --- | --- |
| V1 | frontend | **Staleness tiers and the tile.** ✅ `lib/staleness.ts` `stalenessOf(item, today)` on top of `calculateDaysUntilExpiry`: `stale` (expired or ≤ 1 day, red), `soon` (2-3 days, orange), `week` (4-7 days, green), `later` (8+, blue), `consumed` (status `empty`, grey). `IngredientTile`: rounded box, category emoji (`category_icon`), name, colour, no numbers; the tier also named in `aria-label` and carried by a shape or pattern cue, so colour is never the only signal. The demo-only `ExpiryBadge` in `components/ui/Badge.tsx` (its own thresholds) removed. Tests on every tier boundary | 3h | — |
| V2 | frontend | **Presence, not amounts** (UI only). ✅ A tile tap toggles consumed: on is the existing consume of everything left (status `empty`), off is a PATCH `current_quantity = initial_quantity` (a `correct` event, logged and undoable; `restore` would leave an empty item empty). Out of the UI: `QuantityBar`, the ¼ ½ ¾ / −1 buttons and the "left" line in `ConsumptionSheet` (which shrinks to Edit, Gone, Delete), the quantity field in `ItemEditSheet`, the quantity and unit inputs in `QuickAddSheet` (sends the product's `default_quantity`/`default_unit`, else 1 pcs), amounts on the Gone rows and in `summaryLine`, the undo label, and the receipt review's quantity and unit columns. `lib/consumption.ts` keeps `applyConsume` for the optimistic update and loses the fraction ladder; `contracts/status-transitions.json` unchanged. No backend change | 5h | V1 |
| V3 | frontend | **The fridge main view.** ✅ `/` becomes fridge-shaped: a **Going stale** shelf across the top (tiers `stale` and `soon`), then areas. `lib/fridge.ts` owns one `AREAS` map: Meat & fish (meat, fish), Veggies (produce), Fruits (fruits), Dairy (dairy, cheese), Bread, Drinks (beverages), Pantry (pantry, condiments, snacks), Ready meals (ready_meals, added by H55), Freezer (`location = freezer`, overrides the category), Other (unknown category). An area shows its tiles' colours as a strip of dots, not a count. Replaces the location grouping of `InventoryList` / `buildStockView` (`lib/stock.ts`). Landscape iPad first | 6h | V1 |
| V4 | frontend | **Area drill-down grid.** ✅ An area tap opens `/area/[id]` (a route, so the back gesture works): a grid of `IngredientTile`s, stale first, no numbers. Tap toggles consumed (V2); "…" or a long press opens the edit sheet. Items consumed in the last 24 h stay as grey tiles at the end, so a mis-tap can be taken back: `include_inactive` plus a client filter on `consumed_at`, and a `consumed_since` query param as a backend follow-up if the payload grows | 4h | V2, V3 |

Report keys: Processing = `pipeline-receipt-processing.md`, Confirm = `pipeline-receipt-confirm.md`,
F1 = `pipeline-foundations.md`, F2 = `pipeline-foundations-2.md`, F3 = `pipeline-foundations-3.md`.

### Post-MVP frontier (do not start before MVP-P3)

> Order superseded 2026-12-13 by "Current frontier" at the top; the entries below are detail.

**Agent interface track, started early on 2026-09-25** (`docs/agent_TODO.md`, AG0–AG7, planned
2026-09-14). A Hermes Agent or OpenClaw agent adds and consumes stock, creates generic products
and aliases, explores and cooks recipes, and builds shopping lists through the HTTP API, a
`kyokki` CLI with `-h` help and a SKILL.md. No MCP server. Recipes are their own native feature
(`docs/recipes_TODO.md`, operator 2026-10-18); the agent uses their endpoints. It absorbs parts of items 5,
6 and 8 below: name-based consume is shared with Home Assistant, and shopping-list generation.

Ordered by expected value once MVP is live.
1. WebSocket live updates in the PWA (`services/websockets.py` already broadcasts). Needs H25
   first: with push updates, a sheet holding a stale snapshot turns every edit into a lost
   update. Also needs H31: the WebSocket has no origin check today.
2. ~~"Opened" tracking~~ — done as Q5 (PR #49): consuming from sealed sets `opened_date` and
   the opened clock shortens expiry.
3. GS1 DataMatrix parser (`backend/app/services/gs1_parser.py` — no stub exists yet).
4. ~~HTTPS~~ — live (Let's Encrypt, `kyokki.lan.tuomovendelin.fi`; noted 2026-10-04). Left: a service
   worker and an offline queue.
5. ~~Shopping list UI, minimum-stock auto-add~~ — done: the screen (#148), auto-add below the
   minimum (#161).
6. ~~Home Assistant REST endpoints~~ — done (#154, `docs/HOME_ASSISTANT.md`).
7. Barcode scanning in the PWA camera; Raspberry Pi scanner station.
8. Multi-receipt batch (several files per upload on `/scan`: #184; no batch id or consolidated review),
   consumption learning, analytics. (Recipes: `docs/recipes_TODO.md`, native,
   2026-10-18; meal plans stay here.) H46 gives this a history to learn from. It dropped
   `consumption_context` and `category.meal_contexts` because nothing wrote or read them
   (operator, 2026-09-22): a meal or recipe context on consume comes back with whatever records
   it - most likely the agent track cooking a recipe, or an optional field on the consume API.
9. Learned store templates (`ADAPTIVE_PARSER_SPEC.md`): chain-specific parse rules that
   skip the LLM for known formats. Generalising accelerator, not a core dependency.
10. More receipt drop-in adapters: ~~e-receipt e-mail (IMAP) ingestion~~ (#164), ~~a watched folder~~ (#158),
    and ~~the Kyokki PWA as an Android share target~~ (#185). MVP covers the Telegram bot (T1) and iPad upload (R6).
11. Runtime simplification for single-node installs: one uvicorn worker with in-process
    broadcast, Redis optional (scanner mode state moves to Postgres).
12. ~~Undo for consume~~ — done 2026-09-22 as the general undo (`POST /api/inventory/undo`),
    in the header rather than on a toast; it reverses any logged change, consume included.
13. Product name languages: generic names are English since MVP-R2. Phase 1 done (#162): a
    per-device display language and per-product display names; receipts stay as printed. Phase 2
    done (#168): the daily screens' own text. Phase 3 done (#174): receipt, scan and area screens.
    Phase 4 done (#179): the products screen and the product sheet. Left: the operator's wording
    pass and odd model-proposed display names (operator, 2026-10-04: "surface level").
14. Meal sections (breakfast, lunch, dinner, snack) in the fridge view (asked 2026-09-24,
    deferred from wave V). Needs a per-product meal tag (model and migration) and an operator
    call on tags versus rules; the meal context of item 8 is the same data.
15. Recipes (asked 2026-09-24 as a recipes view inside the fridge view): a native backend and iPad
    feature with agent endpoints, `docs/recipes_TODO.md` RC1-RC7 (operator, 2026-10-18). Cooking from
    stock, gaps to the shopping list, substitutions. Needs CL8 L1 first.
16. Ingredient images beyond the category emoji: a product image field, from the OFF
    `image_url` in `off_data` or an upload (asked 2026-09-24; V1 starts with the emoji).
    Superseded by Q18 (per-product icons, 2026-09-26).

#### Operator friction log — the quantity and consumption model is too crude (2026-09-16)
Renamed F1-F6 -> **Q1-Q6** on 2026-09-17: `MVP-F1` and `MVP-F2` already exist in Wave 1, and
`DEC-3`'s Blocks column says a bare `F2` meaning the deployable stack.
Raised while MVP-P1/R6/R8 was in flight. These six belong together: today a product carries one
unit and a category-wide shelf life, and consuming offers the same buttons whatever the item is.
**Not before MVP-P3**, and "cooking staples" (flour, salt, oil as pantry constants) is explicitly
*not* now.

- **Q1 — Keep non-food off the stock list.** Towels, compost bags and cleaning supplies should
  not enter the food inventory by default. Partly covered: MVP-R7 starts a line with no category
  skipped, and the extraction prompt names household products. What is missing is the system
  *knowing* a line is non-food rather than leaning on a missing category, so the cook is not
  asked about the same paper towels every week.
- **Q2 — Count fruit and veg in pieces, not grams.** A receipt says 1000 g of apples; the cook
  eats apples one at a time. Store a per-product average piece weight (~125 g for an apple) and
  convert at confirm, so stock reads "8 apples". A rough estimate is enough.
- **Q3 — Remember the right unit per product, not per category.** A small yoghurt is a piece; a
  1 kg tub is a weight. The unit belongs to the product (and possibly to the pack size), and the
  system should learn it from how the cook actually logs and consumes it.
- **Q4 — Consumption options that fit the item and the stock on hand.** C2 ships ¼ ½ ¾ Done for
  measured units and −1 −2 −3 Done for pieces, with no idea what the item is. For 8 apples the
  common case is one apple: a large "eat 1" with smaller 2/3/… beside it. The options should be
  derived from the item, its unit and how much is left.
- **Q5 — Opened versus unopened should drive shelf life.** Already on this list as item 2
  (`opened_date` + `opened_shelf_life_days`); F5 is the same ask from the kitchen side and
  raises its priority. Matters most for the big packs.
- **Q6 — Shelf life per produce, not per category.** `default_shelf_life_days` is a category
  constant today, so bananas and carrots expire together. Needs per-product defaults, seeded
  with sensible values and correctable by hand.

##### Q1 as built (branch `feat/q1-non-food`), rulings of 2026-09-17
- [x] **The model's "household" answer is captured instead of discarded.** It is a *sentinel* in
  the `c` enum, not a thirteenth category - a category would be a legal pick on the review
  screen and would put towels *into* stock. `ExtractedLine.non_food` carries it.
- [x] **`non_food_name`** (migration `f3b8c1d4e207`) remembers printed names the cook has said
  are not food, keyed like `store_product_alias` - normalised printed name plus store chain -
  but in its own table, because an alias points at a product and a towel has none.
- [x] A line is marked non-food when **either** the model says household **or** the printed name
  is remembered. That second half is what makes it stick when the model wavers, and it is the
  half that was actually provable: with the gateway down the heuristic parser produced 49
  unflagged lines and the memory still flagged `KOMPOSTOINTIPUSSI PAPERI` and `SIENILIINA`.
- [x] Confirm gains `non_food_indexes`. **Only lines the cook leaves marked are remembered** - an
  ordinary skip teaches nothing, because not buying something is not the same as saying it is
  not food.
- [x] The review screen folds them into the footer: "2 household items · Compost bag, Cleaning
  cloth · Show". Expanding puts them back as ordinary rows, and giving one a category drops it
  from `non_food_indexes`, so the cook beats the model.
- [ ] **Not verified: the model actually answering `household`.** The llama-swap gateway at
  `192.168.0.94:9292` went down mid-verification and never came back, so every live run fell to
  the heuristic parser. The sentinel is covered by unit tests only. **Check the category count
  on the first real receipt after deploying** - the baseline is 40 of 49, and this contract has
  moved it before.

##### Q4 + Q5 as built (branch `feat/q4-q5-consume-and-opened`), rulings of 2026-09-17
- [x] **Q4.** `consumptionOptions` derives the buttons from the item. Pieces lead with a large
  `1` and offer only counts smaller than what is left, then `All n`; there are no disabled
  buttons to read past. Measured things keep quarter/half/three-quarters but are labelled with
  the amount (`½ · 500 dl`), and a fraction that would finish the item is dropped rather than
  shown three times over. `ConsumptionOptionKey` is open now, and the sheet renders the primary
  option full width.
- [x] **Q5.** The contract gains `os` (days it keeps once opened); it rides the same path as
  `pw`/`sl` onto `product_master.opened_shelf_life_days`, which existed as a column and was
  read by nothing. Opening an item now brings its expiry in to
  `opened_date + opened_shelf_life_days`, and **only ever inwards** - a jar opened the day
  before its printed date does not gain a fortnight.
- [x] **Loose produce is not a pack.** The guard is the *piece weight*, not the unit: a milk
  carton is stored as `1 pcs` too, so gating on `pcs` would have exempted every carton and jar.
  Taking one apple from a bowl of thirteen opens nothing. The model agrees - it returned no
  `os` for any of apple, banana, carrot, lime, mango, onion, pear or tomato.
- [x] `avg_piece_grams` is exposed through the product schemas at last; Q2 stored it but the
  API could neither read nor write it.
- [ ] Still not done: the product editor. Q2 deferred it, Q4 was meant to bring it, and this
  increment went to Q5 instead. A wrong piece weight still cannot be corrected except by
  deleting the product.

##### A production bug found while verifying this (2026-09-17)
**Every category came back null, 0 of 49**, with code byte-identical to `main`. The cause was
not this increment: the model answers `"Dairy"` for the id `dairy`, and `parse_completion`
compared case-sensitively, so every category was discarded and confirm could create nothing.
The strict `json_schema` enum is meant to prevent this and the gateway no longer enforces it -
the homelab's llama-swap config has grown a lot of new entries since 2026-09-16. Matching is
case-insensitive now, and 40 of 49 categories came back. **This would have broken the deployed
stack silently**, so it is worth deploying even on its own.

##### On the cost of the extraction contract
The earlier "+27 % for `pw` + `sl`" was one sample against another. Measured again on the same
49-line receipt with three estimate fields: **67.4 s**, against 76.5 s for two fields and 60.2 s
for none. Run-to-run variance swamps the difference, so treat the contract's cost as roughly
60-77 s per receipt and stop reading single runs as trends.

##### Q2 + Q3 + Q6 as built (branch `feat/q2-q3-q6-product-defaults`), rulings of 2026-09-17
The knowledge comes from the model at extraction time (operator ruling), not a seed list.

- [x] The contract gains two per-line fields: **`pw`** (grams per piece, null when counting
  pieces makes no sense) and **`sl`** (typical shelf life in days), with examples in the prompt
  beside the existing R2 naming rules. The heuristic parser leaves both `None`.
- [x] **One migration** (`e7a4c9d2b810`), one nullable column: `product_master.avg_piece_grams`.
  `default_unit` and `default_shelf_life_days` already existed — they were copied from the
  category at creation and then never revisited, which was the actual bug.
- [x] A new product keeps the model's estimates; **a later receipt fills in what is missing but
  never overwrites what is known**, so a correction survives the weekly shop. Knowing a piece
  weight makes the product's unit `pcs` whatever the receipt printed (Q3).
- [x] `quantity_for_product` in `generic_products.py` converts on write — it is the one seam
  both confirm and quick add pass through, and the only place holding the resolved product. The
  arithmetic (`grams_to_pieces`) lives in `units.py`.
- [x] The review row shows the conversion (`KG OMENA GOLDEN · 1.072 kg → 9 pcs`) with the
  quantity and unit still editable, so a wrong guess is a two-tap fix.
- [x] Measured on the 49-line S-kaupat receipt: **still 49 items**, piece weights on 7 lines,
  shelf lives on 39, 5 produce lines converted (13 apples, 12 tomatoes, 3 bananas, 3 onions).
  Per-product shelf lives now differ from their category (carrot 21 d vs the category's 5).
  **Cost: 76.5 s of model time against a 60.2 s baseline, +27 %** — still inside R4's 120 s bar,
  but it is a real price for the two fields.
- [ ] **Not done, and it bites:** nothing corrects a product's piece weight afterwards. Editing a
  review row fixes that purchase, not the product, so a bad estimate keeps being applied. The
  product editor is **H18** in the hardening track. Deleting the product is *not* an escape
  hatch: any product that has been on a receipt has an alias row and the delete is a 500
  (`pipeline-foundations.md`, Critical #1); H05 turns that into a 409 and H16 adds merge.
- [ ] Also seen: the model gives no piece weight to mango or pomegranate, so those stay in grams.
  Arguable either way; the prompt's examples are apple, banana, onion and tomato.

#### Operator friction log — the first real receipt through the rebuilt pipeline (2026-09-19)

Fifteen lines, S-market, read on the iPad. Four things came back, recorded as **Q7-Q10** in the
convention of Q1-Q6 above. Two were real defects, one turned out not to be a bug, and one is the
warning that was missing around it.

- **Q7 — The model declined to estimate shelf life for meat.** Salami, ham, chicken fillet and
  mince all fell back to the `meat` category's blanket 5 days: far too long for mince and far too
  short for salami. **This is Q6's unfinished half** - per-product shelf life shipped in #48 and
  overrides the category, so the mechanism was there and simply never fired for meat.
- **Q8 — Everything is counted in packs.** `SIKA-NAUTAJAUHELIHA 23%` entered stock as `1 pcs`
  rather than 400 g. **This is Q3's other direction** - #48 taught the system that a known piece
  weight makes a product counted; nothing made a known pack weight make it measured. Operator's
  framing, which is the requirement: *"the receipt does not explicitly state the weight, so that
  needs to be a property which the system learns by name and remembers."*
- **Q9 — A bad read is invisible.** `extraction_method` appeared in exactly one place, the review
  screen, and only when the value was `heuristic`. Not on the receipts list, gone after
  confirming, and silent on success - so "the model read it" and "nobody looked" were the same
  blank space.
- **Q10 — Not a bug: expiry is counted from the receipt.** Every item arrived expired because the
  receipt was from 9 June and `build_inventory_item` computes `purchase_date + shelf life` with
  `expiry_source: "calculated"`. That is correct and worth keeping. What was missing is any
  warning that a stale receipt will land a shelf of expired food.

**Operator decisions, 2026-09-19:** pack weights apply to weight-y products only (mince and pasta
become grams; apples and eggs stay countable); the meat fix is prompt work rather than new
categories, because per-product shelf life is the real lever; all four ship.

##### Q7 as built (PR #66) — the catalog block was silencing the estimates
- [x] **The plan's diagnosis was wrong and the measurement said so.** The prompt did not lack meat
  examples: with an empty catalog the model estimates meat perfectly well. The cause was the
  known-products clause - *"set pw, sl and os to null for it, the system already knows those"* -
  which the model applied to the **whole receipt** rather than to the listed products.
- [x] Removing the clause is better on both axes: shelf lives go from 4-12 of 49 back to 37-39,
  and extraction is ~20 % faster (≈88 s to ≈70 s). Numbers in `docs/vLLM_MANUAL_TEST.md`.
- [x] **No meat examples were added.** The fixture shows they are not needed, and an unmeasured
  change to a measured artefact is how this started.
- [ ] **Only helps new products.** `_fill_gaps` never overwrites a stored shelf life (Q2's "do not
  undo a correction every week"), so `Ground beef`, `Ham`, `Sausage` and `Chicken fillet` already
  at 5 days on the homelab are fixed by hand in the product editor (H18). **Whether a later,
  better estimate should correct a stored one is a real open question** - `Rye crispbread` sits at
  5 days while the model said 720 - and belongs in its own increment.

##### Q8 as built (PR #67) — a pack has a weight
- [x] **`product_master.pack_grams`** (migration `d1a7f4b62e93`, nullable) is the remembered
  property. `pieces_to_grams` mirrors `grams_to_pieces`; `quantity_for_product` now converts both
  ways, so one pack of mince is stored as 400 g and the review row shows `1 pcs → 400 g`.
- [x] **A piece weight wins.** `SIPULI 500G` is a 500 g bag and onions are still counted.
- [x] **The model was measured out of the design.** The plan's first source was a `pk` contract
  field with a ~90 s cost gate. It passed on time (70.9, 76.3 s) and failed on quality: answered
  on **1 line of 49**, and the fourth estimate per line dropped shelf lives from 39 to 26 and then
  4 - the same collapse Q7 had just repaired. Reverted; measurement in `docs/vLLM_MANUAL_TEST.md`.
- [x] Three sources instead: a `G`/`KG` size printed in the name (8 of the 49 fixture lines, free),
  the catalog once confirm has written one, and the cook in the product editor's *One pack* field.
  Mince prints no weight at all, so it costs one correction and is then right for every later
  receipt from any shop.
- [x] **Learning a pack weight does not re-unit a product that is already counted.** `_fill_gaps`
  fills what is unknown; changing the unit is the editor's job. Pinned by a test.
- [ ] **Standing rule this round confirms twice over:** measure a contract change on the 49-line
  fixture before keeping it, and count the *other* estimates too, not just the new field's. Both
  times a field was added on reasoning alone, the damage showed up elsewhere in the response.

##### Q9 + Q10 as built (PR #68) — a bad read is visible, and a stale receipt says so
- [x] `readMethod` in `lib/receipts.ts` turns `extraction_method` into one phrase, and **every**
  receipt now says which it was: on the receipts list row, on the review header, and on the
  confirmed screen, which is where you come back when the stock looks wrong. A read without the
  model is coloured as the warning it is.
- [x] Nothing on the backend changed: `ReceiptSummary` already carried `extraction_method`.
- [x] **Q10's warning is keyed on the receipt date, not on per-item expiry.** The client does not
  know a matched product's stored shelf life, only the model's guess for the line, so a per-item
  prediction would be wrong exactly when it mattered. Older than a fortnight says so.
- [x] `receiptAgeDays` compares calendar dates in UTC rather than subtracting wall-clock times,
  which loses a day across a spring clock change (23 days measure as 22.958 and floor to 22). In
  CI's UTC neither direction shows, which is why the test asserts both.

#### Operator friction log — Q7's fix was inert on the catalog it was written for (2026-09-19)

Recorded as **Q11**, continuing Q1-Q10. Not a new report from the iPad: it came out of measuring
the live catalog after Q7 shipped, and it is Q7's unfinished half the way Q7 was Q6's and Q8 was
Q3's other direction.

```
products                      50        meat, all six           5 d
carrying the category blanket 46        Rye crispbread          5 d
with a value of their own      4          (the model said 720, on a receipt
                                           still in the database)
```

- **Q11 — a product keeps whatever was known the first time it was ever seen.** `_fill_gaps`
  fills piece weight, opened shelf life and pack weight, and has **no shelf-life branch at all**;
  `shelf_life_days` is used once, in the constructor. So the model's 720 for `Rye crispbread` was
  handed over on a later receipt and thrown away without so much as a gap to fill. Three of the
  four stored receipts carry zero estimates - they were read before `pw`/`sl` existed - which is
  how 46 products were born with a category constant and stayed there.
- **The column could not do better.** `default_shelf_life_days` is NOT NULL, so creation has to
  invent a number and `5` cannot be told from `5 because the meat category says so`. Every other
  learned field says "I do not know" with NULL, which is exactly why every other learned field
  already improves over time.

**Operator decisions, 2026-09-19:** fix the catalog before running more of the acceptance week,
because a catalog that is 92 % blanket figures produces the same wrong expiry dates on every
remaining receipt; and repair the existing 46 by **asking the model about the catalog itself**
rather than seeding a table - still the model, which is what the 2026-09-17 ruling was protecting.

##### Q11 as built (PRs #70, #71)
- [x] **`product_master.shelf_life_source`** (migration `f2c91b45d8a7`, `category | model | cook`),
  following `inventory_item.expiry_source`. A `category` placeholder may be replaced by an
  estimate; the cook's own number never is. Four write paths set it, including
  `crud.update_product`'s blind `setattr` loop, which had no idea the editor's PATCH was the cook.
- [x] **One estimate does not replace another**, deliberately. That is the genuine version of Q2's
  *"do not undo a correction every week"*, and every named product is a `category` row.
- [x] **`POST /products/estimate`** asks about names rather than receipt lines, through a separate
  prompt in `services/catalog_estimates.py`. **46 of 46 answered on all four runs, 52-57 s for the
  whole catalog** - cheaper than one receipt read. Mince 2 days, chicken fillet 3, ham 10, sausage
  14, bacon 21, and `Rye crispbread` **720**, which is the number the model already gave it in June.
- [x] **A dry run is the default** and a plausibility band per category drops a confidently absurd
  answer. The answers do move between runs (31 of 46 identical, 15 different but all inside a
  sensible band), so the choice is shown before it is written - and applying freezes it as `model`,
  which a later refresh never reconsiders. One-time, not weekly churn.
- [x] **A products screen.** Until #71 `ProductEditSheet` was rendered from exactly one place, an
  inventory item's edit sheet, so a product not currently in stock could not be opened at all -
  **35 of the 50**. *"Fixed by hand in the product editor"*, written in `HANDOFF.md` and in Q7's
  section above, had not been true since H18 shipped. Each row says whether its shelf life is a
  guess, which is the one number on that screen a cook can act on.
- [ ] **Not fixed, and correct not to be:** the 13 already-expired items in stock do not heal.
  `build_inventory_item` freezes `expiry_date` at confirm, and the June mince is genuinely three
  months old - recomputing it would make the display lie about real food. Discard it. Recomputing
  **does** matter the day a cook corrects a shelf life an hour after confirming; bounded and safe
  when it comes (only `expiry_source='calculated'` rows still `sealed`), and it is its own
  increment.
- [ ] Still open from Q7, and now narrower: whether a **model** estimate should replace an earlier
  model estimate. No named product needs it.

##### The measurement rule, third time of asking
Re-running the **unchanged** 49-line fixture as a control, with `llm_extractor.py` byte-identical
to `main`, gave **18**, then **39**, then **39** shelf lives. Runs 2 and 3 match Q7's baseline; run
1 is the model having an off day. A one-run measurement showing 18 would have looked exactly like
a prompt regression. **A single run cannot tell a regression from noise in either direction** -
and this is the third time this month that has mattered.

#### Operator friction log — Q11 changed the catalog but not the food (2026-09-19)

Recorded as **Q12**, and like Q11 it came out of reading the code rather than from the iPad: Q11
shipped two ways to change a shelf life after the fact and **neither reached the stock**.
`build_inventory_item` works out `expiry_date` once, at confirm, and keeps no back-reference, so
the sequence `HANDOFF.md` itself recommends produced a contradiction:

```
confirm a receipt      mince expiry = purchase_date + 5 d   (the category placeholder)
run the estimate       product shelf life 5 -> 2 d
open the fridge        mince still says 5 d
```

- **Q12 — a correction has to reach the food.** Unpinned in both directions when it was found: no
  test would have caught the fix and none blocked it. The same gap existed a second time in
  `product_merge`, which re-points stock at a product with a different shelf life without
  re-dating it, and nobody had noticed that one either.

**Operator decisions, 2026-09-19:** make expiry keep up; and settle **DEC-10** — freezing an item
resets its clock rather than leaving the cook to type a date.

##### Q12 as built (PRs #73, #74)
- [x] **`services/expiry_recompute.py`** holds the decision and the write. The guards already
  existed and needed no invention: `manual` is the cook's date, `scanned` is a barcode's, `empty`
  and `discarded` are gone from the kitchen, and a NULL `purchase_date` has nothing to count from.
  Only `calculated` moves — the same shape as Q11's `shelf_life_source == 'cook'`.
- [x] **The case that would have been a bug:** an *opened* item. Q5's invariant is that opening may
  only ever shorten, so the recompute caps at the opened clock and copies that function's
  exemption for loose produce, where taking one apple from a bowl never opened anything. Without
  the cap, lengthening a product's shelf life would have handed an opened tub back the fortnight
  that opening it took away.
- [x] Three call sites — the product PATCH, the catalog refresh (inside its transaction, so a
  refresh stays all-or-nothing), and `product_merge`. **Both product endpoints now broadcast**,
  which `CLAUDE.md` required and neither did.
- [x] `purchase_date + default_shelf_life_days` had been written out twice, in `generic_products`
  and again in `scanner_service` with its own `or 365`. It is `sealed_expiry()` now, and folding
  the second copy in took the **mypy baseline down** rather than up — the first time it has moved
  in that direction.
- [x] **DEC-10 settled: freezing resets the clock.** `category.frozen_shelf_life_days` (migration
  `b7e3d5c19f02`), seeded per category, and a fourth `expiry_source` — `frozen` — which is what
  makes the two halves compose: a frozen date is no longer `calculated`, so the recompute skips it
  instead of thawing the clock the next time the catalog learns anything.
- [x] A category with no frozen figure does nothing at all. Pantry goods, drinks, condiments and
  snacks get NULL: nothing useful happens to a frozen bottle of squash, and inventing a number for
  it would be worse than saying nothing.
- [ ] **Taking it back out is deliberately not automatic.** Nothing records when it went in, and
  thawed food keeps for a day or two whatever it was. The edit sheet says so, and typing a date
  marks it `manual`, which protects it from everything. Revisit if it annoys during the week.
- [ ] **Not fixed and named:** the recompute is itself the multi-row read-modify-write **H23**
  describes. Locking its own query bounds the new writer, but `consume_inventory_item` still reads,
  computes and writes with no lock, so two taps on Consume can still lose an update.

##### One test asserted the behaviour DEC-10 reverses
`test_location_change_keeps_expiry_source` moved an item to the **freezer** and asserted the
expiry source stayed `calculated`. The Q12 plan had named it as a guard that *"must keep passing
untouched"*; it was the one test whose scenario the decision was about, and CI caught it - 1
failed of 916. Its intent survives (moving something does not rewrite how its date was arrived
at), so it moves to the pantry, and the freezer keeps its own tests, including that every other
location still changes nothing.

##### The frozen figures are seeded, not estimated
Unlike Q11's shelf lives, no model was asked. They are conservative household numbers about
*quality* rather than food-safety limits, because quality is what a cook actually notices. Twelve
numbers are twelve chances to be wrong, and the escape hatch is the same as everywhere else:
editing the date by hand marks it `manual` and no recompute touches it again.




##### Wave H2 begun: H23 and H24 as built (PRs #75, #76), 2026-09-20
Taken out of order on the operator's call, and before the rest of H2, for two reasons: H23 is a
silent data-loss bug in the most-used action, and both are hard prerequisites for the agent track
(`docs/agent_TODO.md`) that need no operator decision. The third, H31, still waits on DEC-5.

- [x] **H23 — one status machine, and nobody loses a consume.** `consume_inventory_item` was
  read-modify-write with no lock: two taps both read 4, both passed the budget check, both wrote
  3, and one helping vanished while both `consumption_log` rows landed. Both writers take a row
  lock now, **inside the CRUD functions** rather than the endpoints, because consume has two
  callers - the API and the scanner.
- [x] The rules became a table in `services/item_status.py`. They had been spread through
  `apply_quantity_status`, reachable two ways, and an explicit `status` in a PATCH suppressed them
  entirely - which is how `discarded` could become `sealed`. Three defects fell out of writing the
  edges down: discard now freezes the item (409), a correction above full stops reading `partial`,
  and create refuses `current > initial` or an expiry before the purchase date.
- [x] **`restore` had to ship with the freezing.** *"Mark as gone"* is already irreversible from
  the iPad - inactive items are filtered and no screen passes `include_inactive` - so today a
  mis-tap is recoverable only *through the bug being fixed*. The edge exists; **no screen calls
  it**, and that is the next frontend increment rather than something smuggled in.
- [x] Consume gained the bounds its schema never had: quantised to the two decimals the column
  stores and refused when it rounds to nothing, plus an optional `unit` that converts within a
  kind of measure and is refused across one. Subtracting 200 g from a count of twelve apples is
  the mistake an agent makes first.
- [x] **`contracts/status-transitions.json`** is the single copy of the rule. The iPad predicts
  the status optimistically in `lib/consumption.ts`, so it was written twice; both test suites
  read the file now, and changing either implementation without changing it fails one of them.
- [x] **The concurrency tests H42 asks for exist** (`tests/integration/test_concurrent_writes.py`)
  and the repo had none - the two older "race" tests simulate an ordering in one session. These
  bypass the shared rolled-back session deliberately, because contention needs two connections.
- [x] **H24 — closed vocabularies.** `InventoryStatus`, `ExpirySource`, `StorageLocation`,
  `ShoppingPriority`, `ShoppingSource`, `ConsumptionAction`, `ShelfLifeSource` and `NameSource`
  are `StrEnum`s now, following `ReceiptStatus`, which was the only one already done that way.
  The create path used to take any string where PATCH answered 422 for the same value.
- [x] **Four spellings of "location" became one.** A `Literal` in `schemas/inventory_item`, a
  second in `schemas/receipt` (twice), a third as `Location` in `services/storage`, and a free
  `str` on create. Two dead constants - `NAME_SOURCES` and `SHELF_LIFE_SOURCES`, the latter added
  in Q11 - declared a vocabulary and were imported by nothing; both are real enums now.
- [x] The hand-rolled `if x not in [...]` checks in `endpoints/shopping.py` are gone: that was a
  third way of spelling a vocabulary beside `Literal` and `StrEnum`.
- [x] **`scripts.check_vocabularies` in CI.** `frontend/types/` mirrors `backend/app/schemas/` by
  hand and nothing checked it - four fields in one month (`pack_grams`, `shelf_life_source`,
  `items_redated`, `frozen`) crossed only because an unrelated fixture stopped compiling. It
  compares members only: `Vocabulary<T>` exists so the iPad can render a value it has never heard
  of (H04), and shapes are allowed to drift where vocabularies are not.
- [ ] **No database `CHECK` constraints**, deliberately. A CHECK fails against rows that already
  violate it, and these columns took free strings for the project's whole life - so it would have
  to land after the wipe, not before. The Python layer is what H24's row actually asks for.
- [ ] **Still open:** H31 (DEC-5) is the last agent-track prerequisite. H46 would give the
  consumption log a read path - `consumed_at` is written by nothing, `ADJUST` is declared and
  never used, and nothing reads the log back at all.

##### The mypy baseline moved the right way twice more
153 → 150 with H23 (the transition table replaced hand-rolled `Any` juggling), and H24 held it
there while turning four `Literal`s into shared enums - which surfaced two real mismatches rather
than hiding them: `schemas/receipt` was passing a `StorageLocation` into a `Literal`, and
`crud/inventory_item` was passing bare strings where `ConsumptionAction` is now expected.

##### The stock screen, and the undo H23 owed (PRs #77, #78), 2026-09-20
Two things from the daily-loop audit done while planning H23/H24, one of which **H23 caused**.

- [x] **A mis-tap on *Mark as gone* is no longer final (#77).** Freezing `discarded` was right and
  removed the only way back: inactive items are filtered from every list, no screen passes
  `include_inactive`, and the previous escape - consuming a discarded item until it resurrected -
  was the bug H23 fixed. The toast now carries **Undo** for eight seconds.
- [x] **The 2026-09-13 ruling is revisited rather than ignored.** MVP-C2 said *"No Undo (ruling):
  the backend has no clean reversal."* That was true; H23's `restore` is the clean reversal, for
  discard only. **Consume still has none** and stays out - it needs the endpoint post-MVP item 12
  describes.
- [x] The toast's `action` option has existed unused since C1, with `e.g. "Undo"` in its own
  comment. Nothing in the app had ever passed one.
- [x] **The undo cannot use the sheet's mutation.** `ItemEditSheet` closes itself on success, so
  by the time the toast is tapped the component and its observer are gone;
  `useRestoreInventoryItem` is a plain async function over the query client and the API module,
  which outlive it. The integration test marks gone, waits for the sheet to close, *then* taps
  Undo - the sequence that would catch the alternative.
- [x] **"Put it back" in the sheet.** `ItemEditSheet` already rendered a one-column footer for a
  gone item; that slot is where Restore belongs. Reachable once something lists inactive items.
- [x] **Expired items stopped pinning themselves to the top forever (#78).** `buildStockView`
  pinned everything at `daysUntilExpiry <= 3` with **no lower bound**, so June's mince sat above
  tomorrow's milk indefinitely - 13 of 15 items on the homelab. `expired` is its own section now,
  in red, above *Expiring soon*.
- [x] **Expiry dates gained a past tense.** Every past date used to read the single word
  `Expired`, so yesterday's yoghurt and last June's mince were indistinguishable. *"Yesterday"*,
  *"5 days ago"*, *"3 weeks ago"* - mirroring the future ladder the function already had.
- [x] **`POST /api/inventory/discard` and `/restore`** take a list of ids and answer counters, the
  shape `receipts/{id}/confirm` and `products/estimate` use. One transaction: clearing thirteen
  items through `PATCH` was thirteen round trips, thirteen transactions and thirteen broadcasts,
  and a failure half way left no way to tell. **Both broadcast per item** - unlike
  `DELETE /shopping/purchased/all`, the only other bulk route, which broadcasts nothing at all.
- [x] **Clearing records the food as thrown away** (operator ruling, 2026-09-20) and the confirm
  says so: the eaten-versus-wasted distinction is the number the app exists to reduce, and
  clearing as `empty` would hide exactly the waste the cook is trying to see. An item already in
  the bin is `refused`, not logged twice.
- [x] **The clear's undo is the restore endpoint**, passing back the ids it reported - which is
  why #77 shipped first: the destructive action arrived with the undo already in the app.
- [x] `GET /api/inventory`'s `status` and `location` query params are closed vocabularies now.
  H24 closed the request bodies and left the query string open, so `?status=banana` answered
  `200 []` - "no such items" rather than "no such status". The screen listing thrown-away things
  filters on exactly that.
- [x] **Something lists inactive items now** - the Gone screen, 2026-09-22. The question this
  was parked on got its answer: 30 days by default, with 7-day and All filters.
- [x] **The waste log is read back** - H46 gave it an endpoint, the Gone screen shows it.

##### H46: a consumption history that can be read back, 2026-09-22
The log was written and never read, and it could not have been: corrections and restores left
no row, `adjust` was declared and never used, and clearing an item that was already empty
logged a discard of 0 that `ConsumptionLogResponse` (`gt=0`) would have refused to serialise.

- [x] **One row per quantity event, readable on its own.** `ConsumptionAction` is
  `use_partial | use_full | discard | restore | correct`, following `ItemEvent`; `adjust` is
  gone. Every row carries `quantity_after` beside the amount it moved, so a correction upward
  can be told from one downward and a run of rows replays the item.
- [x] **Corrections and restores are logged**, bulk ones included. A correction is logged only
  when the number moved - a new date or shelf is not part of the quantity's history - and a
  PATCH that discards or restores *and* names an amount logs one row, as the discard or restore.
- [x] **An event that moved nothing writes nothing**, enforced in `add_consumption_log`:
  finishing an item and then clearing it is not waste.
- [x] **`consumed_at` is written**: stamped when an item goes empty or in the bin, kept when an
  empty item is then binned, cleared by a restore or by a correction that finds some left.
- [x] **`GET /api/consumption-log`**, shaped like the receipts list: `limit`/`offset`, newest
  first with `id` as the tie-break, filters `action` (repeatable), `product_master_id`,
  `inventory_item_id`, `since` (inclusive) and `until` (exclusive). Rows carry `product_name`
  and `unit`. Read-only, so nothing to broadcast.
- [x] **`quantity_consumed` kept its name** although restore and correct move food the other
  way: renaming it would have meant rewriting `a4f8c2d91e37_canonical_units`, whose test runs
  the historical migration against today's schema.
- [x] **The migration backfills honestly.** `use_full` and `discard` rows get 0; `use_partial`
  gets the item's current quantity plus everything consumed since - exact unless it was ever
  corrected by hand, which was not logged and cannot be recovered. Zero-quantity discards are
  deleted. Moot after the fresh-database redeploy, but `upgrade head` has to work on the homelab
  until then.
- [x] **Dead fields dropped** (operator, 2026-09-22): `consumption_context` and
  `category.meal_contexts`. See post-MVP item 8 for how they come back.
- [x] Frontend: `types/consumption.ts` (checked by `check_vocabularies`), `lib/api/consumptionLog`
  and `useConsumptionLog`; every inventory mutation that moves a quantity invalidates it. The
  API client repeats a key for an array param, and stopped sending a bare `?` when every param
  is undefined. **No screen**: the waste view, and whether it is also where "Put it back" lives,
  is the next decision - it runs into the question the operator set aside above, how long
  something stays visible after it is binned. `consumed_at` is the column that question needs.
- [x] mypy **150 → 149**: the untyped `ARRAY` column went with `meal_contexts`.

##### One-tap consume and one general undo (operator trial), 2026-09-22
The operator trialled the stock screen after H46 and found consuming too cumbersome: Consume
opened a sheet, and the sheet asked how much. *"Consuming shall work single click. Otherwise it
is too hard and users will [not] keep the system up to date."* The sheet may stay as an option
for an arbitrary amount; the usual amount must be one tap.

- [x] **The card consumes.** A big step button - one piece, or a quarter of a measured pack,
  labelled with the amount (`−¼ · 2.5 dl`) - meant to be pressed again for a second helping; a
  smaller **All n** / **Done** beside it; and **…** for the sheet with every other amount. When
  a step would take everything anyway, finishing *is* the big button (`cardActions` in
  `lib/consumption.ts`, derived from the same Q4 options as the sheet).
- [x] **No success toast on a card tap.** The bar moves at once, and the header's Undo names
  what just happened. Failed taps still toast, every one of them - `mutateAsync`, because
  per-call callbacks on `mutate` only fire for the last of a quick run.
- [x] **Edit moved behind "…"**, as **Edit item** at the foot of the sheet.
- [x] **One general undo in the header** (operator: *"one general undo, not toast specific"*).
  It always says what it would reverse (`↶ Undo  −1 pcs · Apples`), reverses the most recent
  change to stock whichever item and whoever made it, and pressing again steps further back.
  It reaches consume, finish, mark as gone, a cleared shelf (as one step), a restore and a
  quantity correction - everything H46 logs. Adding an item and moving it between shelves are
  not logged, so they are not steps.
- [x] **Built on H46's log.** Each row now keeps `previous` - the item's quantities, status,
  dates, location and `consumed_at` just before the event - and a `batch_id` shared by the rows
  of one action. Undo puts `previous` back and **deletes** the rows: an undone helping was never
  eaten, and a waste total must not count it. Opening a pack shortens its expiry (Q5), and undo
  puts the old date back too.
- [x] **Safe on a shared kitchen.** `POST /api/inventory/undo` takes the `batch_id` the preview
  showed; if the Telegram bot or another screen changed stock in between, it answers 409 and
  the header shows the newer thing instead of undoing it. The batch is re-read under row locks,
  so two undos cannot both land. A discard's row says 0 left while the item keeps its frozen
  quantity (H23), and the "has it moved since" check knows that.
- [x] Rows from before this change have no `previous` and stop the walk back rather than being
  skipped - undoing something older underneath them would be wrong. Moot after the wipe.
- [x] **The toast Undos are gone** - Mark as gone (#77) and the cleared shelf (#78) - along with
  `useRestoreInventoryItem`, which only they used. "Put it back" in the sheet stays.
- [ ] **Not undoable:** adding stock (quick add, receipt confirm), deleting an item, and date
  or shelf edits made without a quantity change.

##### The Gone screen: waste you can see, and kept, 2026-09-22
Waste had been recorded on every discard since MVP-S1 and read by nothing; the number the app
exists to reduce was invisible, and `restore` still had no screen. The question this was parked
on - how long something stays visible after you bin it - was answered: **30 days by default,
with 7-day and All filters, and the history kept for good because metrics will be built on it.**

- [x] **`/gone`**, a fifth destination in the rail. One list, newest first, grouped by day
  (Today / Yesterday / the date): what was thrown away and what was finished, each with its
  amount. Part-used helpings, corrections and restores are history, not "gone", and stay off it.
- [x] **A summary header** over the same window - `GET /api/consumption-log/summary` returns
  events and totals **per unit**, because grams and pieces do not add up. One `GROUP BY`, so a
  month costs one request rather than paging the month into the browser. This is the seam the
  later metrics work (post-MVP 8) reads.
- [x] **"Put it back"** on any row whose item is still in the bin - the first screen from which
  H23's `restore` is reachable without catching the Undo in time. Rows carry `item_status` so
  the button appears on exactly those.
- [x] **The record outlives the item** (operator ruling). `consumption_log.inventory_item_id`
  was `ON DELETE CASCADE`: deleting a mistyped item took its waste with it, and every metric
  would have been quietly short. It is `SET NULL` now, and the row carries its own `unit`,
  because `250` means nothing once the item it pointed at is gone. Migration `a3f7b21c6d40`
  backfills the unit from the item. H22 owns the FK rules in general; this one is settled here.
- [x] The delete confirm says what is true now: it removes the item, and what it wasted stays.
- [x] **Undo steps over a batch whose item was deleted** rather than refusing forever. Safe in a
  way skipping a `previous IS NULL` row is not: nothing can happen to an item that does not
  exist, so there is no order to get wrong.
- [ ] **Not shown yet:** a waste rate or a trend. The summary endpoint is the shape those need;
  the operator asked for the data to be kept first.

##### H45: the display says when it is out of touch, 2026-09-23
An unattended wall display had no way to admit anything was wrong. A failed poll **replaced the
whole list** with a red line, so one dropped request blanked the fridge; a poll that failed
quietly left month-old stock looking exactly like this morning's; and a failed tap left a toast
that was gone in five seconds, on a screen nobody was necessarily watching. The one-tap round
made the last one worse: a card tap raises no success toast by design, so a failure that is
missed leaves no trace at all.

- [x] **One banner above every screen** (`components/layout/StatusBanner.tsx`, mounted in
  `AppShell`), silent unless something is wrong - a banner that is always there is one nobody
  reads. Three states in priority order: **actions that failed** (with Retry and Dismiss per
  action), **not reaching the kitchen server** (with what is on screen dated, and Try again),
  and **last updated N minutes ago** once nothing has landed for 90 s.
- [x] **`useBackendStatus`** derives it all from the queries the open page already runs - no
  polling of its own and nothing to keep in sync. A 404 is not "unreachable": only a network
  failure, a 5xx or `onlineManager` being offline is, because a banner that cries wolf is
  ignored.
- [x] **`useFailedActions`** reads the mutation cache rather than each call site, which would
  have been forgotten at the next one. Retry re-runs the same mutation with the same variables
  (`mutation.execute`, what `Mutation.continue()` does for a paused one); the row clears itself
  when it lands. Each inventory mutation carries `meta: { label }` - that is what the banner
  calls it.
- [x] **The list stops blanking itself.** `InventoryList` shows its error only when there is no
  stock to show; with cached stock it keeps rendering and lets the banner carry the staleness.
- [x] **Sheet focus lands on the action the sheet is named after** (`[data-primary]`), and on
  the *safe* control in a destructive confirm, so Enter never throws food away. A disabled
  primary - Save before anything changed - falls back rather than leaving focus on the body.
- [x] **The empty-stock copy names the real ways in**: + Add, a receipt to the Telegram bot, or
  the Scan screen. It used to say "Scan a product", naming a barcode scanner with no screen
  behind it and a backend router being quarantined under H41/DEC-7.
- [x] **The row's "toasts stay for the happy path" is no longer true** and the row is wrong
  rather than unfinished: since the one-tap round a card consume has no success toast, and the
  quantity bar plus the header's Undo are the confirmation. Toasts now carry errors and the
  results of deliberate, watched actions (Save, Delete, Put it back).
- [ ] **Not covered (H45):** the receipt worker and the LLM gateway have no health of their own here.
  `ReceiptsBanner` still speaks for the pipeline, and H34's timeouts are what would make
  "gateway unreachable" a state worth showing separately.


##### H25: a sheet shows the truth while it is open, 2026-09-23
The edit sheet seeded its inputs at mount and diffed them against the **live** item, which
`app/page.tsx` deliberately re-reads from the cache. Nothing kept the two in step, so a poll, a
tap on a card or another device made two things happen: **Save armed itself with no keystroke**,
and one press wrote the mounted snapshot back over the server's newer value. Editing an expiry
while somebody consumed 250 dl sent the old quantity too - putting the helping back as a
*correction*, which H46's history then recorded as one. One-tap consume made it easy to reach.

- [x] **`useFieldEdit`** (`hooks/useFieldEdit.ts`): an untouched field **follows** the record, a
  touched field keeps what the cook typed, and only touched-and-different fields are sent.
- [x] **A touched field that also moved says so** (operator ruling): *"Quantity changed to 2
  while this was open"*, with **Keep mine** and **Use 2**. Only a field the cook edited can
  raise one - anything else follows the server, which is what they would want and never notice.
- [x] **`ProductEditSheet` got the same treatment.** Its comment already claimed it ("Send only
  what changed, so two cooks editing different fields do not fight") and its shape was identical.
- [x] `ItemEditForm` is keyed by item id, so a sheet that ever swapped items in place would
  start clean rather than inherit the last one's edits.
- [x] **Quick add stops asserting what it cannot know.** A typed name is resolved server-side by
  normalised name or learned synonym, so "Milk" typed by hand used to land as `pcs` on the real
  `dl` Milk. `unit` is optional on `QuickAddRequest` now, and unit and location are sent only
  when the cook chose them; the server falls back to the resolved product's own (and to the
  category for a genuinely new product, which is what the sheet was guessing anyway).
- [x] **"Create new" waits for the search to answer for the word on screen.** It rendered on
  "text, and no exact match in the loaded rows", which is true during the 250 ms debounce and
  while `keepPreviousData` holds the last term's rows - exactly the window in which tapping it
  makes the duplicate the check exists to prevent. `useProductSearch` gained `settled`.
- [x] **The consume mirror predicts the opened clock** (Q5, operator ruling). `InventoryItem`
  now carries the product's `opened_shelf_life_days` and `avg_piece_grams`, so `applyConsume`
  mirrors `_start_opened_clock`: forward only, and loose produce exempt. The card used to keep
  the old badge until the refetch landed and then jump, sometimes green to red and out of its
  shelf into *Expiring soon*.
- [ ] **Still live-vs-snapshot elsewhere:** the receipt review rows. They are rebuilt from the
  receipt on every refetch, but nothing there is editable while a request is in flight, so no
  cook has lost work to it yet.

#### Operator friction log — matching, categories and shelf lives after four receipts (2026-09-24)

Reported from the iPad after the redeploy of #84, with the homelab catalog at 65 products and
four confirmed receipts. Three issues; the code says why each happens.

**1. Category and product matching.** Reported pairs: ketchup → taco sauce, melon → mango,
päärynämehu → orange juice, taco shells → taco sauce, plus Finnish terms read wrongly. All four
pairs come out of the selection step in `product_resolution.py`, and two defects make them stick.

- **Q13 — a model guess becomes a permanent key.** On confirm, `learn_names` records the line's
  generic name as a `product_name` row for whatever product was kept, including a product the
  model *selected* and the cook did not notice. Once "ketchup" is a name for Taco sauce, tier 4
  resolves every later ketchup line to Taco sauce as `verified = True`: no model call, no
  "auto" chip, and the first claim wins for ever. Nothing in the API or the editor shows a
  learned name, and only a merge removes one. H14 stopped the *alias* being marked verified for
  a guess; the *name* path kept the hole.
- **Q14 — the shortlist is blind.** When trigram finds nothing, `TrigramRetriever` fills the
  five slots with the category's products ordered by name, so a fruits line is offered Apple,
  Banana, Grape, Kiwi, Lime and never Melon or Mango; trigram also rates "taco shells" close
  to "taco sauce". The selection prompt asks a small local model to pick or say null with no
  example of null. Extraction adds its own share: TUMMA RYPÄLE became Raisin, TIKKUPERUNAT
  became Potato, MONIVITAMIINI (a juice) became Multivitamin. Alias learning heals those per
  printed name once the cook corrects them, but only if the cook notices.

**2. No category for ready meals.** The one on the homelab ("Ready meal: fish soup") sits in
`frozen`. Categories are seed-only (DEC-9), the migrate job reseeds on every deploy, the
frontend hardcodes no category ids, and the extraction prompt lists categories from the
database, so a new row is a small change in four backend places.

**3. Shelf lives.** Not untagged: unrun.

- **Q15 — placeholders nobody ever replaced.** 54 of 65 products carry `shelf_life_source =
  category` and 60 have no opened shelf life. The *Estimate the guesses* action on the products
  page (Q11) is a dry run plus apply that touches only placeholders, inside per-category
  plausibility bands, and re-dates stock (Q12). It has not been applied on the homelab. The
  placeholders themselves are poor for common cases: carrot and potato at 5 days, tea at 30,
  tortilla at 5, egg at 7. Provenance is shown on the products page as "estimated" / guess.
  "Inconsistent formats" could not be reproduced from the API (whole days, three source values);
  a screenshot would pin it down.

Increments: wave H5 above (H51-H58). Order: H56 (operator, no code), H51, H52, H55, H53, H54,
H57, H58.

**Operator rulings, 2026-09-24 (planning H51):** a kept selection is *learned*, as the
model's word, rather than not learned - it pre-fills as "auto" and the cook's next correction
moves it; the product itself must stay re-configurable by the cook (category, shelf life,
frozen life, matching names), which is H52 as widened above; frozen life lives per product
with the category as fallback.

##### H57 as built — placeholders that are not wrong
- [x] Operator ruling 2026-09-25: err slightly short for perishables, stop being absurd for
  the rest. Seed placeholders: produce 5 → 7, dairy 7 → 10, beverages 30 → 180, snacks
  60 → 90; everything else unchanged (bread stays 5 - tortilla is an outlier the estimate
  fixes per product).
- [x] Data migration `e8b4f1c62a90` moves a deployed category only while it still holds the
  old seed value; a number the operator set is left alone, and the downgrade puts back only
  what it moved. Products keep their own numbers: replacing a product's placeholder is H56.
- [x] Invariants: the migration's table and the seed agree, and every seed default lies in
  its own category's estimate band.
- Tests that pinned produce's old `5` as "the category's figure" now read it from the seed.

##### H53 as built — a shortlist that contains the answer
- [x] `TrigramRetriever` ranks the whole catalog on one score: a whole word in common, then
  the better of `similarity` and `word_similarity` (both ways), then the line's category as a
  tiebreak. The alphabetical category fill is gone; a product with no `product_name` row is
  ranked by its canonical name. A shared word is always offered unless more than five
  products share it.
- [x] The selection prompt says a shared word is not sameness and that null is a good answer,
  with a worked example of each outcome (deliberately not the reported pairs).
- [x] `tests/fixtures/resolution/reported_pairs.json`: ketchup (with and without Ketchup in the
  catalog), HUNAJAMELONI / Honeydew, PÄÄRYNÄMEHU / Pear juice, taco shells (with and without).
  Deterministic: every case's product is shortlisted (melon failed before this). Model:
  `tests/services/test_live_selection.py`, `requires_vllm`.
- [ ] **The live selection test has not been run**: the gateway (`192.168.0.94:9292`, `c2.muse-glimmer`; the `.247:9003` address was stale) was not
  reachable from the dev container. Reachable again 2026-09-25; round 2026-09-25-3 lane A3 runs it. Run `pytest tests/services/test_live_selection.py -m
  requires_vllm -v` on the homelab; the null cases (ketchup-new, pear-juice, taco-shells-new)
  are the ones the prompt change is for. H54 measures extraction on the same gateway.

##### H58 as built — a shelf-life audit view
- [x] Products page: a "By category" / "Audit shelf lives" switch. The audit lists every
  product by provenance (category guess, then model estimate, then the cook's number),
  flagged rows first within each, and taps through to the editor.
- [x] A number within a tenth of its category's plausible band from either end is flagged
  "near the shortest / longest for <category> (<low>-<high> days)", one outside the band
  "outside the usual range". Placeholders are not flagged: they are already marked a guess,
  and perishable ones sit near the short end on purpose (H57).
- [x] The bands are the ones the catalog estimate enforces, moved to
  `app/services/shelf_life_bands.py` and sent on every category as `shelf_life_min_days` /
  `shelf_life_max_days` (computed, no migration).

##### H55 as built — a category for ready meals
- [x] Seed row `ready_meals` ("Ready Meals" 🍲, fridge, 4 days, frozen 90, sort 75, between
  bread and frozen). `seed_categories` inserts it on an existing database, so the migrate
  job's reseed ships it on the next deploy; the extraction prompt lists categories from the
  database and offers it at once.
- [x] `CATEGORY_STORAGE` (refrigerator), `PLAUSIBLE_DAYS` (1-21), and the OFF mapping on
  whole words (meal(s), soup(s), prepared dish(es), ready-made) ahead of the ingredient
  checks; "Frozen ready meals" stays `frozen`, oatmeal and cornmeal stay `pantry`.
- [x] New invariant test: every seeded category has its own plausibility band.
- [ ] **Operator, after deploy:** move "Ready meal: fish soup" from `frozen` to Ready Meals
  in the product editor (needs H52, PR #86).
- Found in passing, not fixed here: `tests/services/test_storage.py` cannot be collected on
  its own (`app.services.storage` → `app.schemas` → `app.schemas.category` →
  `app.services.storage`); the full suite passes only because another module imports
  first. `test-one-backend tests/services/test_storage.py` fails on `main` too.

##### Q13 as built (H51)
- [x] `known_names` returns the row's source; tier 4 is `verified = source != "model"`.
- [x] `learn_names` calls the generic name the cook's only when the cook changed the product
  or typed the name; keeping an alias, a name hit or a selection learns it as `model`.
- [x] `learn_product_name` re-points a `model` row to a `cook` or `canonical` claim (and
  upgrades a product's own `model` row to `cook` in place); `cook` and `canonical` claims
  still win first.
- [x] `product_for_name(trust_model=False)` for a typed name with no product id, so "New
  product: Ketchup" creates Ketchup instead of resolving to what a model guessed for the word.
- [x] No frontend change: `ProvenanceChip` keys on `verified`, so a model synonym already
  reads "auto".
- [x] Quick add still resolves a typed name through a model synonym; H52 gives the cook the
  remove control (the synonym is listed as "auto" in the product editor and removable there).

##### H52 as built — the product is re-configurable
- [x] **Category** in the product editor (`ChoiceGroup` over `useCategories`). A category
  change carries `storage_type` with it (for stock added later; what is in the kitchen stays
  where it is) and, when the shelf life is still a `category` placeholder, the new category's
  default, re-dating `calculated` stock as a shelf-life correction does (Q12). A shelf life
  the cook typed or the model estimated is about the food and stays.
- [x] **Frozen life per product**, nullable `product_master.frozen_shelf_life_days`
  (migration `c2d9e4a17b35`). `_start_frozen_clock` takes the product's figure, then the
  category's, then leaves the date alone; the editor shows the category's as the placeholder
  and a blank field hands it back. A product can freeze where its category has no figure.
- [x] **Matching names**: `GET /api/products/{id}/names` (learned names and printed receipt
  names with their source), `DELETE …/names/{name_id}` (409 for the canonical row),
  `DELETE …/aliases/{alias_id}`; listed in the editor with "yours" / "auto" chips and a
  two-tap remove. `NameSource` joins the H24 vocabulary check.
- [x] **Rename keeps `product_name` true.** Found while building this: a rename used to leave
  the old canonical row canonical (so unremovable) and give the new name no row. Now the old
  row becomes `cook` and the new name is learned as canonical; renaming back restores it.
- [x] Product PATCH and both DELETEs broadcast `product_update` (nothing listens yet).
- [ ] **Stock already in the freezer is not re-dated** when the frozen life changes: nothing
  records when an item went in. A `frozen_date` on the item would allow it.

#### Operator friction log — the stock screen should look like a fridge (2026-09-24)

Four asks from the operator, condensed:

1. **Scrap amounts.** Track existence only, with a consumed toggle per item instead of counts.
2. **Staleness by colour on the item tiles**, no numbers: red = going stale, orange = a couple
   of days, green = close to a week, blue = more, a neutral colour = consumed.
3. **A main view shaped like a fridge**, with areas for categories (meat, veggies, fruits,
   pantry, freezer, …), a separate section for what is going stale, meal sections (breakfast,
   lunch, dinner, snack) and recipes integrated.
4. **An area tap opens a grid** of small rounded tiles for its ingredients: no numbers,
   staleness by colour, optional images.

- **Q16 — amounts cost more attention than they save.** The stock card shows a quantity bar,
  "350 / 500 g" and ¼ ½ ¾ / −1 buttons; the question in the kitchen is only "is it there, and
  is it going off". Today's colours come from `getExpiryUrgency` (`lib/dates.ts`: expired, today,
  tomorrow, ≤ 3 days, fresh; red, orange, yellow, green), with no blue tier and no consumed
  tier, and the stock is grouped by location, never by category.

**Operator rulings, 2026-09-24 (planning wave V):**
- Amounts go from the **UI only**. `initial_quantity`, `current_quantity` and `unit` stay in the
  backend, so receipt confirm, the status machine, the H46 history and undo are unchanged, and
  consumption learning (post-MVP 8) is not foreclosed. The tiers are a frontend vocabulary
  (`lib/staleness.ts`), not an API field.
- "Toasts" in the ask means the **item tiles**, not the pop-up `Toast`.
- **Meal sections and recipes are deferred** (post-MVP 14 and 15; recipes belong to the agent track).
- Images start as the **category emoji** (`category_icon` is on every item already); a real
  image field is post-MVP 16.

Increments: wave V above (V1-V4). Amends MVP acceptance items 1 and 2 (note under the list).

##### Wave V as built
Three PRs, merged in order on 2026-09-25 (#92, #93, #94). The split moved from the plan: the
area grid had to come with the
fridge view, or a fresh item (a dot, not a tile) would have had no way to its sheet.
- [x] **PR 1 (#92) - tiles, the fridge, the area grid (V1, V3, V4's grid).** `lib/staleness.ts`
  (stale ≤ 1 day incl. expired, soon 2-3, week 4-7, later 8+, consumed = `empty`; each tier a
  colour and a word), `IngredientTile` (emoji, name, colour, no numbers; a heavier border when
  stale, struck through when used up; "…" for the sheet), `lib/fridge.ts` (`AREAS`, `areaOf`
  with the freezer winning over the category, `buildFridgeView`), `FridgeView` on `/` (a
  going-stale shelf of tiles with "Clear expired", fridge-body areas as coloured dots, pantry
  and freezer as their own compartments, Other only when used) and `/area/[id]` (the area's
  tiles, stalest first). A tile tap uses the item up (the old card's ¼ step goes with the
  cards); "…" opens the sheet. `useStockActions` shares both. `InventoryList`,
  `InventoryItemCard` and `buildStockView` are gone. The demo page's two `ExpiryBadge`s stay.
- [x] **PR 2 (#93) - amounts out of the UI (V2).** No quantity, unit or fraction anywhere on the iPad:
  the item sheet is "Used up" plus "Edit item"; the edit sheet has no quantity; quick add sends
  the product's usual amount and unit (one, and no unit, for a new product); Gone counts items
  ("8 items") and its rows say only "Thrown away" / "Finished"; the Undo label says "Used some"
  for a partial use; the receipt review has no quantity, unit or conversion note, and a line read
  as nothing goes in as one rather than blocking confirm. `QuantityBar`, the fraction and count
  ladders, `cardActions` and `formatQuantity` are gone; `applyConsume` stays, still checked
  against `contracts/status-transitions.json`. Backend and types unchanged.
- [x] **PR 3 (#94) - recently used-up tiles (V4's rest).** `GET /inventory?consumed_since=` adds items
  used up (`empty`, never `discarded`) at or after that moment to the active list. The area grid
  asks for the last 24 hours (to the hour, so the query key holds still): a tap greys a tile
  instead of removing it, and a tap on a grey tile brings the item back -
  `useUnconsumeInventoryItem`, a PATCH of `current_quantity = initial_quantity` (a logged,
  undoable correction; `restore` would leave an empty item empty), optimistic with rollback.
  Grey tiles sit after the rest, latest first, and have no "…". The fridge (`/`) is unchanged:
  used-up items leave it at once, and the header's Undo is the way back there.
- [x] **Look at it on the iPad** (2026-09-26, after deploying round 2026-09-25-3). What jarred is
  below, under "the fridge on the iPad".
- Still deferred from the ask: meal sections, a recipes view, ingredient images beyond the
  category emoji (post-MVP 14-16).

#### Operator friction log — the fridge on the iPad (2026-09-26)

These three came from the first look at wave V on the iPad, after deploying round
2026-09-25-3 (#97-#99).

- **Q17 — the fridge does not look like a fridge.** `FridgeView` stacks rectangular area cards
  on top of each other. The ask is a good-looking fridge (a Smeg-style retro fridge, for
  example) with real sections. Something like:
  - a freezer compartment;
  - glass shelves;
  - crisper drawers for produce and fruit;
  - a meat and fish drawer;
  - door bins for dairy, condiments and drinks;
  - a separate pantry cupboard beside it.

  **Direction, not ruled:** one hand-drawn SVG illustration as the frame, with each area laid
  over the part of the fridge it belongs to (`lib/fridge.ts` `AREAS` gets a region in the
  drawing). Tiles or dots sit inside the region, and a tap still opens `/area/[id]`. It must
  fit a ~~landscape~~ **portrait** iPad (ruling 2026-09-26, below) without scrolling and keep
  today's taps and the going-stale shelf.
  Mock up first, and have the operator choose a mock before anything is built.
- **Q18 — every item looks the same.** A tile shows its category's emoji (`category_icon`,
  wave V ruling), so every fruit is an apple, every vegetable lettuce and all meat a steak. The
  ask: a distinct icon per product, ideally vector so it scales.
  - **Supply.**
    - Unicode has about 130 food and drink emoji: enough for the common items (🥕 🥔 🧅 🍌
      🥚 🧀 🥛 🍞), far too few to be unique per product. It has no rye bread, quark or
      Karelian pasty.
    - Open SVG sets add more:
      - OpenMoji (CC BY-SA), which has extra food icons beyond Unicode;
      - Noto Emoji (Apache 2.0);
      - Twemoji (CC BY);
      - Fluent Emoji (MIT);
      - food sets on Iconify, thousands of icons across sets.
    - Mixing sets breaks visual consistency. Licences need attribution, and CC BY-SA also needs
      share-alike.
  - **The AI stack today** (`192.168.0.94:9292`, checked 2026-09-26) serves LLMs only, with no
    image model. So "generate, then downsample or trace" needs a diffusion model added first
    (a FLUX- or SDXL-class model via ComfyUI, for example), then a vectoriser (vtracer or
    potrace). Two paths need nothing new:
    - (a) the LLM **picks** an icon from a curated library by name, the way product selection
      picks a catalog product;
    - (b) the LLM **writes** a small flat SVG in a fixed style (viewBox, a small palette, no
      text).
  - **Direction, not ruled:**
    - Use one curated base set in one style.
    - Map each product to an icon: the model picks, and the cook can override on the product
      screen.
    - For a product with no good match, generate an SVG in the same style and review it once.
      (b) is available now; a diffusion model and a tracer are an option if (b) looks poor.
    - Store the choice on the product. This needs a model field and a migration (post-MVP 16
      becomes this).
    - Fall back to the category emoji until a product has its own icon.
  - **Spike first** (Q18-S): take 20 real homelab products and compare (a) against (b). If a
    diffusion model is installed, also compare generate plus trace. Pick by what looks right on
    the iPad.
- **Q19 — everything shows as going stale, two days after the shop.**
  - **How it works now.** A tile's tier comes from `expiry_date` (`lib/staleness.ts`, in fixed
    days: at most 1 day left is stale, 3 or fewer soon, 7 or fewer a week). The expiry is
    `purchase_date + product.default_shelf_life_days` (`services/expiry_recompute.py`). The
    per-product shelf life already exists: `shelf_life_source` is `category`, `model`,
    `estimate` or `cook`.
  - **Likely causes, to check against the homelab data before any fix:**
    - (1) **H56 has never been run.** 54 of 65 products carry their category's placeholder
      (produce 7, fruits 7, meat 5, bread 5, fish 3, ready meals 4). So a two-day-old carrot
      shows a fixed 5 days left, and meat or bread shows orange.
    - (2) The tiers are fixed day counts, not a share of the product's own life. A 5-day
      product is orange from the day it is bought, and a 3-day fish is red a day later.
    - (3) The receipt's purchase date. Confirm that it is the delivery day and not the order
      day.
  - **Ask:** shelf life set per product, not by category.
  - **Direction, not ruled:**
    - Run H56 on the homelab first, which needs no code, and re-check.
    - Then make every receipt-created product get its own estimate at creation, so no product
      is ever left on a category placeholder. The model's `sl` exists; category is the
      fallback only when the model gives nothing, and the product screen flags those.
    - Consider tiers relative to the product's life (e.g. stale in its last 20 %).
    - Operator call: are fixed-day tiers wrong, or only the placeholder numbers?

**Operator rulings, 2026-09-26 (planning round 2026-09-26-6):**
- **Q19:**
  - A tile is red only in its last 1-2 days.
  - Shelf lives need a big recalibration, per product. Reference points, from the day of
    purchase:
    - tomatoes and oranges keep far longer than 5 days;
    - bananas 5 (close to the minimum);
    - packed meat 5;
    - meat from the butcher's counter 3;
    - fish 3.
  - The dedicated estimator becomes the shelf-life authority for every new product. Category
    figures are only a fallback.
- **Q17:** mocks first (Q17-M). The operator picks a design, and the next round builds it into `/`.
- **Q18:** a spike first (Q18-S), comparing "the model picks from one open SVG set" with "the
  model writes the SVG". The product icon field comes after.

Round 2026-09-26-6 builds these:
- A1: Q19 tiers, the calibrated estimator, an estimate at creation, and "Re-estimate all
  (keeps yours)";
- A2: Q17-M;
- A3: Q18-S.

**Review follow-ups (round 2026-09-26-6 review, 2026-09-26),** not fixed in the lane PRs:
- [x] Q17 build (in Q17-B's spec, round 2026-09-26-3; fixed in #113: a white "+" marks overflow, the stale strip never scrolls sideways): a region's dots are cut off without a sign when they overflow
  (`components/fridge-mocks/shared.tsx:204`, `overflow-hidden`), and Crema's going-stale strip
  scrolls sideways at 1180×820. Put both into the build spec for whichever mock is chosen.
- [ ] Q19 (#105), operator nod: a catalog apply marks every product the model answered as
  `model`, including ones it agreed with, so a `scope=guesses` apply also moves those out of the
  guesses (`catalog_estimates.py:338`). Deliberate and tested. There are also two untested
  paths: the confirm broadcast of `resolver.moved`, and "an idempotent replay schedules no
  estimate". **The two paths are tested in #112 (no defect found); the operator nod is still open.**

**Operator actions before planning:**
- [ ] Run H56 (*Products → Estimate the guesses*, dry run, then apply) and report whether the
  fridge still looks all stale.
- [ ] Say which items look wrong and what their dates are, or give the homelab API address so a
  read-only `GET /api/inventory` can be checked.
- [x] Choose a fridge mock (Q17): **Cielo** (2026-09-26, below).
- [ ] Choose an icon route (Q18); the spike doc (`docs/spikes/Q18_product_icons.md`, fixed in #107)
  also asks for a ruling on its icon-column design.

**Operator rulings, 2026-09-26 (after the mocks):**
- **The MVP fridge is Cielo** (closer to Cielo, not a copy).
- **The iPad is always mounted vertically.** It is an **iPad 8th generation, 810×1080 CSS px in
  portrait**, run from the Home Screen. Cielo as mocked (landscape, 1180×820) is recomposed for
  portrait: the going-stale shelf becomes a strip across the top, the fridge body is tall, the
  larder moves under it. Every earlier "landscape iPad" line in this file (P1, S2, V3) is
  superseded by this. The manifest's `orientation` becomes `portrait`, although iOS ignores it
  for Home Screen apps (see P2): the mount decides.
- Approval is by screenshot at PR review.

Round 2026-09-26-3:
- A1: **Q17-B**: the Cielo fridge on `/`, drawn for the portrait iPad (`feat/q17-cielo-portrait`);
- A2: AG3's `kyokki shopping` commands (`feat/ag3-cli-shopping`);
- A3: the agent API follow-ups from the AG6 and Q19 review (`fix/agent-api-followups`).

**Round 2026-09-26-3 is merged** (2026-09-26): #113 Q17-B, #111 AG3 `kyokki shopping`, #112 the
agent API follow-ups. Each went through a verdict panel and one fix-up pass on its own branch.
- **Q17-B done (#113):** `/` is the Cielo fridge drawn for 810×1080 portrait. The stale strip is
  6 tiles plus "More" (a sheet). Overflowing areas end in a "+" disc. No digits anywhere. The
  manifest says `portrait`.
- **Operator ruling at review (2026-09-26), amending the portrait ruling above:** the larder sits
  **beside the freezer drawer**, not under the fridge (saves ~150 px of height). The look was
  approved from the PR screenshots (`assets/q17-cielo-portrait` @ `7f5b792`).
- Follow-ups from the round:
  - [ ] `IngredientTile`'s "…" button is 32 px (below the 44 px touch minimum) everywhere
    except the stale strip, where #113 enlarged it from the outside.
  - [ ] Portrait pass on `/area/[id]`, `/products` and receipt review (screenshots at
    810×1080 on `assets/q17-cielo-portrait/q17b/info-*`).
  - [x] Deploy the round to the homelab (2026-09-26). Look at `/` on the iPad and log any friction.

Increments (to plan): **Q17** fridge illustration (a mock, then the build); **Q18-S** icon spike,
then **Q18** product icons (a model field, the mapping, an override on the product screen);
**Q19** per-product shelf life at creation, and a decision on relative tiers. Post-MVP 16 folds
into Q18.

#### Operator friction log — the Cielo fridge on the iPad (2026-09-26)

From the first look at round 2026-09-26-3 (#111-#113) on the iPad, after deploying it. The
diagnosis under each item was checked at source on `9fa81a7`; the directions are proposals,
not rulings.

- **Q20 — the "Kyokki" label on top is unnecessary.** `/` has its own header row
  (`app/page.tsx`, an `<h1>Kyokki</h1>`) under the `AppShell` bar. Direction: drop the heading
  (keep it for screen readers only). The same row holds Undo and "+ Add": either keep the row
  with just those two, or move them into the `AppShell` bar and give the whole row to the fridge.
- **Q21 — every item still shows its category's emoji.** This is Q18, still waiting for the
  icon-route ruling (`docs/spikes/Q18_product_icons.md`). No new item; the ruling is the blocker.
- **Q22 — grey struck-through tiles on an area page are unexplained.** They are items **used up
  in the last 24 hours** (`app/area/[id]/page.tsx`, `RECENT_MS`; `lib/staleness.ts` tier
  `consumed`), kept on offer so a mistaken "used up" can be taken back. Tapping one restores
  it: the tile takes its staleness colour again (red for the potato), and the header's Undo then
  offers to reverse that restore, labelled `Correction · Potato` (`lib/undo.ts`, action
  `correct`). None of this is said on screen. Direction, to choose from: (a) label the group
  ("Used today, tap to put back") and rename the undo verb ("Put back · Potato" /
  "Used up again · Potato"); (b) drop the grey tiles and rely on the header's Undo and the Gone
  screen.
- **Q23 — bread is drawn inside the fridge.** `lib/fridge.ts` maps the `bread` category to a
  fridge area. Direction: a bread basket on the larder beside the fridge (#113 put the larder there;
  its top already holds the "Other" basket, so the two share or stack), so bread leaves the
  fridge body.
- **Q24 — nearly everything still looks close to stale.** Examples from the operator, with the
  printed dates: tortillas (November, and January for another pack), spread (Christmas),
  cottage cheese (two weeks), cream (six weeks), cucumber (about nine days). The model's
  per-product estimate cannot know a packaged item's printed date, and packaged shelf life
  varies by months between packs. First check whether the post-Q19 "Re-estimate all (keeps
  yours)" apply was run. Then, for good (**needs a ruling**):
  1. **The printed date wins, and entering it is cheap.** After a receipt is confirmed, a
     "check dates" step lists the packaged items with a proposed date, and one tap sets
     +1 week / +2 weeks / +1 month / +3 months or a date. The same quick picker is on every
     item's sheet. The item's `expiry_source` becomes `manual`.
  2. **A correction teaches the product.** When the cook sets an item's date, the product's
     shelf life moves towards what was chosen (`shelf_life_source = 'cook'`, which estimates
     never overwrite), so the next pack is right without asking.
  3. **Honest uncertainty.** An estimated date on a packaged good shows as estimated (no red)
     until the cook confirms it, so the stale shelf only holds dates somebody vouched for or
     fresh food whose estimate is reliable.
  Recommendation: all three, in the order 2, 1, 3; 2 alone fixes repeat purchases.
- **Q25 — a product's category cannot be corrected from the item.** "Fish soup" is a
  ready meal that keeps in the fridge until the 30th, not frozen food. The category lives on the
  product and is editable only on `/products`; `ItemEditSheet` shows `category_name` read-only.
  Direction: "Change category" (and "This is a different product") on the item's sheet; a
  category change re-dates the product's open items the way a shelf-life change does.
- **Q26 — where an item came from is not visible.** The item has `receipt_id`, but not the
  receipt line it came from, so "fish soup" cannot be traced back to Prisma's "KOKKIKARTANO
  KERMAINEN LOHIKEITTO". The raw lines are in `receipt.ocr_structured`. Direction: store the line
  index (or the printed name) on the item at confirm, and show "From Prisma, 26.9.: KOKKIKARTANO
  KERMAINEN LOHIKEITTO" on the item's sheet, linking to the receipt. Needs a migration.

**Operator rulings, 2026-09-26 (on Q20-Q26):**
- **Q24: the system learns from corrected dates.** When the cook corrects an item's date, the
  product learns from it, so the next time that product arrives its date is much closer to
  reality. This is direction 2 and the priority; 1 and 3 are not ruled.
- **Q22: keep the grey used-today tiles** (good design). Only the wording is open: the undo
  label "Correction" is still unclear.
- The post-Q19 re-estimate had **not** been run; the operator runs it now (Q24's first check).
- **Q18: route (b), the model draws each product's icon, on a local model only** (the homelab
  gateway, as in the spike; no cloud service). If drawing alone is not good enough, a pipeline
  may be built to make it so. One allowed input is a reference picture found online, turned
  into a graphic by a local model. Escalation order, cheapest first, each step only if the
  previous one measurably falls short on the iPad:
  1. the spike's draw prompt plus the cook's hint, **Redraw** and "use category emoji";
  2. a local vision model renders and checks each drawing, and asks for a redraw on a miss;
  3. a reference picture: a local vision model *describes* the found photo, and the LLM draws
     from that description (keeps the icon ours; no pixels copied). Converting the photo itself
     (a diffusion img2img plus a tracer) is the last resort, needs a new GPU service, and raises
     licence questions about the source photo.
  Storage (the spike's open question) is not yet ruled; recommended: the SVG in the database.

- **Q27 — a receipt's items went missing without a trace (2026-09-26).** A receipt from today
  with about 10-12 items came through with only 6 on the review screen; not offered at all were
  chocolate ice cream, entrecôte (beef), eggs and parsnip. Where a line can disappear, from the
  code on `49ff0c5` (not yet confirmed for this receipt):
  1. **OCR or extraction missed it:** the lines are never in `receipt.ocr_structured.lines`
     (`services/receipt_processing.py`, `services/llm_extractor.py`); the model call has
     `LLM_MAX_TOKENS=8192`.
  2. **The model called it household:** such lines are folded under "N household items" on the
     review page (`app/receipt/[id]/page.tsx:211-212, 338-341`), collapsed by default.
  3. **A remembered non-food name:** `known_non_food` (`services/non_food.py`) marks any line whose
     printed name the cook once confirmed as not food, at every chain.
  **Triage first:** read `GET /api/receipts/{id}` for that receipt (it returns `ocr_raw_text` and
  `ocr_structured`) and see which of 1-3 it is; needs the homelab API address and a read token.
  Whatever the cause, the review screen must never lose a line silently: every extracted line is
  shown (household ones folded but counted), and lines the OCR text has but the extraction lacks
  are flagged ("3 lines on the receipt were not read").
  **Triage (2026-09-27), receipt `0ebd779e…` (K-Citymarket Sello, e-receipt PDF, text path):** the text
  holds all 15 product lines and `prefilter_receipt_text` keeps them; the model returned 6, all of them
  products already in the catalog, so the prompt's catalog block ("use its name exactly. Known
  products: …") is the prime suspect; nothing after extraction drops lines. The heuristic parser finds
  all 15 on this text (plus 4 footer lines after `YHTEENSÄ`). A second bug on the same receipt: the
  catalog's `pack_grams` (250) overrode the printed "200g". Round 2026-09-27-2 builds the fix:
  - B1 (`fix/q27-extraction-completeness`): reconcile the model's lines against the heuristic, one
    targeted retry for missed lines, then heuristic recovery; completeness counts, the raw completion
    and truncation/invalid entries persisted; the heuristic stops at the total; the printed pack size
    wins; the catalog block reworded and measured live on muse-glimmer.
  - B2 (`feat/q27-review-completeness`): a shortfall banner and "recovered" markers on the review
    screen, an "Add a missed item" row, and a "Show receipt text" disclosure (first slice of Q28).
  **Operator ruling (2026-09-27): receipts from any shop, country and language must work (e.g. a
  Croatian receipt while travelling); no receipt format may be hardcoded.** The completeness check is
  therefore format-agnostic: the model is given numbered lines and must account for every one (products
  cite their source lines; every other line is listed with a kind), unaccounted lines get one targeted
  retry and are otherwise shown as raw lines, and the receipt's own arithmetic (line prices vs the
  printed total) flags a shortfall on both the text and photo paths. The Finnish heuristic parser stays
  only as the last-resort fallback; prompt rules are language-neutral with Finnish strings kept only as
  examples; synthetic Croatian and German/English fixtures join the measurement.
  **Architecture (operator-approved, 2026-09-27):** country/language-specific parsers may exist as
  optional, pluggable profiles chosen by the receipt's detected language/country. A profile is an
  independent second opinion over the format-agnostic core (its extra lines go into the targeted retry;
  it never decides alone; its failure never fails a receipt). The existing Finnish heuristic is the
  first profile (`fi`); more are added only where measurement shows the core alone falls short.
  **Round 2026-09-27-2 is merged (2026-09-27; #125 backend, #124 review screen, #127 follow-up; docs
  #123).** Text receipts now number every line and the model accounts for each (products cite their
  lines incl. weight/count detail lines; priced non-product lines are listed with a kind); unaccounted
  lines get one targeted re-read, then become raw rows; the receipt's arithmetic is checked in cents
  (discounts already in line totals tolerated, #127); the Finnish pre-filter is gone from the prompt
  path; the `fi` profile runs as a second opinion; `LLM_TIMEOUT` is 420 s; the raw model answers are
  stored. The review screen shows a shortfall banner, recovered markers, "Add a missed item" and the
  receipt text. Live re-measure on the shipped code (muse-glimmer, 220-name catalog): K 15/15, S-kaupat
  49/49 (41 categories), synthetic HR 8/8 and DE 6/6, sums agree on all four, first reads 29-128 s
  (1.5-3.5x faster than the first cut). #125 was merged before its verdict; the post-merge review
  (26 findings, nothing to revert) drives the follow-ups below.
  - Q27 follow-ups (post-merge verdict on #125, 2026-09-27):
    - [x] **(high)** `RECEIPT_STALE_MINUTES` (10) is below the model budget: the window is derived
      from the timeouts since #131 and follows the fourth (vision) call since #208 - 35 min with the
      defaults; a configured value below it is raised. Still open in spirit: bound per-receipt model
      time rather than only the window.
    - [ ] From the #208 verdict (low), plus a gap the review found: when the vision retry succeeds, the audit keeps only the
      vision answer - the OCR text and the answer that triggered the retry are gone; and a 16-bit
      greyscale export is flattened to white by `convert("RGB")`.
    - [ ] The `fi` profile overrides correct model reads (a deposit re-read into a junk raw row);
      the unrecorded "suspect `other` line exempt when sums agree" rule; the clock time `11.49` read as
      an amount (junk header raw row); duplicate identical lines → an extra row; a missed item absorbed
      as another's detail line; quantity-before-name attaching to the product above; raw rows without
      a price causing a false mismatch; the vision prompt's empty `x` giving false mismatches on
      photos with a discount/deposit; a non-JSON retry answer failing the whole receipt.
    - [ ] Tests whose model stubs have the production shape (only priced lines in `x`; retry stubs
      with `x`; K stubs with the printed total), and one test from raw completion to the API.
    - [ ] Amounts other than exactly two decimals (JPY/HUF, `1.299,00`); tax not summed (US-style
      receipts); truncated answers not persisted; `lc`/`cc` accept only 2-letter codes; the shared
      timeout slows "Re-estimate all"; the stop-at-total rule leaked into the shared fallback.
    - [ ] Stale docs: `docs/ARCHITECTURE.md` ("one LLM extraction call", "No store parsers"),
      docstrings that still describe the pre-filter or "every line in x".
    - [ ] Watch: 2 of 6 K first reads categorised only 1 of 15 products (not captured; raw answers are
      now stored).
  **Round 2026-09-27-3** (base `c051950`): C1 **Q27 hardening** (`fix/q27-hardening`, the follow-ups
  above); C2 **Q18 exact-emoji trial** (`spike/q18-exact-emoji`: exact-or-none picker, the gap list,
  runnable `--from-db` by the operator); C3 **Q29-Q36 fridge look and app shell**
  (`feat/fridge-look-shell`: colours, living window with moon phase, theme toggle on a concealed
  settings page, no Scan, the door reaching the freezer, larder sections for condiments and a new
  `spices` category).
  **Round 2026-09-27-3 is merged and deployed (2026-09-27; #131, #129, #130; docs #128).**
  - **Q27 hardening (#131):** all 26 post-merge findings on #125 plus the 21 of #131's own review are
    fixed: a missed product can no longer hide behind a discount/tax either-way match or be absorbed
    as a neighbour's detail line; a structural, open amount parser (any currency symbol or code,
    thousands groups, no-cents receipts, masked card/phone digits rejected, 3 decimals only when the
    total has 3); the stale window follows the whole per-receipt budget (28 min by default; a lower
    configured value is raised) and the final/failure writes check the worker's own claim under a row
    lock; `LLM_ESTIMATE_TIMEOUT` (180) for estimates and product selection; the vision path lists
    priced non-products; `te` for tax-exclusive totals; real ISO language/country codes; the Finnish
    fallback keeps its own rules. Live on the final code: K 15/15 and S-kaupat 49/49 with 0 raw rows,
    0 re-reads and matching totals. #131 merged after its fix pass without a second review panel.
    Remaining limit: on a receipt with no listed total, a time-shaped line before the first or after
    the last cited product is not re-read.
  - **Q18 exact-emoji trial (#129, spike):** 191 names → 167 food (**109 exact, 58 gap** with icon
    briefs) + 24 non-food (no icon). Operator rulings, decided per product under the principle "It
    needs to be precise, so it doesn't require cognitive effort" (`docs/spikes/Q18_exact_emoji.md`).
    The model alone: precision ~0.97, recall ~0.70 against the rulings → the build uses a per-product
    table seeded with the rulings, the model only for new products, a person confirming.
  - **Q29-Q36 fridge look and shell (#130):** pastel blue frame, beige background, light wood; the
    window shows time of day and the moon phase; System/Light/Dark theme on a settings page behind
    "⋯"; no Scan in the bar; the door reaches the freezer; larder shelves for pantry, sauces and
    condiments, and a new `spices` category.
  - Follow-ups:
    - [ ] Q18 build, split three ways (B and G1 done; G2 open) (round 2026-09-30-1 plan). The operator's ComfyUI details
      arrived on 2026-09-30.
      - [x] **Q18-B, the emoji build** (#137; A1, `feat/q18-emoji-build`): `product_master.emoji` and a
        match state, seeded from the ruled table; model proposals confirmed by a person; the cook
        can pick or clear; non-food skipped; `backfill_emoji.py`.
      - [x] **Q18-G1, the ComfyUI client and style trial** (#135; A2, `feat/q18-comfyui-client`):
        - the client follows the hold protocol on `a4.comfyui` (never `c2.comfyui`), at
          1024² with batch 1, and keeps one frozen template;
        - the trial renders the gap products in both LoRA looks (`emoji` and `flat`) for the
          operator to choose from.
      - Style ruled by the operator (2026-09-30): **"Flat. No faces"**. The `flat` LoRA trigger is the
        default, and the negative prompt excludes faces and characters.
      - [ ] **Q18-G2, generation wired in** (next round, after G1 and the style choice): PNG
        storage in place of the SVG drawing, the icon queue, and a per-product **Regenerate**
        with a new random seed (operator ask, 2026-09-30).
        - **Blocked for production:** ComfyUI is loopback-only (the `:9292` edge returns 403
          from the LAN).
        - **The operator to choose** how the Kyokki server reaches it: a Caddy allow rule for
          the Kyokki host, the planned media-gateway on `:8480`, or running on the GPU host.
    - [x] (#134) #130 low follow-ups: the "Sauces & condiments" label clips its emoji; "⋯" sits at the
      bottom of the landscape rail; forced Dark does not recolour the status bar (`themeColor`); the
      `spices` plausible band (30-1825 d) would reject a correct fresh-herb estimate; the category pin
      is a hand-kept list; `page.test.tsx` was converted CRLF→LF.
    - [x] (#134) A pre-existing circular import (`app.services.storage` ↔ `app.schemas.category`) when
      `test_storage.py` runs alone.
    - [ ] The "1 of 15 categories" answer recurred once in a live K read (rows and prices right,
      categories nearly empty); the raw answer is now stored on real receipts — capture one.
    - [x] (#133, #135) **GW-1: the llama-swap gateway requires an API key (operator notice, 2026-09-30).**
      - Without a key, and with the old `ollama` default, it returns 401. `/health` stays open.
      - **Operator, now:** set `LLM_API_KEY` in the Portainer stack to the llama-swap key, then
        redeploy.
      - Code (round 2026-09-30-1):
        - A5 (`fix/llm-gateway-auth`): a clear 401 message, and waiting out a drain `503
          Retry-After`, with no retry on timeout;
        - A2: the key's default and examples, and `LLM_ESTIMATE_TIMEOUT` 180 → 300 for cold starts.
    - [ ] `LLM_MAX_TOKENS` 8192 truncates some long first reads (2 of 9 K reads); the operator to
      decide whether to raise it to 16384.
  **Round 2026-09-30-1 is merged (2026-10-01; #133-#137), not yet deployed.** Each PR had a five-lens
  verdict panel (all five came back fix-first) and one fix pass, checked at source by the planner before merge.
  - **GW-1 (#133):** the gateway now needs `LLM_API_KEY`.
    - A shared `services/llm_http.post_chat` covers all four LLM call sites:
      - a 401/403 names `LLM_API_KEY` (never the key);
      - a `503 Retry-After` drain is waited out, with each retry bounded by the remaining budget, a
        1 s minimum wait and at most 30 retries;
      - a timeout is never retried.
    - An auth failure reaches the receipt's stored error.
  - **#130 follow-ups (#134):**
    - "Sauces & condiments" keeps its emoji, and the landscape rail is sticky.
    - Forced Dark/Light now sets the status-bar colour after hydration: the boot script touches only the
      `<html>` class, because a `<meta>` added before hydration broke it, as the review found.
    - The spices floor is 7 days, and `check_vocabularies` pins seed categories against the fridge areas.
    - `page.test.tsx` is back to CRLF, and the storage↔schemas import cycle is broken.
  - **Q18-G1 (#135):** a ComfyUI client following the operator's hold protocol on `a4.comfyui`.
    - One frozen template: `flat` style, no faces.
    - The style trial is in `docs/spikes/Q18_icon_styles.md`, and the operator ruled **"Flat. No faces"**.
    - Flat recheck: 10/10 without faces, but only 4/10 clean. Canned tuna had garbled label text; Fish fingers
      and Karelian pasty tiled; Mozzarella and Minced beef came out abstract; Quark failed on every seed in
      both styles.
    - `LLM_API_KEY` is now **required** by the prod compose (`${LLM_API_KEY:?}`); `LLM_ESTIMATE_TIMEOUT` 180 → 300.
    - `COMFYUI_BASE_URL` is empty, so the client is disabled in production.
  - **Q26 + Q28 (#136):**
    - Each confirmed item stores its receipt line, and the item sheet shows "From <store>, <date>: <line>".
    - Every receipt opens an audit view: the original image or PDF, the OCR text, the model's answer (and its
      retry), and each line's outcome. Household lines marked during confirm are recorded on the receipt.
    - `GET /api/receipts/{id}/file` is traversal-safe. No backfill: older items show the receipt without the line.
  - **Q18-B (#137):** an exact Apple emoji per product.
    - `emoji` plus `emoji_match`: exact / proposed / none / cook / cleared.
    - Seeded from the ruled table (109 exact, 58 gap, no non-food; it matched the rulings row for row at review).
    - Model proposals are confirmed on `/products`; the cook can pick or clear; cook and cleared are never
      overwritten.
    - `scripts/backfill_emoji.py`; proposals are batched and go through `llm_http`.
    - Live check: 20 unknown names, all `none`. The model is conservative (Basil and Thyme could be 🌿 by the
      Parsley/Dill precedent).
  - Follow-ups from this round:
    - [ ] **Q18-G2: generation wired in.** PNG storage in place of the SVG drawing, the icon queue, and a
      per-product **Regenerate** with a new seed (operator ask).
      - Blocked for production: ComfyUI is loopback-only, so the Kyokki server cannot reach `a4.comfyui`
        (operator decision below).
      - Quality: about half of the gap products need better subject text or an IP-Adapter reference image.
        Quark has never rendered.
    - [ ] `/products` reads no URL filter, so the audit view's item links land on the bare list. A
      `?q=<name>` filter would make them real links.
    - [ ] Low or plausible, not fixed:
      - a concurrent double "confirm emoji" can answer 409 after the first confirm landed;
      - a stocked item that is later hard-deleted makes its receipt line read `skipped`;
      - the frontend does not listen to the WebSocket (polling and invalidation instead).
    - [ ] Force-pushing is blocked in this environment, so lanes merged `main` into their branch instead of
      rebasing.
- **Q28 — the receipt and what the model made of it cannot be audited.** After processing, the iPad
  shows only the extracted rows. There is no way to see the receipt image or PDF, the OCR text,
  or the model's raw answer, and no way back to a confirmed receipt's contents. The API already
  returns `ocr_raw_text` and `ocr_structured` (`schemas/receipt.py:250-254`), but nothing shows
  them; no route serves the stored image (`receipt.image_path`); the iPad Receipts list reopens
  only unconfirmed receipts (MVP-R8). Direction: a receipt detail view reachable for every receipt
  (confirmed too) with the original image or PDF, the OCR text, each extracted line with what it
  became (product, household, skipped) and a link to the inventory items it created. Pairs with
  Q26 (an item's own receipt line).

**Operator actions and rulings still needed:**
- [ ] Run "Re-estimate all (keeps yours)" on `/products`: dry run, read the proposal, apply.
- [x] ~~Set `RECEIPT_STALE_MINUTES=25`~~ — automatic since #131 (the window follows the timeouts; a
  lower configured value is raised). Re-upload the K-Citymarket PDF and check all 15 lines arrive.
- [ ] Decide `LLM_MAX_TOKENS` (8192 now; 16384 recommended against truncated long reads).
- [x] **Before deploying round 2026-09-30-1:** set `LLM_API_KEY` in the Portainer stack to the llama-swap
  key (done by the operator, 2026-10-01). The prod compose now refuses to start without it, even for `logs` and `down`.
- [x] (2026-10-01; migrations applied, 34 emoji backfilled, gateway 200) Deploy round 2026-09-30-1: run `alembic upgrade head`, which adds two revisions (`f1a2b3c4d5e6`
  receipt line, `fbf2c08da52d` emoji). Then, in `kyokki-api`, run
  `python -m scripts.backfill_emoji --dry-run`, read it, and run it without `--dry-run`.
  `--propose` asks the model for names that are not in the table.
- [ ] **Decide how the Kyokki server reaches ComfyUI (Q18-G2):** a Caddy allow rule for the Kyokki host on
  `/upstream/a4.comfyui/`, the planned media-gateway on `:8480`, or running on the GPU host.
  Then set `COMFYUI_BASE_URL`.
- [ ] Q18 icons: the LLM-drawn SVGs are rejected (operator, 2026-09-27); a table emoji now outranks a drawing. Stop them with
  `ICON_MODEL=none` and clear them (`UPDATE product_master SET icon_svg=NULL, icon_status=NULL,
  icon_updated_at=NULL`). New direction: exact Apple emoji only (no closest match), the rest
  generated as emoji-style images through ComfyUI behind llama-swap (details from the operator).
- [x] Q27 triage: done 2026-09-27 from `GET /api/receipts/{id}` (see Q27).
- [x] Q18 storage: **the SVG in the database** (ruling 2026-09-26).
- [x] ~~Deploy round 2026-09-26-9 … run `backfill_icons.py`~~ — deployed; the backfill is superseded
  (the SVG icons were rejected).
- [ ] Correct a few packed items' dates on the iPad (tortillas, cream, spread) and check that the
  next pack of each arrives with a sensible date.

**Rulings at planning (2026-09-26):** a learned shelf life is stored as `shelf_life_source='cook'`
("set by you"), so estimates never overwrite it; no separate "learned" label for now.

Round 2026-09-26-9 (base `49ff0c5`):
- A1: **Q24**: a corrected date teaches the product (`feat/q24-learn-from-dates`; backend only, no migration;
  the median of the product's last 5 cook-stated dates, then re-date its estimated items);
- A2: **Q18** step 1: the local model draws each product's icon, stored in the DB, served at
  `/api/products/{id}/icon.svg`, Redraw and "use category emoji" on the product sheet (`feat/q18-product-icons`; owns the alembic head);
- A3: layout pass **Q20** (no title label), **Q23** (a bread basket on the larder), **Q22** wording
  ("Put back" / "Corrected"), **Q25** (category row on the item sheet) (`feat/fridge-layout-pass`).
- Deferred: **Q26** receipt provenance (a migration and `ItemEditSheet`, both taken this round).

**Round 2026-09-26-9 is merged** (2026-09-27; #119 Q24, #120 layout pass, #121 Q18 step 1; docs #117,
#118). Each PR had a verdict panel and one fix-up pass. **Not yet deployed.**
- **Q24 done (#119).** A date the cook types or corrects teaches the product (stored as `'cook'`):
  dates on or before purchase are ignored; with 1-2 stated dates the latest wins, with 3+ the median
  of the last 5 (mean of the middle two for an even count). The product's `calculated` items are
  re-dated. A thawed item (`expiry_source='frozen'`) keeps the cook's date but never teaches. Locks
  are product-first (a deadlock found in review). A slow background estimate no longer overwrites a
  learned value (`catalog_estimates.py` re-checks under a row lock).
- **Q18 step 1 done (#121).** The local model draws each product's icon in the background (new
  products, renames, `POST /products`, OFF enrich, the backfill script); the SVG is sanitised and
  stored in `product_master.icon_svg` (migration `e4b8c1d7a236`), served at
  `/api/products/{id}/icon.svg` (`default-src 'none'`, `nosniff`, ETag), shown on the tile with the
  category emoji as fallback; Redraw (with a hint) and "Use category emoji" on the product sheet.
  Drawings run one at a time across processes (a Postgres advisory lock).
  - **Model:** `ICON_MODEL` defaults to `c2.qwen3.8-27b`. Measured on the spike's 20 products:
    qwen ~17/20 recognisable (19 usable, ~50 s each) vs muse-glimmer ~4/20 (13 usable, ~10 s).
    qwen is a second model on the c2 GPU; switching back cost the next receipt call 5-10 s.
  - **Planner rulings at review:** `icon_status='cleared'` records the cook's "use category emoji"
    so renames and the backfill never undo it; the last good drawing stays on the tile during a
    redraw.
- **Layout pass done (#120).** No title label on `/` (sr-only h1); bread is a basket on the larder,
  Other a crate at its foot; ready meals and meat got the freed shelf. The undo for a put-back reads
  "Put back" (planner ruling at review: the backend stores corrections unsigned, so the spec's
  "Corrected" could never appear). The item sheet shows "Category: X · Change…". The operator
  merged it with the italic "Kyokki" script on the freezer front kept.
- Follow-ups from the round:
  - [ ] The undo preview carries no direction for `correct` (`crud/consumption_log.py` stores
    `abs(quantity)`); a downward correction made through the API reads "Put back".
  - [ ] Q24: sibling broadcasts run before `stock/add` stores its idempotency record, so a crash in a
    Redis hang could duplicate on retry (plausible, not reproduced).
  - [ ] Q18: the cook's hinted Redraw waits behind the whole queue (one drawing at a time); the
    scanner's OFF rescan rename does not redraw; the new TS icon fields are optional although the
    backend always sends them.
  - [ ] Q18 escalation steps 2-3 (a vision check, reference pictures) only if the drawings fall
    short on the iPad.
  - [ ] `IngredientTile`'s own "…" button is still 32 px outside the stale strip.


#### Operator design notes — the fridge and the app shell (2026-09-27)

Noted by the operator after living with round 2026-09-26-9; not yet planned or ruled beyond what is
written here.

- **Q29 — colour scheme of the fridge screen:** the fridge frame pastel light blue, a light beige
  background, and shelves in a light wood colour.
- **Q30 — a living window:** the window on the right shows the time of day (light, dusk, night) and
  the current phase of the moon.
- **Q31 — a light/dark theme toggle:** a user-chosen light or dark theme. Today the theme follows the
  system setting only (`frontend/tailwind.config.ts` `darkMode` reads `prefers-color-scheme`, with a
  `.dark`/`.light` class override already supported).
- **Q32 — no Scan button in the top bar:** remove `Scan` from the `AppShell` destinations
  (`frontend/components/layout/AppShell.tsx`, `{ href: '/scan', … }`); receipts still arrive via the
  Receipts page and the Telegram bot.
- **Q33 — a settings page, concealed:** a dedicated settings page, reachable from an unobtrusive
  "⋯" (three dots) button rather than the main navigation. Q31's theme toggle is its first setting.
- **Q34 — the fridge door reaches the freezer:** the open door extends further down so it aligns
  with, or overlaps, the freezer drawer section.
- **Q35 — pantry: sauces and condiments** get their own section in the larder.
- **Q36 — pantry: spices** get their own section in the larder.

#### Operator friction log — the review screen after round 2026-09-30-1 was deployed (2026-10-01)

Deployed and working: `LLM_API_KEY` returns 200; both migrations applied; 34 products took table
emoji. A Lidl receipt read cleanly. The item sheet's "From Lidl, <date>: palvarin lihapyörykät" links
to the audit view.
- **Q37 — wrong matches are too common.** In the operator's words: "Currently there are too many
  stupid mistakes". Examples: "cashew pähkinät" (cashew nuts) became a dip, and "pesto" became a dip.
  - **Triaged 2026-10-01** from the Lidl receipt's audit (`e5fb7580-…`, production, read-only). The
    operator added: "the dip, chicken fillet are also wrong".
    - **The extractor's generic name snapped to the nearest catalog name.** Pesto and cashew nuts
      became "Dip", baking chocolate became "Chips", butter (Valio voi) became "Spread", turkey cold
      cuts became "Ham", and chicken mince became "Chicken fillet". All six were catalog names
      before the read.
    - `CATALOG_BLOCK` says "when one is listed here, use its name exactly for g". The resolver's name
      tier then made each snap a deterministic match, so selection never saw the printed line.
    - The cook fixed 4 by hand. Butter and turkey were confirmed as Spread and Ham, so production now
      holds the verified aliases `KARTANON KALKKUNALEIKE → Ham` and
      `VALIO VOI NORMAALISUOLAI → Spread`.
    - "Dip" itself came from "KARAMEL&PUNASIPULI" (caramelised red onion, 2026-09-16).
    - The chain was misread as `lidi-suomi-ky` ("Lidi").
  - [ ] Fix: round 2026-10-01-1 A1 (`fix/q37-generic-name-snapping`). A listed name is used only for
    the same product, and a `g`-only name hit goes through selection with the printed line.
  - [ ] Operator, in production:
    - remove the two aliases above on `/products`, and move the turkey and butter items;
    - rename or re-categorise "Dip".
  - [ ] Next round: recognise the chain despite an OCR misread such as "Lidi" (`store_chain.py`).
- **Q38 — re-analyse a line while reviewing.**
  - Today the cook can re-read the whole receipt (when it is `completed`), or fix a line's name and
    product by hand.
  - There is no way to ask the model again for one line: its generic name, category and match.
  - **Ruled 2026-10-01:** re-analyse with an optional hint. No alias is learned until confirm.
    Round 2026-10-01-1 A2 (`feat/q38-q39-review-line`), together with Q39.
- **Q39 — the original printed title on the review screen.** The review row shows the generic name
  and "→ product", but not the printed receipt line it came from. The cook cannot judge a mismatch
  like Q37's without opening the audit view. Direction: show the printed line, as the audit view does.
- **Q18 (operator observation):** "Emoji redrawing does not work". This is expected: the product
  sheet's Redraw is the rejected SVG drawer from #121 (`ICON_MODEL`), and Regenerate arrives with
  Q18-G2. Only table names have emoji so far; the rest need `backfill_emoji --propose` or a hand pick.

**Round 2026-10-01-1** (base `1520506`; Sonnet executors; five-lens verdict panels, every PR fix-first;
fix passes verified at source by the planner). **Merged 2026-10-02 by the operator: #139, #140, #141,
#143. #142 (Q18-G2) still open, in its fix pass.** Not yet deployed.
- **Q37 (#143):** the triage found generic-name snapping, not a matching bug. A model's `g` that equals
  a catalog name only through the model (canonical or model-taught) is now a selection candidate, not a
  key: the printed line is judged before it becomes a match. Printed-name hits and cook-taught names
  stay deterministic. The catalog block says a listed name is for the same product only (a longer
  wording regressed K-Citymarket categories to 0-1/15 and was reverted). The selection prompt gained four
  general rules (raw vs manufactured, another animal's cut, processing form, broad catch-all words).
  - **Live result, recorded as partial:** on the Lidl fixture `c2.muse-glimmer` still keeps some snaps
    (chicken mince -> Chicken fillet in 3/3 runs; butter, chocolate, cashew about half). They now arrive
    unverified (`selected`) instead of as silent keys. Completeness unchanged: Lidl 14/14, K 15/15,
    S-kaupat 49/49.
  - **Ruling recorded (planner, from the operator's Q37 report):** a processing form is a different
    product (mince is not fillet). MVP-R2's "never per ... cut" means equivalent retail cuts of one form.
  - [ ] **Q37b (high):** a rejected snap can still land on the snapped product at confirm. If the cook
    accepts the unmatched row without retyping, `name` defaults to `generic_name` ("Dip") and
    `product_for_name`'s canonical-name fallback returns Dip (`product_names.py:73-83`,
    `receipt_confirm.py:137`). Direction: selection returns a corrected generic name on rejection,
    processing stores it, and confirm refuses to re-attach a rejected snap.
- **Q38 + Q39 (#141):** every review row shows its printed line and price. "Re-analyse" asks the model
  again for one line, with an optional hint that outranks the printed text. Nothing is learned until
  confirm, and the receipt lock is taken only after the model answers (re-checked with fresh data).
  The audit shows `removed` for a stocked item later deleted (marker written inside confirm's single
  transaction) and "re-analysed" with the hint.
- **Live updates (#140, frontier item 1):** `GET /api/events` (SSE) through the Next proxy, so the browser
  holds no token. `Cache-Control: no-transform` is load-bearing: without it Next's gzip buffered the
  whole stream (reproduced on the standalone build). A named `ping` every 15 s, a 45 s client watchdog,
  one pending `resync` per slow client; inventory polls every 5 min while live, 30 s otherwise.
  - [ ] Shopping keys are not wired yet (`shopping_list_update` maps to nothing); wire after the shopping
    screen lands.
- **AG4 + CLI receipts (#139):** `kyokki receipt upload [--wait] | status | confirm --all-matched
  [--assign N=ID] [--new N=CATEGORY] [--skip-unmatched]`, and `skills/kyokki/SKILL.md` plus examples
  (every command in them is parse-checked). `--wait` defaults to 2400 s (past the server's 35-minute stale window).
  - [ ] AG7 acceptance (a Hermes run against a staging stack) is still the operator's.
  - [ ] `kyokki stock discard --expired` waits on the agent endpoint (round 2026-10-02-1 A3).
- **Q18-G2 (#142, open):** ComfyUI PNGs replace the rejected SVG drawer; Regenerate; production stays
  off until `COMFYUI_BASE_URL` is set. Review found migrated `ready` rows left without an image (404 on
  every tile), a rename queueing exact-emoji products, a seed race and a stuck busy state. Fixing.
  - **Ruling (planner):** Regenerate is allowed on a `cleared` product (it un-clears), refused for
    exact/cook emoji; a rename uses the automatic gate.
  - [ ] **Operator:** the live ComfyUI check (5 gap products incl. Quark, one Regenerate, 6 images on the
    PR). The sandbox refused the SSH tunnel; allow it, or run it on the workstation.
- Process notes: the planner's spec gave `--wait` 600 s and a 72-name count for a 68-name list (both
  caught in review). A Sonnet session limit stopped four agents overnight; their lenses were re-run.

**Round 2026-10-02-1** (base `1520506`, planned while round 2026-10-01-1's PRs were still open). It is
merged: #144, #147, #148, #149 and #150 (2026-10-02, operator), and it is not yet deployed. Every PR
had a verdict panel and a fix pass; the planner reproduced the top findings at source.
- **Shopping screen (#148, frontier item 5):**
  - a Shopping destination in the rail, grouped urgent / normal / low, with bought items collapsed;
  - quick add, tick with undo, remove, clear bought, and generate from low stock with a dry-run
    preview;
  - one Idempotency-Key per user action, reused on retry.
- **Waste rate and trend on Gone (#150):** the waste rate is discarded ÷ (discarded + finished) by
  events. It covers the window, per category (from 3 events) and 8 ISO weeks in Europe/Helsinki.
  Restored discards are excluded, including after the item is deleted: pairing falls back to
  product, unit and amount; the one ambiguity is documented.
- **Agent discard of expired stock (#147):** `POST /api/stock/discard-expired` gives a dry run,
  idempotency, a broadcast and one undo batch. The answer is built from what was actually discarded
  under the row lock. Stock add stores its idempotency answer in the same commit as the item, before
  broadcasting (Q24).
- **Undo direction (#149):** a correction previews as "Put back" (up) or "Corrected down".
  - [x] Follow-up: the undo types are deduped, canonical in `types/consumption.ts` (#159).
- **Store chain OCR tolerance (#144):** "Lidi" → `lidl`, and "K Citymarket" with the hyphen read as a
  space → `k-group`. A fuzzy substitution counts only for OCR-confusion glyph pairs; insertions and
  deletions count only for patterns of 7+ characters. "PRIIMA PERUNA" no longer matches PRISMA
  (caught in review).
  - [ ] **Operator:** `python -m scripts.rekey_store_chains` (dry run), then
    `--apply lidi-suomi-ky`. Apply requires named keys and flags suspicious exact-rule mappings.
- **Escape:** #141 + #143 together broke a re-analyse test on `main` (each PR was green alone). It
  was fixed by #146.

**Round 2026-10-02-2** (base `ff145fc`). Two lanes were *stacked* on open PRs. Merged 2026-10-02: #151 and
#154; #152, #153 and #155 followed (2026-10-02, operator). Not yet deployed.
- **Home Assistant REST (#154, frontier item 6):** `/api/ha/status|expiring|low-stock|consume|shopping/add`
  under AG1 tokens, with idempotent consume and add, and the YAML in `docs/HOME_ASSISTANT.md`.
  `expiring_within_3_days` excludes already-expired items, which are counted under `expired`
  (caught in review).
- **H27 heuristic parser (#151):** weights with 1-3 decimals; the saving skip is anchored to the
  `-säästö` loyalty form, so products named "…SÄÄSTÖPAKKAUS" are kept. The "skipped line resets the
  product" defect had already been fixed by #131 and is now pinned by a test.
- **Q37b (#153):** a rejected snap now carries the selection model's corrected name
  (live: pesto → "Pesto", butter → "Butter", turkey → "Turkey"). Confirm refuses to re-attach it
  unless the cook types a different name or picks it explicitly. An unchanged accepted correction
  learns an unverified alias (one flaky call cannot teach a verified one).
  - [x] `docs/PRODUCT_RESOLUTION_SPEC.md` describes the rejected/corrected fields (reconcile 2026-10-03).
- **CLI `stock discard --expired` + coded shopping errors (#155):** shopping 404s are
  `AgentError not_found` (create and update); a retried remove is idempotent; the CLI maps a plain 404
  to exit 3.
  - [x] iPad follow-up: `detail.code` and the remove Idempotency-Key (#159).
- **Shopping live updates (#152):** `shopping_list_update` invalidates the shopping list.
- **Process:** CI workflows run only for PRs into `main`. A stacked PR gets real CI after it is
  retargeted *and* receives a push; the planner merged `main` into each to trigger it.
- **Q18-G2 (#142):** merged 2026-10-02 after the live ComfyUI check through an operator-opened
  tunnel (the agent sandbox refuses SSH): 1 of 6 gap products clearly usable, so round 2026-10-02-3
  took up the subjects.

**Round 2026-10-02-3** (base `a73a12d`). Merged 2026-10-03 by the operator: #157 to #162. Not yet
deployed. Each PR had a verdict panel, and #158, #160, #161 and #162 had fix passes. Alembic head
`61f6f69cc22f`.
- **Minimum stock auto-add (#161, frontier item 5, Phase 3):** `services/min_stock.after_stock_decrease`
  runs after any change that lowers stock: iPad consume, agent and HA consume, the scanner, PATCH
  discard or quantity, and bulk discard. It never fails the caller. It runs in its own transaction
  under `GENERATE_LOCK` and reuses AG6's amount rule. An open item for the product, manual or auto
  (matched by product or free-text name), suppresses it. The source is `auto_restock`, and the iPad
  row shows "auto".
  - [ ] Layering: the two crud discard paths call the service (crud → service inversion). Move the
    call up to the endpoints.
  - [ ] Undo of a consume does not retract an auto item it caused (decide whether it should).
- **Watched-folder receipts (#158, frontier item 10):** `RECEIPT_WATCH_DIR` (empty = off),
  `RECEIPT_WATCH_POLL_SECONDS`, `RECEIPT_WATCH_SETTLE_SECONDS`. The worker scans between claims. A
  settled file goes through `receipt_ingest` and then to `processed/`, `duplicates/`, or
  `rejected/` (with a reason file). Each file is isolated, symlinks are skipped, a claim is
  O_EXCL plus replace, and the size cap applies before reading. The mount is on `kyokki-worker`; see
  `docs/DEPLOY.md` "Watched folder".
- **Generated icons show the right food (#160, Q18):** a cached visual description per product
  (`resources/icon_subjects.json`, from `scripts/propose_icon_subjects.py` with an operator review
  step), joined as "Name, description"; operator briefs win. The template composition tuning was
  measured, regressed 3 products for 1 fix, and was reverted. Strict four-way result on 12 gap
  products × 2 seeds: baseline 5/12, final **9/12** (`docs/spikes/q18_subjects/`).
  - [ ] Tomato puree still tiles: give it an operator brief. Mineral water and Leek are unstable on
    one seed in every condition; Regenerate covers them.
- **Display language, phase 1 (#162, frontier item 13):** a per-device English / Suomi choice in
  Settings (`lib/language.ts`). The `product_display_name` table (product, language, name, source
  cook|model) holds the display names, which are not resolution keys. A Finnish name is proposed on
  create (batched, in the background) and by `scripts/backfill_display_names.py`; a cook's name is
  never overwritten; an empty name clears it, and the limit is 100 characters. A merge keeps display
  names (cook beats model). Tiles, item sheets, quick add and the products screen use
  `displayName()`. Receipts stay as printed. The product sheet also edits the minimum stock.
  - [ ] Phase 2: the app's own UI text, plus display names on Gone and shopping rows.
  - [ ] **Operator:** `python -m scripts.backfill_display_names --dry-run`, then the real run.
- **iPad API contract (#159):** `ApiError.code` comes from `detail.code`; the shopping remove sends a
  per-action Idempotency-Key; one undo type.
  - [ ] The shopping page still calls the remove with a bare id; pass the action's key explicitly.
- **Escape:** #142 left `ICON_MODEL`/`ICON_TIMEOUT` in `stack.env.example`, which turned the images
  workflow red on `main`. It was fixed by #157, which adds `ICON_IMAGE_SIZE`.
- **Process:** the Sonnet session limit stopped A3 and A4 mid-pass; both resumed with their work
  intact. The planner misread A3's first sheet (blamed the subjects for regressions the template
  caused); a three-way measurement isolated it.

**Round 2026-10-03-1** (base `03588d1`). Merged 2026-10-03 by the operator: #164 to #168. Not yet
deployed. No migration. Each PR had a verdict; #164 and #168 had fix passes.
- **E-mail receipts (#164, frontier item 10):** `RECEIPT_MAIL_*` (an empty host turns it off; an
  empty `RECEIPT_MAIL_ALLOWED_SENDERS` with a host set gives one ERROR and no scan). The worker polls
  IMAP over TLS on its own timer, with stdlib `imaplib` off the event loop and a 30 s socket
  timeout.
  - Each mail is fetched with `BODY.PEEK[]`, so a mail whose handling fails stays unseen and is
    retried.
  - A PDF part always counts; an image counts only if it has a filename and no Content-ID (inline
    logos and tracking pixels are skipped).
  - A handled mail moves to `PROCESSED_FOLDER` (MOVE, or COPY plus `UID EXPUNGE` with UIDPLUS).
    Refused senders and mails with no attachment are only marked seen.
  - See `docs/DEPLOY.md` "E-mail receipts". HTML-only e-receipts are not read.
- **Run-out forecast (#165, Phase 3 consumption learning):** `services/runout.py` computes a rate
  from consume events only (an undo deletes its rows), over 60 days from the first consume, with a
  7-day minimum span. It needs at least 3 events on at least 2 days. It reports `runs_out_on`,
  `days_left` and `expires_first`. It is served at `GET /api/stock/runout?within_days=N`,
  `GET /api/ha/runout` and `kyokki stock runout`.
  - [x] Low: one query per product; the rate is diluted after a long out-of-stock gap (#178,
    round 2026-10-04-1).
- **Telegram hygiene (#166, H47):** a run of 409s on `getUpdates` lasting 60 s or more gives one
  ERROR and exit code 3. `failure_text` only classifies and never echoes internals. DEPLOY
  documents a separate dev token. With two pollers both may exit; the homelab one restarts.
- **Min-stock follow-ups (#167):** the PATCH and bulk-discard paths run the min-stock check from
  the endpoint (crud no longer imports `min_stock`). Undo takes back an open, untouched
  `auto_restock` item the undone batch caused, once stock is back at the minimum.
  - [x] (#180, round 2026-10-04-1) The wider crud → service inversion: `crud/inventory_item.py` and `crud/product_master.py`
    import `item_status`, `units`, `product_names` and `storage` (the spec's grep acceptance was a
    planner miss).
- **Display language phase 2 (#168, frontier item 13):** `lib/i18n` (`fi` is typed against `en`,
  with no dependency) and `useT()`; `<html lang>` follows the choice. The shell, fridge, stock
  sheets, Shopping, Gone, Settings and the text libs (dates, gone, staleness, undo, stock, fridge)
  are in Finnish. Gone and shopping rows show display names, and a cook-typed shopping name is
  kept. The shopping page's remove sends its key.
  - [ ] Phase 3: the products, receipt and scan screens; `app/area/**` and `fridge-mocks` still
    read the English constants.
  - [x] (now in `reviews/FI3-finnish-wording.md`) **Operator wording pass:** "Autom.", "Heitä pois", "Komero" (location) vs "Kuivamuona"
    (area), "Heitit pois X/Y asiaa", "Kastikkeet", "Liha ja kala".
- **Held:** ~~the Android share target and PWA camera scanning need a secure context~~ (HTTPS was
  already live; share target done in #185, camera scanning now waits on DEC-7 only); meal sections (frontier 14) need the operator's call; the
  Tomato puree icon brief needs a tunnel session.
- **Process:** the planner's spec missed ownership of the text libs (#168 F1) and wrote a crud
  grep acceptance that was already false (#167).

**Deploy 2026-10-03 and follow-ups** (operator, with the planner):
- Rounds 2026-10-02-3 and 2026-10-03-1 were deployed. `kyokki-migrate` applies migrations
  automatically on every deploy.
- The display names were backfilled (72). The icons were backfilled (50, ComfyUI reached through
  the gateway with `LLM_API_KEY`, after a cold start). #170 added visual subjects for 36 gap
  products (90 cached).
- **Operator ruling:** promoting generated icons to canonical ones is an in-app feature of the
  develop build. The current icons are not hand-fixed or bulk-exported.

**Round 2026-10-03-2** (base `dd0f1e2`): #171, the canonical icon library.
- `resources/icon_library/` holds the PNGs and `index.json`. The precedence is cook or exact emoji
  > library > generated, and a library icon has `icon_seed` NULL.
- `export_icon_library.py` exports from a deployment (GET only); `backfill_icons --library-only`
  applies the library. See `docs/icon_library/README.md`.

**Round 2026-10-03-3** (base `1280300`). Merged 2026-10-03: #172 to #175. Migration
`c9a51b6756c1`.
- **Icon curation (#175):**
  - with `ICON_CURATION_ENABLED`, the product sheet has "Keep as canonical"
    (`icon_canonical_at`); a new image or a clear removes the mark;
  - Settings has "Canonical icons" with **Download bundle** (`/api/icon-library/bundle.zip`);
  - `scripts/apply_icon_bundle.py` merges the bundle into the repo library;
  - Regenerate is hidden when an emoji wins.
- **Run-out list (#172):** `include_out` (default false) and HA `out_count`, after the production
  finding of 28 out items and 1 forecast.
- **Finnish names (#173):**
  - a rename re-proposes a model name (a cook name is kept);
  - the prompt carries up to 3 printed receipt aliases;
  - `backfill_display_names --refresh-model`.
- **Finnish phase 3 (#174):** the receipt flow, scan, area and ProductSearch.
  - [x] Phase 4: the products screen and `ProductEditSheet` (#179, round 2026-10-04-1).
  - [x] (now in `reviews/FI3-finnish-wording.md`) Wording pass: "kpl", "Kotitaloustuote", "arvio"/"tiedossa", "luettu mallilla", plus the
    earlier list.
- **Process:** two planner misses on shared components. ProductSearch is used by QuickAddSheet
  (#174 F1), and the text libs were missing from #168's ownership. Check the importers of a granted
  component before splitting ownership.

**Round 2026-10-04-1** (base `1fc6043`). Merged 2026-10-04 by the operator: #178 to #180. Deployed
2026-10-04 (`9842aa0`). No migration. No verdict panels this round (straight from executor to merge).
- **Finnish phase 4 (#179, frontier item 13):** `app/products/page.tsx`, `ProductEditSheet` and
  `ProductNamesList` use `useT()` (`products` and `productSheet` namespaces). English is byte-identical;
  unit labels read kpl/tl/rkl in Finnish. Operator on the iPad: "Suomi works".
  - [x] (now in `reviews/FI3-finnish-wording.md`) Wording pass: the PR body's "Wording to check" list, plus the earlier lists.
  - [ ] Some model-proposed Finnish display names are poor (operator, 2026-10-04). The cook can fix
    one on the product sheet; a bulk review or `backfill_display_names --refresh-model` is the
    operator's call.
  - Note: the English "shelf lives" toast says "lives" even for 1; kept to stay byte-identical.
- **Run-out forecast (#178):** the span counts only days with at least one item in stock
  (`created_at`, discard/restore log rows, `consumed_at`); in stock but unused still dilutes. If a
  consume event falls on a day with no item in stock, that product keeps the calendar span.
  `forecast()` runs a fixed number of statements regardless of product count. Production after deploy: 63 rows,
  4 forecasts, 30 insufficient history, 29 out.
- **crud imports no services (#180):** pure rules live in `app/domain/` (`units`, `item_status`,
  `storage`, `product_names.normalize_product_name`); `product_name` table queries in
  `crud/product_name.py`. The `app.services.*` modules are re-export shims, so no importer changed.
  `tests/test_layering.py` fails on any `app.services` import under `app/crud` and on
  services/crud/api imports under `app/domain`. Logger name for name learning is now
  `app.crud.product_name`.
  - [x] (#183, round 2026-10-04-2) Optional: move importers off the shims and delete them; `app.schemas.category` still imports
    `app.services.storage`.
- **Ratio:** 1 forward : 2 maintenance. A1 held the shared i18n files, so no second frontend lane
  could run; the other forward items wait on HTTPS, meal sections, AG0 and DEC-7/8/9.
- **Environment:** the workspace reboot dropped PostgreSQL and Redis from the container; the
  planner reinstalled `postgresql-16` and `redis-server`. Docker is still absent.

**Round 2026-10-04-2** (base `e84646e`). Merged 2026-10-05 by the operator: #183 to #186 (and the
handoff #182). Not yet deployed. No migration, no new setting.
- **Android share target (#185, frontier item 10):** `manifest.ts` declares a `share_target`
  (POST multipart, file field `receipts`, images and PDF) to `POST /api/receipts/share`. Each file
  goes through `ingest_receipt_file` like `/scan`; an unsupported or oversized file is skipped and
  logged (type and size only). Answer 303: one accepted → `/receipt/{id}`, several → `/receipts`,
  none → `/scan?shared=failed`. A duplicate counts as accepted. The share passes the Next
  middleware, so the proxy token applies. Next 14's manifest type has the wrong `share_target`
  shape, so `manifest.ts` declares the W3C one locally.
  - [ ] **ON HOLD (operator, 2026-10-06): the Android workstream is paused until the operator
    re-initiates it.** Deployed but unverified on a phone. Do not plan Android work or this check.
    When resumed: install the PWA on the Android phone from the HTTPS host and share one photo, two
    files, and a non-receipt; expect the three landings above.
- **Several receipts per upload (#184, frontier item 8):** `/scan` takes `multiple`; uploads run one
  at a time with store and date applied to all; 409 counts as done; a failure keeps the page with a
  per-file result list. `?shared=failed` shows a note. One file behaves as before.
  - [x] (now in `reviews/FI3-finnish-wording.md`) Wording pass: the new `scan` keys (`uploadMany`, `manyHint`, `progress`, `results`,
    `resultUploaded`, `resultExisting`, `resultFailed`, `allReceipts`, `sharedFailed`).
- **Shims removed (#183):** `app.services.{units,item_status,storage,product_names}` are gone;
  importers use `app.domain.*` and `app.crud.product_name`. `tests/test_layering.py` fails if one
  returns. `tests/domain/test_reexports.py` (shim-only) deleted; `test_storage`/`test_units` moved
  to `tests/domain/`. Planner fix-up c04c720: 10 comments that named the deleted paths.
- **Flaky test (#186):** three two-product stubs in `tests/services/test_display_names.py` answered
  by position while `_pending_products` has no ORDER BY; they now answer by name. Production was
  checked and is correct (names and answers come from the same row list). Found when #183's CI
  failed once.
- **Ratio:** 2 forward : 2 maintenance (one maintenance PR found in review). Camera scanning
  (DEC-7), meal sections, AG5 recipes and H35/H22 (DEC-8/9) stay operator-gated; H44 needs a round
  of its own.
- **Process:** the planner cannot run `gh pr merge` (denied), so the operator merges.

**Core-loop audit (2026-10-05, operator ask: "any tasks pending from the core functionalities?").**
Telegram is the operator's main input. Checked against source at `d6ec2a7`; each step works end to
end on the iPad. Stale boxes found already done in code: `RECEIPT_STALE_MINUTES` derivation, the
"Lidi" chain misread, Q37b, piece-weight correction, undo vs auto shopping item, undo direction,
shopping live keys, shopping remove keys, Q24 idempotency order. Open, as new items (planner IDs):
- [ ] **CL1 (M) Confirm from Telegram.** The bot only queues and says "Review it on the iPad"
  (`telegram_bot/messages.py:23`). Inline buttons "Confirm matched" / "Review", reusing the CLI's
  all-matched confirm (`cli/kyokki/cli.py`); the summary lists unmatched lines.
- [x] (#190, round 2026-10-06-1) **CL2 (M) Restocking closes shopping items.** Receipt confirm, quick add and `stock/add` never
  touch the shopping list (`services/receipt_confirm.py`, `quick_add.py`, `stock.py`), so bought
  items stay on it. Mark matching open items bought (auto-restock ones included).
- [x] (#192, round 2026-10-06-2) **CL3 (M) Telegram shopping and consume.** `/list`, `/add <name>`, `/ate <name>` on the
  existing name-based consume (agent/HA).
- [ ] **CL4 (L) Learned catalog → canonical in the repo**, like the icon bundle: products with
  shelf lives and piece weights, receipt aliases per chain, cook names, display names, non-food
  names; an export from Settings, an apply script, and a seed loader for a fresh install. Only
  icons have this today (`scripts/apply_icon_bundle.py`; `resources/icon_library/index.json` is
  still empty). Needs a short design first (what is canonical vs per-household).
- [x] (#188, round 2026-10-06-1) **CL5 (S-M) Bot replies survive restarts and cover every source.** The receipt→message map
  is in memory (`telegram_bot/notifier.py`); e-mail and folder receipts never notify; no review link
  (needs a public URL setting).
- [x] (#193, round 2026-10-06-2) **CL6 (M) Run-out forecast feeds shopping** (`generate` knows only `low_stock`) and gets an
  iPad view; then stock adds become undoable (`services/undo.py`).
- [x] (#194, round 2026-10-06-2; no winner, see the round block) **Q18-S2 (M) Icon style spike, operator-approved for the next round (2026-10-06).** Operator: generated
  icons are "ugly and lazy"; "red bell pepper" renders as a blank red silhouette. Cause (planner, from
  `services/icon_workflow.py`): the `flat` trigger at 0.75 plus "simple flat icon" asks for minimalism; the
  negative prompt does not exclude silhouettes or line art; the IP-Adapter reference slot (nodes 9-11) is
  never used (`product_icons.py:389` passes none). Spike: render the known failures (red bell pepper,
  Quark, Tomato puree, Fish fingers, Canned tuna, Karelian pasty, plus a few) x 3 setups - today's;
  `emoji` trigger ~0.4 with "glossy, soft gradient shading, highlight, full colour" and a negative adding
  "silhouette, monochrome, outline, line art, flat colour"; the same plus IP-Adapter **style transfer** from
  a style board of Microsoft Fluent Emoji 3D images (MIT, close to the Apple look; not Apple's own art) - 2
  seeds each, a contact sheet for the operator. "No faces" stays. The winner is wired into
  `build_icon_workflow` in the round after, only if it wins on the sheet (the operator's measurement
  rule). Supersedes the 2026-09-30 "Flat" ruling only if chosen. One render at a time on `a4.comfyui`
  through the gateway.
- [ ] **CL8 (M-L, high) No fuzzy identity; a wrong merge must be undoable (operator, 2026-10-06).**
  Operator: "Get rid of fuzzy matching. Karelian stew / karjalan paisti should not match to Karelian
  pie / karjalanpiirakka. When you have a mismatch and it merges, it is almost impossible to revert
  the match, as editing the item originating from the stew edits the pies and vice versa. Horrible."
  Two parts:
  1. **No near-miss joins.** `PRODUCT_RESOLUTION_SPEC.md` already says identity is a key, not a
     score, and `rapidfuzz` use left is only OCR line alignment (`receipt_processing.py:181`)
     and an unused `matching_service` matcher. The remaining near-miss paths to audit and close:
     trigram candidates offered to the model (`product_resolution.py` ~126-200,
     `product_selection.py`), whose pick then becomes the product; Q37 generic-name snapping
     (`product_resolution.py` ~338-360, `receipt_confirm.py:135`); name lookups by candidates
     (`product_lookup.candidates_for`, used by CLI/HA/bot only to *suggest*). Rule to enforce: a line
     joins an existing product only on an exact key (normalised canonical name, a cook/learned name,
     or a verified printed alias); otherwise it is a new product or an explicit cook choice on the
     review screen. Test: "Karjalan paisti" / "Karelian stew" never resolves to "Karelian pie".
  2. **Un-merge.** An item must be movable to another or a new product from the item sheet ("This is
     not X"): the item (and, optionally, the printed alias / learned name that caused it, which
     must be forgotten so the next receipt does not re-join) moves, and the old product's learned
     shelf life is recomputed without it. Today only merge exists (`POST /products/{id}/merge`) and
     names can be removed (`ProductNamesList`), but an item cannot leave its product.
  Production trace (2026-10-06, read-only): `KARJALANPAISTI` got generic name "Karelian pie" from
  extraction and was `selected` onto the pie product `14edd43e`; the cook then renamed that product
  "Karelian stew", so the rice pies (`VUOKSEN RIISIPIIRAKKA`, 30.9 and 6.10) on it now read as stew.
  **Design: `docs/PRODUCT_IDENTITY_SPEC.md`** (root-cause map P1-P9, one decision point with exact
  keys K1-K4, provenance per join, split / undo split / un-merge, migration, audit, lanes L0-L4, six
  operator decisions).
- **Operator rulings these need:** does ticking a shopping item "bought" add stock, or does the
  receipt cover it (`mark_purchased` only flips the flag today)? May the bot confirm all matched
  lines without a look at the iPad? For CL4, is the canonical catalog shared defaults (shipped to
  any install) or this household's backup?

**Round 2026-10-06-1** (base `d6ec2a7`). Merged 2026-10-06 by the operator: #188 to #190 (and #187).
Not yet deployed. Migration `d8f3a61c2b57` (`telegram_receipt_message`); new setting
`KYOKKI_PUBLIC_URL`.
- **CL7 (new, operator report 2026-10-06), done in #189:** a bell-pepper date edit learned 28 days but
  the screen showed 21. The PATCH never broadcast `product_update` and the iPad never refetched the
  product. Now `PATCH /api/inventory/{id}` answers `learned_shelf_life {product_id, old_days,
  new_days}` (a PATCH-only response model), broadcasts `product_update` when learned, and the sheet
  says "{name} now keeps N days" or "Date saved for this item only" (opened / in the freezer / no
  purchase date). Opened items still teach nothing (the "pieces do not open" option is the
  operator's call).
  - [x] (now in `reviews/FI3-finnish-wording.md`) Wording pass: the new `inventory.itemEdit` keys.
- **CL2, #190:** receipt confirm, quick add and agent `stock/add` mark every open shopping row of the
  product purchased (`min_stock.after_stock_increase`, own transaction, never raises, one
  `shopping_list_update` "purchased" per row). Free text untouched; replays do nothing.
- **CL5, #188:** `telegram_receipt_message` holds which chat is owed which result; a restart no
  longer loses an edit. Receipts from e-mail and the folder created after the bot started post to
  every allowed chat. `KYOKKI_PUBLIC_URL` (in `docker-compose.prod.yml` via planner fix-up 9c4c2c4)
  adds `/receipt/<id>` links.
  - [ ] Low: receipts uploaded on the iPad (`/scan`, share target) also post to Telegram; a chat that
    keeps rejecting is retried every poll (~3 s) with a WARNING. Change if the operator minds.
  - [ ] **Operator:** set `KYOKKI_PUBLIC_URL=https://kyokki.lan.tuomovendelin.fi` in the homelab
    `.env` before deploying.
  - Note: the only-head migration test moved to the new revision's test (the repo's hand-off pattern).
- **Ratio:** 3 forward : 0 maintenance. CL1/CL4 wait on rulings; CL3 waited on `telegram_bot/**`
  (free now); CL6 waited on the shopping service (free now).
- **Process:** a combined merge of the three branches was tested before the operator merged
  (343 overlapping tests green); the planned `inventory.py` region split merged cleanly.

**Round 2026-10-06-2** (base `d30cfa3`). Merged 2026-10-06 by the operator: #191 to #194.
**Deployed 2026-10-06** with rounds 2026-10-04-2 and 2026-10-06-1 (`3f27f98`; planner verified read-only:
health ok; the share target, `runout` source and `learned_shelf_life` are served). No migration
this round (`d8f3a61c2b57` from 2026-10-06-1 applied with the deploy).
- **CL3, #192:** the bot answers `/list`, `/add <name> [amount] [unit]` (linked to a product only on an
  exact name; else free text), `/bought <n|name>` (refuses a stale number), `/used <name> [amount]
  [unit]` (via `ha.consume_by_name`; broadcasts and the min-stock check as the HA endpoints do),
  `/help`. English replies; the cook's text is never logged.
- **CL6, #193:** generate source `runout` (forecast runs out within 7 days, or ran out after regular
  use; `reorder_quantity` or a week at the rate, rounded up to whole units); low stock wins when both
  pick a product. The Generate sheet (now "Generate shopping list" / "Luo ostoslista", planner
  fix-up 4923ffb) has both toggles on by default and dates the run-out lines.
  - [x] (now in `reviews/FI3-finnish-wording.md`) Wording pass: the new `shopping.generate` keys.
- **Q18-S2, #194 (measurement):** 78 renders, 12 products x {S0 today, S1 emoji-shaded prompt, S2 S1 +
  Fluent 3D style board} x 2 seeds (`docs/spikes/q18_s2/`). **No winner.** S1 has the catalog look
  when it draws one object (Quark, Leek, Cottage cheese, Mineral water) but tiles 14/24 and brings
  faces back 5/24; S2's 3x3 board leaks other foods and pastel colours; S0 tiles 5/24 and reproduced
  the red-silhouette pepper. "Flat" stands.
  - [ ] **Q18-S3 (proposed, operator to approve):** S1 + anti-tiling negative terms ("pattern,
    seamless, repeated, multiple, many, wallpaper, sticker sheet"), a stronger face weight, emoji
    ~0.3; a **single-object** Fluent reference per category instead of the grid; 3 seeds and a
    vision-model pick (one object, no face, right subject).
- **CL8 design** landed in #191: `docs/PRODUCT_IDENTITY_SPEC.md` (production trace of the Karelian
  stew / rice pie join, P1-P9, exact keys, provenance, split/undo/un-merge, lanes L0-L4, six operator
  decisions, still open).
- **Ratio:** 2 forward : 1 maintenance (the spike).

**Round 2026-10-06-3** (base `3f27f98`). Merged and **deployed 2026-10-07** (`0daf92f`): #196 to #198.
Migration `e2a9c4f71b38` (`product_reassignment`; `inventory_item.receipt_line_id`, `join_source`,
`join_key`, the last two not yet written). Planner verified read-only: health ok, `/sources` and the
audit answer.
- **CL8 split (#198 API, #197 iPad):** `GET /products/{id}/sources`, `POST /products/{id}/split`,
  `POST /products/reassignments/{id}/undo`; "This is not X…" on the item sheet, a Sources list on the
  product sheet, Undo in the toast. A split moves items and their consumption logs, re-points (or
  creates) the cook-verified alias of the moved printed name at its chain, forgets model names from
  the moved lines, re-learns both shelf lives, seeds a new product from the line's estimates, and
  records everything for an exact undo. **Used in production 2026-10-07:** the operator moved the
  rice pies to a new "Karjalan piirakka" (`6ffa991c`); "Karelian stew" keeps only `KARJALANPAISTI`.
  - [ ] **CL8-S1 (S), ready, [`docs/items/CL8-S1.md`](items/CL8-S1.md).** `name_exists` also fires
    when the new name is a non-canonical name of the *source* (a renamed product keeps its old
    name); it should move that name to the new product instead.
  - [ ] Low: a split forgets matching model names even when items staying on the source share them.
  - [ ] Later: un-merge (merge does not record a reassignment yet).
- **CL8 audit (#196):** `GET /api/audit/product-joins`. Production 2026-10-07: 5 products flagged,
  0 model names, 3 unverified aliases. For the operator to review:
  - Rice cake: one `VUOKSEN RIISIPIIRAKKA` (2026-10-01, used up) is still on Rice cake — split it to
    "Karjalan piirakka" if the history matters;
  - Rye bread: `OULULAINEN REISSUMIES` / `VAASAN RUISPALAT` (generic "Rye crispbread") with
    `RUISPALAT OHUT HERKKU`;
  - Cold cuts: `KARTANON KALKKUNALEIKE` (turkey) with `KULTABROILERI` (chicken);
  - Apple (Granny Smith + red, likely fine); Oat drink (barista + plain, the operator's call).
- **CL8 rulings (operator, 2026-10-07):** suggestions unticked + "Accept all"; other-chain aliases
  suggest only; rename asks about keeping the old name; the catalog block stays as a hint only.
  L1 (exact keys) is unblocked; until it lands, new wrong joins can still happen but can be split.

**Fix #200 (2026-10-07, operator bug report), merged, not deployed:** iPad sheets froze and touches
scrolled the page behind (iOS ignores `body { overflow: hidden }`): `BottomSheet` now shares one
ref-counted body lock pinned with `position: fixed`, the backdrop blocks touchmove, the scroll area
contains overscroll; the emoji picker no longer re-renders on every keystroke. Edits looked unsaved:
`ProductEditSheet` seeded its fields from the list row captured at open (5-min cache); it now follows
the freshest product, and a save writes into the cached lists.
  - [ ] **Operator, on the iPad after deploy:** drag on the dim area and past the sheet's ends (page
    stays still); close (page where it was); keyboard open (sheet usable); save then reopen (new
    value shows).
- **Ratio:** 2 forward : 1 maintenance (audit).

#### Operator visual notes — the fridge scene (2026-10-18)

Merged 2026-10-20 (#206); the boxes stay open until the operator has seen it on the iPad (OP1).

One increment, one frontend lane (`feat/q40-q42-fridge-scene`). All three touch only the Cielo
drawing, `components/fridge/CieloFridge.tsx` (with `parts.tsx`) and the `--fridge-*` tokens in
`app/globals.css`, so they go together. The `AreaSpot` boxes must not move. Acceptance is the
operator looking at it on the iPad in light and dark themes (the measurement rule). Unit tests cover
which parts exist, not colours.
- [ ] **Q40 (S) The fridge is bluer.** Operator: "too grey". `--fridge-frame` `191 224 241` and
  `--fridge-frame-edge` `150 196 219` (light), `94 127 147` / `70 101 121` (both dark blocks) read
  as grey-blue. Raise the saturation and keep the lightness so the white "Kyokki" mark and the gloss
  still read. Change the light and both dark blocks together. Check that the freezer `ICE` tint
  (`#e1f0f8`) still sits right against the new frame.
- [ ] **Q41 (S-M) The larder becomes a wooden shelf.** Operator: the shelf on the right "needs
  wooden vertical beams/segments so that it looks like a wooden shelf". Today it is a painted
  cupboard (`LARDER` fill, x 618-770, y 356-774) with three wood shelf boards. Add wood uprights
  (`fill-fridge-wood stroke-fridge-wood-edge`): the two sides as posts, and segment dividers if they
  do not cut through the pantry, sauces or spices spots or Other's crate. The top board (y 342) and
  the shelf boards join the posts.
- [ ] **Q42 (S-M) A monstera instead of the window (supersedes Q30).** Operator: no window above the
  shelf; a *Monstera deliciosa* stands on top of it. Remove `LivingWindow` and its tests. Delete
  `lib/sky.ts` (and its tests) if nothing else imports it (today only `CieloFridge.tsx` does). Draw the
  plant as SVG in the scene's style (not an emoji or a generated icon): a pot on the larder top,
  split, fenestrated leaves rising into the space where the window was (y ~24-342), with tints for
  the dark theme. The bread basket stays on top (Q23): put the pot beside it or behind it, and keep
  the bread readable. `data-part="plant"`, decoration only (`aria-hidden`, like the rest of the
  drawing).

#### Operator report — a new name that already exists (2026-10-30)

Approving a receipt whose `new` line name already belongs to a product answers `409 name_exists`
and stops the approval. Operator: "When there is an existing name match, the system needs to
gracefully just match and merge. Currently it gives an error upon receipt approval 'there already
exist, merge manually' … It needs to just work." The quoted error is the operator's paraphrase;
the shipped row renders `{name} already exists —` with `Use {name}` / `or rename`.

That 409 is the confirm contract `docs/PRODUCT_IDENTITY_SPEC.md` records ("A `new` name equal to an
existing key answers 409 …"), implemented with CL8 L1 (#207). It closes the confirm's
served-generic-name join (P4/P9), not the model-pick and rename path behind the stew/rice-pie
incident. The 2026-10-07 Rulings list does not carry the 409 text, but decision 6 (exact keys) is
the rule it enforces. **The operator asks to amend that contract, and the choice is theirs.** This
row is operator-gated: no code before the ruling is written into the spec. Provenance: a Lidl
receipt re-sent as a screenshot (Lidl's export quality is with their support); reading it is not
what fails here.

- [x] **Q43, ruled 2026-12-14: (A) join the product that owns the name.** No 409 and no question. Built
  in **RV1** ([`items/RV1.md`](items/RV1.md)), which carries the reproduction and the provenance rules.

---

#### Receipt photos: enlargement and the vision re-read (2026-10-31, #208)

A Telegram photo of a Lidl receipt reached MinerU at 289x1280 (the bot takes the largest
compressed size, long side 1280) and came back as invented words (`Lid1 Suont Ky
Esooo-Harakallto`); the model answered with no products and the receipt completed on eight junk
heuristic rows. Two changes, both in the worker's read path:

- images narrower than `MINERU_UPSCALE_BELOW_WIDTH` (1000 px) are enlarged 1.25-3x (LANCZOS, JPEG
  q95) before MinerU, and the vision read gets the same prepared bytes; enlargement can never fail
  a receipt (decode, resize, bomb, OOM and encode failures send the original), a factor below
  1.25x is skipped, the result is capped at 40 MP, and a re-encoded part is renamed `.jpg`;
- when the model's own answer has no products, an image is read again by the vision model; PDFs
  are not, and a failed or empty second read keeps the text read.

The stale window follows the fourth call: 35 minutes (see Decisions Log). Measured on the
deployed photo: 867x3840 from 289x1280, OCR 1.4 s against ~0.9 s at the original size. The R4 bar
is end-to-end and is not measured here.

---

## Phase 1: MVP
**Goal:** Receipt scanning → inventory tracking → consumption logging  
**Duration:** 4-6 weeks

### Infrastructure
- [x] Docker Compose (api, frontend, postgres, redis) — ✅ dev + `docker-compose.prod.yml`; Celery removed in MVP-F2; Traefik deferred
- [ ] Traefik SSL config
- [ ] MinerU OCR connectivity test
- [x] Basic CI (lint, type check, tests) — ✅ `.github/workflows/`; backend job green since PR #24 (MVP-F1)

### Database
- [x] PostgreSQL schema (see ARCHITECTURE.md) — ✅ All 7 models complete
- [x] Alembic migrations — ✅ Initial migration applied (c943e915cf61)
- [x] Seed data: categories with default expiry days — ✅ 12 categories seeded

### Backend API
- [x] FastAPI project structure — ✅ Complete with routing, config, logging
- [x] Inventory CRUD + consume endpoint — ✅ 6 endpoints, 21 tests (PR #4)
- [x] Products CRUD + barcode lookup — ✅ 6 endpoints, 15 tests (PR #3)
- [x] Receipt upload + status endpoints — ✅ 3 endpoints, 14 tests (PR #5)
- [x] WebSocket for real-time updates — ✅ /api/ws endpoint with Redis pub/sub (Sprint 3B+)
- [x] Health check — ✅ Implemented with tests

### Receipt Pipeline
- [x] MinerU OCR integration — ✅ pdfplumber + MinerU API (Sprint 3A)
- [x] Language-agnostic LLM extraction — ✅ vLLM with structured output (Sprint 3A)
- [x] Fuzzy product matching (RapidFuzz) — ✅ WRatio scorer with confidence levels (Sprint 3B)
- [ ] Background processing — FastAPI `BackgroundTasks` in **MVP-R3**; Celery removed in **MVP-F2**
- [x] WebSocket status broadcasts — ✅ Receipt & inventory updates (Sprint 3B+)

### Frontend (iPad PWA)
- [x] Next.js 14 setup (App Router, TypeScript, Tailwind, Jest/RTL)
- [x] Core UI components (Button, Card, Badge, Skeleton)
- [x] Inventory API client + useInventory hook
- [x] ExpiryBadge, QuantityBar, InventoryItemCard components
- [x] InventoryList component (Increment 1.6)
- [x] Main page integration (Increment 1.7) — ✅ PR #22
- [ ] Consumption flow — **MVP-C1, MVP-C2**
- [ ] Receipt capture, review, confirm — **MVP-R1…R8**
- [x] PWA manifest / Home Screen — **MVP-P1, MVP-P2**; offline deferred (needs TLS first)

---

## Phase 2: Enhanced Input & Shopping
**Goal:** More input methods, shopping list  
**Duration:** 3-4 weeks

### Barcode Scanner API ✅ (PR #16, #20, #21)
- [x] OFF barcode lookup with product auto-create
- [x] Scanner API: `POST /api/scanner/scan` (add/consume/lookup modes)
- [x] Per-station and global mode management (Redis)
- [x] OFF unit/quantity parsing, duplicate guard, CORS config
- [ ] iPad PWA camera scanning frontend (QuaggaJS/ZXing)
- [ ] Raspberry Pi USB scanner station (Python service + evdev)

### GS1 DataMatrix Parser
- [ ] Parse AIs: expiry (AI 17), batch (AI 10), weight (AI 310x)
- [ ] Integration with scanner API for accurate expiry dates

### GS1 DataMatrix Scanning
- [ ] Parse GS1 Application Identifiers
- [ ] Extract expiry date (AI 17), batch (AI 10), weight (AI 310x)
- [ ] Use scanned expiry directly (no estimation)

### Multi-Receipt Batch Processing
- [x] Queue multiple receipt images before processing (#184: several files per upload, each its own receipt)
- [ ] Persist queue across app restarts
- [ ] Consolidated review screen
- [ ] Per-receipt metadata (store, date)

### Shopping List
- [ ] Shopping list table + API endpoints
- [ ] Manual add (product search or free text)
- [ ] Priority flags: Urgent / Normal / Low
- [ ] Mark purchased → optionally add to inventory
- [ ] Urgent items always at top

### Home Assistant Integration (REST API)
- [ ] `GET /api/ha/status` — aggregated stats for HA sensors
- [ ] `GET /api/ha/expiring` — list expiring items
- [ ] `POST /api/ha/consume` — consume by name (voice assistant)
- [ ] Documentation with HA config examples
- [ ] See: [HOME_ASSISTANT_SPEC.md](./HOME_ASSISTANT_SPEC.md), [home_assistant_TODO.md](./home_assistant_TODO.md)

---

## Phase 3: Intelligence
**Goal:** Auto-replenishment, sync recovery, analytics  
**Duration:** 3-4 weeks

### Minimum Stock & Auto-Shopping
- [x] Per-product min_stock_quantity threshold (editable on the product sheet, #162)
- [x] Check stock after consumption events (#161)
- [x] Auto-add to shopping list when below threshold (#161)
- [x] Distinct visual for auto-added items (#161)

### Sync Recovery
- [x] "Mark as Gone" — MVP-S4 edit sheet (button, not a swipe)
- [ ] "Clear All Expired" batch action
- [x] Quick quantity adjustment UI — MVP-S4 edit sheet
- [x] "Just Bought" manual add flow — MVP-S3 Quick Add

### Consumption Learning
- [ ] Track consumption patterns by product + context
- [ ] Suggest frequently-used items
- [x] Predict when products will run out (#165)

### Analytics
- [ ] Consumption trends
- [ ] Waste tracking (discarded items)
- [ ] Expiry compliance rate

---

## Phase 4: Future
- [ ] Home Assistant HACS integration (native HA custom component)
- [ ] Recipe integration
- [ ] Meal planning
- [ ] Multi-user support
- [ ] Home Assistant integration
- [ ] Voice input

---

## Current Sprint

### 🚧 Sprint 5: MVP on the iPad (IN PROGRESS, started 2026-09-13)
Scope = the MVP increment plan above, waves 1–6. Nothing from "Post-MVP frontier" enters.
- Wave 1: [x] F1 (PR #24; operator rotation + history purge still open)  [x] F2 (PR #26; homelab verification pending)  [x] R0 (passed 2026-09-14, `muse-glimmer`)
- Decisions: [x] DEC-1 (`dl|tsp|tbsp|g|pcs`)  [x] DEC-2 (JSON number)  [x] DEC-3 (same-origin rewrite, shipped in F2)  [x] DEC-4 (not needed, R0 passed)
- Wave 2: [x] S1 (PR #27)  [x] R1a (PR #32)  [x] R1b (PR #34)  [x] U1 (PR #35)  [x] R2 (PR #37)  [x] C1 (PR #28)  [x] C2 (PR #29)
- Wave 3: [x] S2 (PR #30)  [x] T1 (PR #36)  [x] S3 (PR #39)  [x] S4 (PR #41)  [x] R3 (PR #38)  [x] R3b (PR #42)  [ ] R4 (measurable now; needs 5 real receipts)
- Wave 4: [x] R5 (PR #45)  [x] R6 (PR #46)  [x] R7 (PR #45)  [x] R8 (PR #46)
- Wave 5: [x] P1 (PR #46)  [x] P2 (PR #47)
- Friction Q1-Q6: [x] Q2/Q3/Q6 (PR #48)  [x] Q4/Q5 (PR #49)  [x] Q1 (PR #50)  [ ] product editor (now H18)
- Reviews 2026-09-17: five reports under `docs/reviews/`, hardening track H0-H4 added above, `docs/PRODUCT_RESOLUTION_SPEC.md` written
- Hardening H0 (before P3): [x] H01 (PR #52)  [x] H02 (PR #52)  [x] H03  [x] H04  [x] H05  [x] H06  [x] H07  [x] H08 — H01/H02 merged; H03-H08 in PRs #53-#56, all opened 2026-09-18
- Decisions: [x] DEC-5 access (AG1 tokens, 2026-09-25)  [ ] DEC-6 Next.js  [ ] DEC-7 scanner  [ ] DEC-8 retention  [ ] DEC-9 categories  [x] DEC-10 freezer expiry (Q12, #74)
- Wave 6: [ ] P3 acceptance (with H0)
- Hardening H1 resolution: [x] H11 (PR #57)  [x] H12 (#58)  [x] H13 (#59)  [x] H14 (#60)  [x] H15 (#62)  [x] H16 (#61)  [x] H17 (#63)  [x] H18 (#64) — wave H1 complete
- Friction Q7-Q10: [x] Q7 (PR #66)  [x] Q8 (#67)  [x] Q9+Q10 (#68) - the first real receipt
- Friction Q11: [x] shelf-life provenance + catalog estimates (#70)  [x] products screen (#71, landed on main by #72)
- Friction Q12: [x] a correction reaches the food (#73)  [x] the freezer clock, DEC-10 (#74)
- Hardening H2 (started early, operator call 2026-09-20): [x] H23 (PR #75)  [x] H24 (#76)  [x] H25  [ ] H21  [ ] H22 (DEC-9)  [ ] H26  [ ] H27  [ ] H28
- Daily loop: [x] Undo on Mark as gone (PR #77)  [x] the expired shelf + bulk discard/restore (#78)  [x] one-tap consume + general undo (operator trial)  [x] the Gone screen (waste visible, kept for metrics)
- Hardening H4: [x] H46 consumption history  [x] H45 status surface  [ ] H41 (DEC-7)  [ ] H42  [ ] H43  [ ] H44  [x] H47 (#166)
- Hardening H3-H4: after P3, before the agent track
- Agent track started early (operator, 2026-09-25; `docs/agent_TODO.md`). Round 2026-09-25-3: [x] AG1 tokens (#97)  [x] AG2 agent endpoints (#98)  [x] H54 glossary + H53 live run (#99), merged and deployed 2026-09-26. Next: AG3 CLI
- Friction Q17-Q19 (first look at the fridge on the iPad, 2026-09-26). Round 2026-09-26-6: [ ] Q19 kitchen shelf lives (`feat/q19-kitchen-shelf-lives`)  [ ] Q17-M fridge mocks (`feat/q17-fridge-mocks`)  [ ] Q18-S icon spike (`spike/q18-product-icons`). H56 is superseded: after Q19 lands, run "Re-estimate all (keeps yours)". Round 2026-09-26-6 merged (#100-#106; review fix-ups #107, #108). Round 2026-09-26-3: [x] Q17-B Cielo portrait (#113)  [x] AG3 `kyokki shopping` (#111)  [x] agent API follow-ups (#112), merged and deployed 2026-09-26. Round 2026-09-26-9: [x] Q24 learn from dates (#119)  [x] Q18 icons step 1 (#121)  [x] Q20/Q23/Q22/Q25 layout pass (#120), merged 2026-09-27, not yet deployed. Round 2026-09-27-2: [x] Q27 extraction completeness (#125, #127)  [x] Q27 review screen (#124), merged 2026-09-27. Round 2026-09-27-3: [x] Q27 hardening (#131)  [x] exact-emoji trial (#129)  [x] Q29-Q36 fridge look and shell (#130), merged and deployed 2026-09-27. Round 2026-09-30-1: [x] Q18-B emoji build (#137)  [x] Q18-G1 ComfyUI client + style trial (#135)  [x] Q26 + Q28 receipt audit (#136)  [x] #130 follow-ups + import cycle (#134)  [x] GW-1 gateway key + drain backoff (#133), merged and deployed 2026-10-01. Round 2026-10-01-1: [x] Q37 snapping (#143)  [x] Q38+Q39 review line (#141)  [x] Q18-G2 generated icons (#142)  [x] AG4 skill + CLI receipts (#139)  [x] live updates (#140), merged 2026-10-02, not deployed. Round 2026-10-02-1: [x] shopping screen (#148)  [x] waste rate + trend (#150)  [x] agent discard-expired + Q24 (#147)  [x] undo direction (#149)  [x] store chain OCR (#144), merged 2026-10-02. Round 2026-10-02-2: [x] Q37b (#153)  [x] Home Assistant REST (#154)  [x] CLI discard + shopping codes (#155)  [x] H27 parser (#151)  [x] shopping live (#152); [x] Q18-G2 (#142). Round 2026-10-02-3: [x] min-stock auto-add (#161)  [x] watched-folder receipts (#158)  [x] icon subjects 9/12 (#160)  [x] display language phase 1 (#162)  [x] iPad API contract (#159)  [x] stack.env fix (#157), merged 2026-10-03. Round 2026-10-03-1: [x] e-mail receipts (#164)  [x] run-out forecast (#165)  [x] H47 Telegram (#166)  [x] min-stock follow-ups (#167)  [x] Finnish UI (#168), merged 2026-10-03. Deployed 2026-10-03. Round 2026-10-03-2: [x] icon library (#171). Round 2026-10-03-3: [x] icon curation (#175)  [x] run-out list (#172)  [x] Finnish names on rename (#173)  [x] Finnish receipt screens (#174), merged 2026-10-03, deployed 2026-10-04. Round 2026-10-04-1: [x] Finnish products screen (#179)  [x] run-out in-stock days (#178)  [x] crud imports no services (#180), merged and deployed 2026-10-04. Round 2026-10-04-2: [x] share target (#185)  [x] several receipts per upload (#184)  [x] shims removed (#183)  [x] flaky display-name test (#186), merged 2026-10-05, not deployed. Round 2026-10-06-1: [x] CL2 restock clears shopping (#190)  [x] CL5 durable bot results (#188)  [x] CL7 learning feedback (#189), merged and deployed 2026-10-06. Round 2026-10-06-2: [x] CL3 bot shopping/consume (#192)  [x] CL6 run-out to shopping (#193)  [x] Q18-S2 spike, no winner (#194), merged and deployed 2026-10-06 (3f27f98). Round 2026-10-06-3: [x] CL8 split API (#198)  [x] split UI (#197)  [x] join audit (#196), merged and deployed 2026-10-07. Fix #200 (iPad sheets, stale edits) merged 2026-10-07. Next: CL8-L1 identity rule (merged #207); Q40-Q42 fridge scene (one increment, 2026-10-18); Q43 the existing-name choice (operator report 2026-10-30, awaits a ruling: merge onto the owner, or keep the 409); CL8 split follow-ups; Q18-S3 if approved

### ✅ Sprint 1: Infrastructure + Database (COMPLETE)
1. [x] Docker Compose with all services — ✅ Backend, Postgres, Redis, Celery
2. [x] PostgreSQL schema + migrations — ✅ All 7 models + Alembic
3. [x] FastAPI health endpoint — ✅ With tests
4. [ ] MinerU OCR test call
5. [ ] Traefik routing

**Merged**: PR #2 (efe2582) - 44 files, +2,125 lines

### ✅ Sprint 2: API Development (COMPLETE)
1. [x] Category seed data script — ✅ 12 categories with shelf life defaults
2. [x] Product CRUD endpoints (search, create, barcode lookup) — ✅ PR #3
3. [x] Inventory CRUD endpoints (list, add, update, delete, consume) — ✅ PR #4
4. [x] Receipt upload endpoint (file storage only) — ✅ PR #5
5. [x] API tests for all endpoints — ✅ 69 API tests passing

**Merged**:
- PR #3 (dc10fe6) - Category + Product APIs
- PR #4 (d302695) - Inventory API
- PR #5 (1e0d564) - Receipt API

**Stats**: 89 tests passing, 1,244+ lines added across Sprint 2

### ✅ Sprint 3A: OCR & LLM Extraction (COMPLETE)
1. [x] MinerU OCR integration — ✅ pdfplumber + MinerU API
2. [x] vLLM language-agnostic extraction — ✅ Replaces hardcoded store parsers
3. [x] Pydantic models for structured data — ✅ ParsedProduct, StoreInfo, ReceiptExtraction
4. [x] Comprehensive testing — ✅ 27 tests (multi-language support)
5. [x] Documentation — ✅ ADAPTIVE_PARSER_SPEC.md, vLLM guides

**Merged**:
- PR #6 (880eee5) - OCR and LLM extraction implementation
- PR #7 (9d79357) - Test fixes and documentation

**Stats**: 117 tests passing, 1 skipped

### ✅ Sprint 3B: Receipt Processing Integration (COMPLETE)
1. [x] Fuzzy product matching (RapidFuzz) — match extracted products to product_master
2. [x] Wire OCR + LLM extraction into Receipt API endpoint
3. [x] Add POST /api/receipts/{id}/confirm endpoint
4. [x] Receipt processing pipeline with status tracking

**Merged**: PR #9 (79d7114) - Receipt processing integration

### ✅ Sprint 3B+: WebSocket Real-Time Updates (COMPLETE)
1. [x] WebSocket endpoint at /api/ws
2. [x] ConnectionManager with error handling and auto-cleanup
3. [x] Redis pub/sub message broadcasting
4. [x] Receipt/Inventory status broadcasts with standardized JSON format

### ✅ Sprint 4: Scanner API + Frontend Foundations (COMPLETE)
1. [x] OFF integration: barcode lookup, product auto-create (PR #16)
2. [x] Shopping List API: 8 endpoints, 25 tests (PR #14)
3. [x] Universal Scanner API: scan/mode/stations endpoints (PR #20)
4. [x] Scanner pipeline bug fixes × 9 (CORS, Redis resilience, station mode, unit parsing, etc.) (PR #21)
5. [x] Frontend Phase 0: Next.js 14, types, API client, testing infra (PR #8)
6. [x] Frontend Phase 1 Increments 1.1–1.5: UI components, ExpiryBadge, QuantityBar, InventoryItemCard (PRs #15, #18, #21)

**Stats**: 93 backend non-DB tests passing, 10 frontend increments complete (111 frontend tests)

---

## Decisions Log

**MinerU over PaddleOCR** — You already have MinerU running. Use it.

**Approximate quantities** — Users won't weigh things. [1/4] [1/2] [3/4] is good enough.

**Category-based expiry** — Default to category (meat: 5d, cheese: 25d). Override only when scanned or manual.

**Phase 1 without shopping list** — Get inventory working first. Shopping list in Phase 2.

**Hardware scanner in Phase 2** — Receipt scanning is primary. Barcode scanner is enhancement.

**Price tracking deferred** — Not core to food waste problem. Parsers extract product names and quantities only. Price/cost analytics added in future version.

**Recipes are native, not Mealie, and not the agent track (2026-10-18)** — Own tables and iPad screens (`docs/recipes_TODO.md`); the agent calls the same endpoints. Ingredients link to products by exact key only; substitutions are confirmed per recipe ingredient and never join products.

**The best match is pre-selected, and Confirm is the approval (2026-12-14)** — Amends the CL8 rulings of 2026-10-07 (unticked suggestions, the `name_exists` 409). Uncertain matches are highlighted instead of needing a tap each. A wrong one is corrected on the row before Confirm, or split afterwards.

**The planner may merge (operator, 2026-12-14)** — Every PR, once it is reviewed at its current head and CI is green. Since #223 only through `scripts/merge_guard.py`. PRs touching `.agent/config.toml`, `.claude/` or the guard stay with the operator.

**An open page must keep itself current (operator, 2026-12-20)** — "The frontend does not refresh automatically" is a major flaw, so LU1 goes before RV3 and FI2. It is the home screen: expiry only ages on a tap. Acceptance check (loop manager's report, the operator does it): an iPad left untouched overnight shows the right items next morning.

**One add sheet, without amounts (planner, 2026-12-20, RV3)** — Quick Add and a missed receipt item open the same sheet: pick a product or name a new one, then location and expiry. A hand-added receipt item takes the product's usual amount, or one piece, and is stocked only by Confirm.

**An open page reloads itself for a new version, but never over unfinished work (planner, 2026-12-20, LU1)** — Only after 2 idle minutes, with no sheet, focused field, typed text, receipt review, `/scan`, running or failed action, or anything marked `data-unsaved`. A new screen that holds work outside a sheet or field must set that mark.

**The development log is kept current every round (operator, 2026-12-20)** — `kyokki-log` on the review hub, TL;DR entries only. The round's entry is amended when something merges, is seen live or is ruled. Rules and source: `.agent-runs/devlog/HOWTO.md` in the loop checkout (git-ignored).

**A direct add to the freezer counts from the purchase date (planner, 2026-12-20, SL1)** — That is the best known day it went in, and it is what the add sheet shows. A later move into the freezer still counts from the day of the move. A product that lives in the freezer keeps its ordinary shelf life.

**Errors get a code beside the text, not instead of it (planner, 2026-12-20, FI2)** — The API's English `detail` is unchanged, because the CLI and the bot read it. A code in the `X-Kyokki-Error-Code` header selects the Finnish text in the app; without a known code the screen shows its own Finnish fallback, never the server's English.

**"Last updated" goes by the oldest list on screen that polls (planner, 2026-12-20, LU2)** — Not by the newest answer, because Undo polls on every stock page and would hide a stuck list. Allowed age: 6 minutes with a healthy stream, about 90 s without. A screen that must warn needs a `refetchInterval`; one where nothing polls never shows this line.

**Emoji names are not translated (planner, 2026-12-20, FI3)** — The 166 names have no Finnish source in the repo, so in Finnish the picker shows the emoji alone rather than invented or English words.

**Display text takes its language from the caller, always (planner, 2026-12-20, FI4)** — The helpers in `frontend/lib` that return display text have no default language, so a forgotten one fails the type check instead of showing English. The S and K chains are "S-ryhmä" and "K-ryhmä" in Finnish; the stored keys are unchanged.

**Kyokki waits for its turn on the GPUs, if told to (operator and planner, 2026-12-20, GQ1)** — The operator asked for gpuqueue support that can be switched off; it is off unless `GPUQUEUE_URL` is set. The planner chose: a receipt waits without limit and stays `queued`; a screen waits 20 s and then says the GPU is busy; a photo books MinerU and the model in one lease, so it never waits in the middle; one lease is booked for at most five receipts and 900 s, and is extended if the work runs longer; a new product's model jobs share one lease and its icon takes its own afterwards; with the broker unreachable the work runs without a lease, as `gq run` does; a busy queue never gives a worse reading, the receipt goes back to the queue instead.

**Only work somebody waits for goes ahead in the GPU queue (ruling passed on by the loop manager, 2026-12-20, GQ1)** — The receipt worker and calls from a screen use gpuqueue's live level. Background jobs and scripts do not, so a bulk run never passes other projects' work or uses up the allowance of the person waiting.

**Small images are enlarged before OCR** — an image whose shorter side is below
`MINERU_UPSCALE_BELOW_WIDTH` (1000 px) is enlarged 1.25-3x before MinerU and before the vision
read; it applies to every ingest channel, the switch is on by default and `0` turns it off
(2026-10-31, #208).

**The receipt stale window moved 28 → 35 minutes** — the vision re-read is one more model call, so
the derived window follows `max(4 x LLM_TIMEOUT, 3 x LLM_TIMEOUT + LLM_ESTIMATE_TIMEOUT)`; an old
`RECEIPT_STALE_MINUTES=28` is raised to it (2026-10-31, #208).

**Shared recipe ingredients with per-recipe override (planner, 2026-12-21, RC1, #245)** — Adopted
the `docs/recipes_TODO.md` recommendations for the native recipe schema: shared `ingredient` and
`ingredient_name` tables sit alongside `recipe_ingredient.product_master_id` (per-recipe override
takes precedence over the shared link); exact-key auto-linking checks all candidate names via
`product_identity.decide_name` and links neither when two names hit different products; `recipe`
carries `source_url`, `source_id`, and `source_hash` so RC2 re-import needs no extra migration;
`product_master.avg_piece_grams` covers `pcs`-vs-weight conversions.

**Recipes gets its own navigation tab in the app shell (planner, 2026-12-21, RC7, #247)** — `/recipes`
(`Reseptit` / `Recipes`) sits in `AppShell.tsx` alongside the main areas rather than being reachable
only from the fridge view; fridge-to-recipes entry stays part of later RC7 increments.

**Shopping list recipe sources accept `{recipe: {id, servings}}` objects alongside string sources (planner, 2026-12-21, RC5, #251)** — `POST /api/shopping/generate` `sources` accepts `{"recipe": {"id", "servings"}}` objects alongside `"low_stock"` and `"runout"` strings, returning 400 `invalid` on malformed shapes and 404 `not_found` on unknown recipe IDs before any writes.

**Re-date food taken out of the freezer (operator, 2026-12-22, SL2, #266)** — Supersedes the "taking it back out stays manual" clause of DEC-10: moving an item out of the freezer on the same day it was frozen (including SL1 direct freezer adds) restores its pre-freeze `expiry_date` and `expiry_source`; moving it out on a later day (or a legacy frozen item without `frozen_at`) caps `expiry_date` at `today + 3 days` without extending shorter dates and keeps `expiry_source = "frozen"`. An explicit `expiry_date` in the same PATCH still wins.

**Ticking a shopping item bought offers to add it to stock, never automatically (operator, 2026-12-22, D3 / SH1, #265)** — Ticking an item bought on `/shopping` never auto-adds to stock (a receipt would add the same food again). Instead it shows a dismissible inline offer while keeping the Undo toast, and bought rows expose an add-to-stock action opening the shared `AddItemSheet` pre-filled.

**Telegram bot may use the local model for plain Finnish messages onto existing commands (operator, 2026-12-22, D4 / MS2–MS3, #267, #269)** — Plain Finnish messages are classified via the local model into existing commands only (no arbitrary writes or product creation). The bot repeats what it understood in Finnish, applies shopping changes with `/peru` undo, answers stock/expiring questions read-only, asks when unclear, and still resolves product names by exact key.

**Telegram bot may confirm a fully exact-key matched receipt (operator, 2026-12-23, D5 / CL1, #271)** — When every food line on a completed, non-heuristic receipt matched by an exact key (`alias` or `name`, no uncertain suggestions), Telegram offers one-tap inline confirmation (`Vahvista varastoon`) alongside `Tarkista iPadilla`. Confirmation re-checks eligibility at click time, runs `receipt_confirm.confirm_receipt` + `min_stock.after_stock_increase`, and clears the buttons; receipts with any unmatched or uncertain line remain iPad-only.
