# Kyokki — System Architecture

> **As built (2026-09-13).** This document is the target design. What actually exists on
> `main` today, so that work is planned against reality rather than the diagrams:
>
> - **Running:** FastAPI API, PostgreSQL 15, Redis (pub/sub for WebSocket broadcasts and
>   scanner mode state), Next.js 14 frontend. The frontend proxies `/api/*` to the API on the
>   same origin (MVP-F2). No Traefik, no TLS; the prod compose publishes two plain HTTP ports on
>   the LAN (17301 frontend, 17300 API). Images are published to GHCR by CI and the homelab
>   deploys `docker-compose.prod.yml` straight from GitHub (Portainer), building nothing.
>   Runbook: [DEPLOY.md](./DEPLOY.md).
> - **Receipt pipeline:** upload → text (pdfplumber for PDF, MinerU for images; the vision
>   model reads the image when OCR is unavailable) → a first LLM extraction call
>   (OpenAI-compatible endpoint, vLLM or Ollama), repeated from the image itself when it finds no
>   products in an image's OCR text, one targeted re-read of whatever it left unaccounted, and an
>   optional receipt profile as a second opinion that never decides alone
>   (Q27, §4.1) → product resolution, by tiers: a learned alias or a catalog name for the
>   *printed* line is a key outright, and so is a generic name the cook taught directly; a
>   catalog name reached only through the model's own generic name - its canonical name or a
>   synonym the model itself taught - is a proposal that one model call per receipt judges
>   against the printed line, never a key on its own (Q37, §4.1) → review → confirm. If the
>   model fails or finds nothing on a text receipt, a deterministic line parser supplies the
>   rows (MVP-R3b, method `heuristic`).
>   Since MVP-R3 uploads are queued in Postgres and the `kyokki-worker` service
>   (`python -m app.worker`) reads them one at a time; no request waits for extraction.
>   Celery is not used. No store parsers in the core: country or language receipt profiles
>   (only `fi` today) are optional evidence that never decides alone. No learned templates.
> - **Not built:** Celery worker (removed in MVP-F2; it crash-looped on a missing module),
>   `/api/receipts/batch`, `/api/inventory/reconcile`,
>   `/api/scanner/input` (the real endpoint is `/api/scanner/scan`), GS1 parsing, shopping
>   list UI, Home Assistant, offline mode, service worker.
> - **Products are generic (MVP-R2 ruling, 2026-09-14):** one `product_master` row per thing
>   a household buys ("Ground beef", "Oat drink"), never per brand, size, fat content or cut.
>   Extraction returns a brand-free English name per line; resolution tries a learned alias of
>   the printed name, then a catalog name for the printed name or for a generic name the cook
>   taught directly, then - through one model call per receipt that judges the printed line - a
>   catalog name reached only through the model's own generic name (Q37). Nothing falls back to
>   similarity (H13). Names are English for now; language options come later.
> - **Aliases:** `store_product_alias` is read by receipt matching since MVP-R1b and written by
>   confirm since MVP-R2: each confirmed line's printed name (per chain, `unknown` without a
>   store) points at the chosen generic product; what confirm verifies at once, and what only
>   on a second receipt, is in §4.1. Quick add (`POST /api/inventory/quick-add`,
  MVP-S3) uses the same product rules (`services/generic_products.py`).
>   `consumption_log` gets one row per quantity event (consume, correct, discard, restore) and
>   is read back through `GET /api/consumption-log` since H46; waste is `?action=discard`. The
>   **Gone** screen shows it, `/summary` totals a window, and the rows survive the deletion of
>   the item they describe, so metrics cover everything ever thrown away.
> - **MVP decisions (see `docs/TODO.md`):** polling instead of WebSockets on the iPad,
>   FastAPI `BackgroundTasks` instead of Celery, `<input type="file" capture>` instead of
>   `getUserMedia`, LLM-based extraction stays the general core with a generic heuristic
>   line parser as fallback; a vision model is under evaluation as an alternative front end
>   to OCR+LLM (MVP-R0). DEC-3 (same-origin rewrite) is decided and shipped; open operator
>   decisions: DEC-1, DEC-2, DEC-4 in `docs/TODO.md`.
>
> Findings behind these notes: `docs/PLAN_REVIEW_2026-09-13.md`.

## 1. Vision & Design Principles

### Core Vision
Self-hosted kitchen inventory system that **reduces food waste** through intelligent automation. Track everything from fresh produce to dry goods, seasonings to coffee filters. Primary input is receipt scanning — not manual entry.

### Design Principles
- **Minimal Friction** — Receipt scan adds 10+ items. Single-tap consumption. Hardware scanner support.
- **Smart Defaults** — Category-based expiry (meat: 5 days, cheese: 25 days). Learns from corrections.
- **Context-Aware** — Shows breakfast items in morning, expiring items always on top.
- **Local-First** — All processing on homelab. Ollama for AI. MinerU for OCR. No cloud.
- **Approximate is OK** — Quantity tracking is approximate (1/4, 1/2, 3/4). Expiry is estimated unless scanned.

### What This Is NOT
- Not a recipe app (Phase 4)
- Not a meal planner (Phase 4)
- Not a nutrition tracker

---

## 2. System Architecture

Target topology (post-MVP; see the as-built note at the top for what runs today):

```
┌─────────────────────────────────────────────────────────────────────┐
│                     iPad PWA (Always On)                             │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌───────────┐  │
│  │ Receipt  │ │ Barcode  │ │Inventory │ │ Shopping │ │  Context  │  │
│  │ Scanner  │ │ Scanner  │ │   List   │ │   List   │ │ Selector  │  │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └───────────┘  │
└─────────────────────────────┬───────────────────────────────────────┘
                              │ HTTPS / WebSocket
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      Traefik (SSL/Routing)                           │
└─────────────────────────────┬───────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌───────────────┐    ┌───────────────┐    ┌───────────────┐
│  FastAPI      │    │ Celery Worker │    │  WebSocket    │
│  REST API     │    │ Background    │    │  Real-time    │
│               │    │ Processing    │    │  Updates      │
└───────┬───────┘    └───────┬───────┘    └───────────────┘
        │                    │
        └──────────┬─────────┘
                   ▼
┌─────────────────────────────────────────────────────────────────────┐
│                       Processing Layer                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌────────────┐  │
│  │ MinerU OCR  │  │ Store       │  │ Open Food   │  │ Ollama     │  │
│  │ (Homelab)   │  │ Parsers     │  │ Facts API   │  │ (Fallback) │  │
│  └─────────────┘  └─────────────┘  └─────────────┘  └────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│  PostgreSQL              │  Redis           │  File Storage         │
│  • Product Master        │  • Task Queue    │  • Receipt Images     │
│  • Store Aliases         │  • Cache         │  • Product Photos     │
│  • Inventory Items       │                  │                       │
│  • Consumption Log       │                  │                       │
│  • Shopping List         │                  │                       │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 3. Data Model

### Core Tables

```sql
-- Canonical products (the "truth")
product_master (
  id UUID PK,
  canonical_name VARCHAR,          -- "Valio Whole Milk 1L"
  category VARCHAR,                -- dairy, produce, meat, frozen, pantry
  storage_type VARCHAR,            -- refrigerator, freezer, pantry
  default_shelf_life_days INT,     -- 7 (unopened)
  opened_shelf_life_days INT,      -- 4 (after opening)
  unit_type VARCHAR,               -- volume, weight, count
  default_unit VARCHAR,            -- dl, tsp, tbsp, g, pcs (MVP-U1)
  default_quantity DECIMAL,        -- 1000, 500, 6
  min_stock_quantity DECIMAL,      -- NULL or threshold for auto-shopping-list
  reorder_quantity DECIMAL,        -- How much to add to shopping list
  off_product_id VARCHAR,          -- Open Food Facts ID (cached)
  off_data JSONB,                  -- Cached OFF data (nutrition, image, etc.)
  created_at TIMESTAMP,
  updated_at TIMESTAMP
)

-- How stores name products on receipts. Written on receipt confirm (MVP-R2) and consulted
-- before fuzzy matching (MVP-R1): this is the general, per-store learning mechanism.
store_product_alias (
  id UUID PK,
  product_master_id FK,
  store_chain VARCHAR,             -- s-market, prisma, k-citymarket, lidl
  receipt_name VARCHAR,            -- "VALIO MAITO 1L"
  barcode VARCHAR,                 -- EAN-13, UPC, or GS1 GTIN
  confidence_score FLOAT,
  manually_verified BOOLEAN,
  occurrence_count INT,
  last_seen TIMESTAMP
)

-- Actual items in fridge
inventory_item (
  id UUID PK,
  product_master_id FK,
  receipt_id FK NULL,
  
  -- Quantity (approximate)
  initial_quantity DECIMAL,
  current_quantity DECIMAL,
  unit VARCHAR,
  
  -- Status
  status VARCHAR,                  -- sealed, opened, partial, empty, discarded
  purchase_date DATE,
  expiry_date DATE,                -- From GS1 scan or calculated
  expiry_source VARCHAR,           -- scanned, calculated, manual
  opened_date DATE NULL,
  
  -- Tracking
  batch_number VARCHAR NULL,       -- From GS1 DataMatrix
  location VARCHAR,                -- main_fridge, freezer, pantry
  notes TEXT,
  created_at TIMESTAMP,
  consumed_at TIMESTAMP NULL       -- when it went empty or in the bin; cleared on restore (H46)
)

-- Consumption history
consumption_log (
  id UUID PK,
  inventory_item_id FK NULL,       -- ON DELETE SET NULL: the record outlives the item
  product_master_id FK,
  action VARCHAR,                  -- use_partial, use_full, discard, restore, correct
  quantity_consumed DECIMAL,       -- how much the event moved, always > 0
  quantity_after DECIMAL,          -- what was left after it (H46)
  unit VARCHAR,                    -- the item's unit, copied so a detached row still reads
  batch_id UUID,                   -- the rows one action wrote, undone together
  previous JSONB NULL,             -- the item before the event, for undo; NULL pre-undo
  logged_at TIMESTAMP
)

-- Receipt processing
receipt (
  id UUID PK,
  store_chain VARCHAR,
  purchase_date DATE,
  image_path VARCHAR,
  ocr_raw_text TEXT,
  ocr_structured JSONB,
  processing_status VARCHAR,       -- uploaded, processing, completed, failed, confirmed
  batch_id UUID NULL,              -- For multi-receipt batch processing
  items_extracted INT,
  items_matched INT,
  error TEXT NULL,                 -- planned MVP-R3: failure reason
  processing_started_at TIMESTAMP NULL, -- planned MVP-R3: stale-state recovery
  created_at TIMESTAMP
)

-- Shopping list
shopping_list_item (
  id UUID PK,
  product_master_id FK NULL,       -- NULL for free-text items
  name VARCHAR,                    -- Display name
  quantity DECIMAL,
  unit VARCHAR,
  priority VARCHAR,                -- urgent, normal, low
  source VARCHAR,                  -- manual, auto_restock, recipe
  is_purchased BOOLEAN DEFAULT FALSE,
  added_at TIMESTAMP,
  purchased_at TIMESTAMP NULL
)

-- Category defaults (seed data)
category (
  id VARCHAR PK,                   -- dairy, produce, meat, etc.
  display_name VARCHAR,
  icon VARCHAR,                    -- emoji
  default_shelf_life_days INT,     -- Fallback: meat=5, cheese=25, etc.
  sort_order INT
)
```

---

## 4. Input Methods

### 4.1 Receipt Scanning (Primary)
```
Photo or PDF
  → text          pdfplumber for PDF (digital e-receipts), MinerU OCR for images
  → extraction    LLM, store-agnostic (vision model directly from the image when OCR is
                  unavailable, or when the model found no products in the OCR text);
                  generic heuristic line parser as fallback (MVP-R3b)
  → accounting    every priced line cited or listed; one targeted re-read; raw rows;
                  optional country profiles as evidence; the receipt's arithmetic (Q27)
  → resolution    alias, a catalog name for the printed line, or a generic name the
                  cook taught directly, as keys outright; a catalog name reached only
                  through the model's own generic name is a candidate, judged by one
                  model call per receipt against the printed line (Q37); nothing falls
                  back to similarity (H13)
  → review        per-item edit / re-match / skip on the iPad
  → confirm       creates products for new items, inventory items, and alias rows
```

**What confirm does with a line (RV1, `PRODUCT_IDENTITY_SPEC.md`, "Rulings (2026-12-14)").**
Confirm is the approval: every line goes in as the screen showed it. A new product's name that
is already a product's canonical or cook-taught name joins that product; a name only the model
taught does not. The only 409 is a receipt that is already confirmed or not read yet. What is
learned for the next receipt depends on what the cook did:

| The item says | Stocked as (`join_source`) | Printed name |
|---|---|---|
| `product_id`, the line's certain match | `alias` or `name` | keeps its provenance |
| `product_id`, another product: the cook's pick | `cook_pick` | verified |
| `product_id` + `untouched_suggestion`: the uncertain match left alone | `accepted_suggestion` | unverified; verified when confirmed untouched again, to the same product, on a later receipt |
| `name`, not yet a product's | `created` | verified |
| `name` the cook typed, already a product's | `name` | verified |
| the served name unedited, already a product's | `name` | unverified |

An unverified mapping never moves one the cook verified. When selection rejects the product
behind the line's generic name and has no better name, the generic name is not served either:
the row and confirm use the printed name, so the rejected product is not joined by its name.

**Extraction and line accounting (Q27).** A read must never lose lines silently, on a
receipt from any shop, country or language, and nothing in the core knows a receipt format:

1. *Numbered prompt.* Every non-blank text line is numbered. The model answers each product
   with the lines it was read from (`l`: its name line, a wrapped second half, and any count
   or weight line before or after it) and its line total (`p`); each priced line that is not
   a product (header, total, subtotal, tax, payment, discount, deposit, fee, other) in `x`
   with its kind and amount; the printed total `t`; whether the tax is added on top of the
   line totals (`te`, as on US receipts); and the receipt's language and country (`lc`, `cc`,
   normalised to ISO 639-1 and 3166-1 alpha-2). On an image there are no line numbers, but
   `x` still carries the amounts.
2. *Accounting* (`services/receipt_processing.py`). A line that carries an amount at its
   end (`parsers/amounts.py`: structural, any currency symbol or short trailing marker, with
   or without cents, 3 decimals only when the model's total has 3; never a date, a time
   after a date, a masked card number, a unit this receipt prints in its own count lines, or,
   on a receipt without cents, a spaced phone-like digit group) must be cited by a product or
   listed in `x`. A count or weight line belongs to a product only when it is cited, or when
   it has no line total of its own and its numbers multiply to that product's line total; a
   line with its own total ("7UP 1,5L 2,49", "2 x 0,99 1,98") is always an item of its own.
   Identical lines ("MAITO 1,29" twice) resolve to the right count. Documented exemptions,
   each a planner-approved tolerance:
   - *The sums.* When the model's strict arithmetic (below, without the either-way
     tolerance) matches `t` and `t` is listed in `x` as kind `total`, an uncited priced line,
     or one listed as `other`, whose amount would break that match is not a missed product
     (a loyalty sum, a card slip, a VAT row). Still re-read: a line whose amount is the gap
     the sums lack, a line whose amount equals a discount or a tax the match relied on, and
     a 0,00 line (a free item; only a 0,00 line listed in `x` is accounted for). Without a
     listed total nothing is ruled out.
   - *Clock times.* A time after one short word ("KLO 11.49") is structurally also a price
     ("KIWI 0.59"). Between the first and the last line the model cited for a product it is
     an item; before or after them (a header or footer time) it needs accounting only when
     the strict sums miss a listed total.
   - *Units.* "Tuote 2,49 KPL" has no amount when this receipt prints KPL as a unit.
3. *One targeted re-read.* The unaccounted priced lines, with their unpriced neighbours as
   context, go to one more model call without the catalog block. A failed or unusable re-read
   never fails the receipt. What is still unaccounted becomes a `raw_line` row as printed,
   keeping its amount, the first half of a wrapped name (lower-case continuation, or both
   halves in capitals on an all-caps till) and, where a count line proves it, its quantity.
4. *Profiles.* An optional country or language profile (`parsers/profiles.py`; `fi` wraps the
   MVP-R3b parser) may add only lines the model neither cited nor listed. It never overrides
   the model and never decides alone.
5. *Arithmetic.* Σ line totals, raw rows included, ± discounts, deposits and fees (and the
   tax when `te`) is compared with `t` in whole cents within max(5 cents, 1 %). A discount
   line that a product cites in `l` (S-kaupat's `NORM.`/`ALENNUS` pair) is inside that
   product's line total and is not taken off again. Once no
   priced line is left unaccounted, the match may also hold either way: with or without the
   discounts (a discount already inside a line total), and on a receipt marked `te` with or
   without the tax (a planner-approved tolerance for a mis-set `te`, seen on the Croatian
   receipt). Before that only the strict sum counts, so the tolerance never hides a missed
   product priced like a discount or the tax. A mismatch becomes the receipt's note.
6. *Record.* `completeness` on the receipt (read by the review screen) counts the product
   rows, the model's rows, those recovered by the re-read or as raw rows, unusable entries,
   the sums and the profile's evidence; the raw model answers (capped at 64 KB, never logged
   at INFO) are stored for diagnosis, including answers that failed.

The stale window of the queue follows the per-receipt budget: OCR (`MINERU_TIMEOUT`), a
first read, a targeted re-read and - for an image whose OCR text named no products - a
vision read (`LLM_TIMEOUT` each) and the product selection (`LLM_ESTIMATE_TIMEOUT`; the
catalog estimates run after confirm and are not counted). So
`RECEIPT_STALE_MINUTES` is never below the budget, rounded up to minutes, plus 5. The worker's
final write, and its failure write, lock the row and check its own claim (the
`processing_started_at` it ran under), so a receipt failed as stale, or requeued and claimed
again, is not overwritten when a read finishes late.

Generality principle: the LLM path must work for a store the system has never seen.
Store-specific accelerators (learned templates, `ADAPTIVE_PARSER_SPEC.md`) and digital
receipt import adapters (loyalty-app exports, e-mail ingestion) are post-MVP layers on top
of this pipeline, never replacements for it.

**Multi-Receipt Batch Mode:**
- Capture multiple receipt photos
- Queue persists across app restarts
- Process all, review consolidated results
- Group by source receipt

### 4.2 Hardware Barcode Scanner
```
Scan → Detect Input Mode → Lookup/Add/Consume → Feedback
```

**Modes:**
- **Add Mode**: Scan creates/increments inventory
- **Consume Mode**: Scan decrements/removes
- **Lookup Mode**: Scan shows product info

**Detection:** Rapid keystrokes + Enter = scanner input (vs. typing)

### 4.3 GS1 DataMatrix Scanning
Extracts embedded data from 2D barcodes:
- `(01)` GTIN → Product lookup
- `(17)` Expiry date → Direct use (no estimation!)
- `(10)` Batch number → Recall tracking
- `(310x)` Weight → Actual weight for variable items

### 4.4 Camera Barcode (Fallback)
For items without receipts, use device camera.

### 4.5 Manual Entry
Last resort. Keep minimal.

---

## 5. External Integrations

### 5.1 MinerU OCR (Homelab)
Your existing MinerU instance for receipt text extraction.
- Endpoint: configurable
- Supports Finnish/Swedish/English

### 5.2 Open Food Facts
Free product database for enrichment.
```
GET https://world.openfoodfacts.org/api/v2/product/{barcode}
```

**Data Retrieved:**
- Product name (localized)
- Brand
- Category → map to system categories
- Product image
- Nutrition info, Nutri-Score
- Ingredients

**Caching:** Store in `product_master.off_data` to reduce API calls.

### 5.3 LLM endpoint (Primary extraction)
Any OpenAI-compatible chat endpoint (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`): vLLM or
Ollama on the homelab. Used for receipt extraction and for category suggestion of unmatched
items. Thinking-mode models must run with thinking disabled for this workload
(`docs/vLLM_MANUAL_TEST.md`). A vision-capable model reading the receipt image directly is
an alternative front end under evaluation (MVP-R0).

---

## 6. Smart Features

### 6.1 Context-Aware Sorting
```python
def sort_inventory(items, context, time):
    # Priority: Expiring → Context-relevant → Frequently used
    return sorted(items, key=lambda i: (
        expiry_urgency(i),      # 0=expired, 1=today, 2=tomorrow...
        context_relevance(i),   # 0=matches context, 10=doesn't
        usage_frequency(i)      # Lower = more used
    ))
```

**Contexts:** breakfast, lunch, dinner, snack, cooking

### 6.2 Approximate Quantity Tracking
Users won't weigh things. Offer simple options:
- **Proportional:** [1/4] [1/2] [3/4] [Done]
- **Count:** [-1] [-2] [-3] [Custom]

### 6.3 Approximate Expiry
Unless scanned from GS1 DataMatrix:
```python
CATEGORY_DEFAULTS = {
    'meat': 5,
    'dairy': 7,
    'milk': 5,
    'cheese': 25,
    'produce': 5,
    'frozen': 90,
    'pantry': 365,
}
```

### 6.4 Minimum Stock & Auto-Shopping
- Per-product threshold: "Always have 2L milk"
- When below, auto-add to shopping list
- Mark auto-added items distinctly

### 6.5 Sync Recovery
For out-of-sync situations:
- Quick "Mark as Gone" action
- "Clear Expired" batch action
- Easy quantity adjustment
- "I just bought this" manual add

---

## 7. Shopping List

### Features
- Manual add (free text or product search)
- Auto-add from minimum stock
- Priority flags: **Urgent** | Normal | Low
- Mark purchased → optionally add to inventory
- Aggregate by store/category

### Urgent Flag
- Visual distinction (color, position)
- Urgent items always at top
- Auto-escalate when critically low

---

## 8. API Endpoints

```
# Inventory
GET    /api/inventory              List (with context, filters)
POST   /api/inventory              Add item
PATCH  /api/inventory/{id}         Update
DELETE /api/inventory/{id}         Remove
POST   /api/inventory/{id}/consume Log consumption
POST   /api/inventory/reconcile    Batch update for sync recovery (planned, post-MVP)

# Products
GET    /api/products               List; ?search= matches canonical, learned and display names
POST   /api/products               Create
GET    /api/products/barcode/{bc}  Lookup by barcode
POST   /api/products/enrich?barcode=  Trigger OFF lookup

# Categories
GET    /api/categories             List (seeded shelf-life defaults)

# Receipts
POST   /api/receipts/scan          Upload single image or PDF
GET    /api/receipts               List (filter by status, store)
GET    /api/receipts/{id}          Get status/results
POST   /api/receipts/{id}/process  Run extraction (202 + poll after MVP-R3)
POST   /api/receipts/{id}/confirm  Confirm items
POST   /api/receipts/batch         Upload multiple images        (planned, post-MVP)

# Shopping List
GET    /api/shopping               Get list
POST   /api/shopping               Add item
PATCH  /api/shopping/{id}          Update (priority, quantity)
DELETE /api/shopping/{id}          Remove
POST   /api/shopping/{id}/purchase Mark purchased

# Scanner
POST   /api/scanner/scan           Process barcode input
GET    /api/scanner/mode           Get current mode
POST   /api/scanner/mode           Set mode (add/consume/lookup)
GET    /api/scanner/stations       List active stations

# WebSocket (Real-Time Updates)
WS     /api/ws                     Real-time broadcasts

# System
GET    /api/health                 Health check
```

---

## 9. WebSocket Real-Time Updates

MVP note: the iPad PWA polls and does not open this socket. Both cadences are real as of
MVP-P2: `INVENTORY_POLL_MS` (30 s) in `hooks/useInventory.ts`, and 3 s for a receipt being read
(`READING_POLL_MS`) falling back to 30 s for the receipts list, in `hooks/useReceipts.ts`. The
broadcasts below are emitted today and will be consumed post-MVP.

### 9.1 Architecture
The system uses **Redis Pub/Sub** with WebSocket broadcasting for real-time updates.

```
API Endpoint → Redis Publish → Redis Listener → ConnectionManager → WebSocket Clients
```

**Flow:**
1. API endpoint makes a change (create inventory, process receipt)
2. Publishes message to Redis `updates` channel
3. Background Redis listener receives message
4. ConnectionManager broadcasts to all connected WebSocket clients
5. Clients filter messages by `type` and `entity_id`

### 9.2 Connection
Clients connect to the WebSocket endpoint:

```javascript
const ws = new WebSocket('ws://localhost:8000/api/ws');

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);

  // Filter by message type
  if (message.type === 'receipt_status') {
    updateReceiptUI(message);
  } else if (message.type === 'inventory_update') {
    updateInventoryUI(message);
  }
};
```

### 9.3 Message Format
All messages follow a standardized JSON structure:

```json
{
  "type": "receipt_status" | "inventory_update" | "shopping_list_update" | "product_update" | "category_update" | "scanner_action",
  "timestamp": "2026-01-06T12:34:56.789Z",
  "entity_id": "uuid-of-entity, or a category's id",
  "data": {
    // Type-specific payload
  }
}
```

### 9.4 Receipt Status Messages
Broadcast during receipt processing pipeline:

```json
{
  "type": "receipt_status",
  "timestamp": "2026-01-06T12:34:56.789Z",
  "entity_id": "receipt-uuid",
  "data": {
    "receipt_id": "receipt-uuid",
    "status": "processing" | "completed" | "failed" | "confirmed",
    "items_extracted": 5,
    "items_matched": 3,
    "error": null | "error message"
  }
}
```

**Status Transitions:**
1. `processing` - OCR → LLM → Matching pipeline started
2. `completed` - All processing successful, items ready for review
3. `failed` - Error occurred during processing
4. `confirmed` - User confirmed items, inventory created

### 9.5 Inventory Update Messages
Broadcast for all inventory operations:

```json
{
  "type": "inventory_update",
  "timestamp": "2026-01-06T12:34:56.789Z",
  "entity_id": "inventory-item-uuid",
  "data": {
    "inventory_item_id": "inventory-item-uuid",
    "action": "created" | "updated" | "consumed" | "deleted",
    "current_quantity": "750.00",
    "status": "opened",
    "product_name": "Milk 1L"
  }
}
```

**Actions:**
- `created` - New inventory item added
- `updated` - Item properties changed (status, location, etc.)
- `consumed` - Item quantity reduced
- `deleted` - Item removed from inventory

### 9.6 Client-Side Filtering
Since all clients receive all messages, implement client-side filtering:

```javascript
// Filter by entity ID (for specific receipt/item)
if (message.entity_id === currentReceiptId) {
  updateUI(message);
}

// Filter by message type
if (message.type === 'inventory_update' && message.data.action === 'consumed') {
  showNotification(`${message.data.product_name} consumed`);
}
```

### 9.7 Error Handling
The ConnectionManager automatically:
- Removes disconnected clients
- Handles send failures gracefully
- Logs all connection events
- Prevents broadcast failures from affecting HTTP responses

**Reconnection Strategy (Client):**
```javascript
let ws;
let reconnectAttempts = 0;
const maxReconnectDelay = 30000; // 30 seconds

function connect() {
  ws = new WebSocket('ws://localhost:8000/api/ws');

  ws.onopen = () => {
    reconnectAttempts = 0;
    console.log('WebSocket connected');
  };

  ws.onclose = () => {
    const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), maxReconnectDelay);
    reconnectAttempts++;
    setTimeout(connect, delay);
  };
}

connect();
```

### 9.8 Use Cases

**Receipt Processing Progress:**
```
User uploads receipt
→ "processing" message (show spinner)
→ "completed" message (show extracted items)
→ User confirms
→ "confirmed" message (show success, update inventory list)
```

**Real-Time Inventory Sync:**
```
User consumes milk on tablet
→ "consumed" message
→ iPad display updates immediately
→ Shows new quantity and status
```

**Multi-Device Updates:**
```
Family member adds item via phone
→ "created" message
→ Kitchen iPad updates inventory list
→ All devices stay in sync
```

---

## 10. Technology Stack

| Component | Technology |
|-----------|------------|
| Frontend | Next.js 14, PWA (manifest + Home Screen, no service worker), Tailwind |
| Browser floor | **iPadOS / Safari 15+.** Measured broken on Safari 12: Next 14's App Router compiles to a fixed modern target and ignores `browserslist`, and TanStack Query v5 publishes Safari 15 as its floor. See `docs/DEPLOY.md` prerequisites. |
| Backend | FastAPI, Python 3.12 |
| Database | PostgreSQL 15, Alembic |
| Background work | Standalone worker process (`python -m app.worker`) claiming queued receipts (MVP-R3); Celery removed |
| Real-Time | WebSocket + Redis Pub/Sub (emitted today; PWA polls until post-MVP) |
| OCR | MinerU (homelab), pdfplumber for digital PDFs |
| LLM | Any OpenAI-compatible endpoint (vLLM / Ollama); model set by `LLM_MODEL` |
| Product DB | Open Food Facts API |
| Extraction fallback | Generic heuristic line parser (MVP-R3b); vision model under evaluation (MVP-R0) |
| Proxy / TLS | No TLS for MVP. Next.js proxies `/api/*` to the API on the same origin (MVP-F2); Caddy or Traefik post-MVP |

---

## 11. Deployment

`docker-compose.prod.yml` (MVP, plain HTTP on the LAN):
- `frontend` — Next.js standalone, port 17301
- `kyokki-api` — FastAPI (uvicorn), port 17300; runs receipt processing in-process
- `postgres` — Database (no host port)
- `redis` — Pub/sub and scanner state (no host port)

Post-MVP: a reverse proxy with TLS (Caddy or Traefik) in front of `frontend`, which also
carries the WebSocket. Runbook: `docs/DEPLOY.md`.

External services:
- MinerU OCR (your homelab)
- Ollama (your homelab)

---

## Appendix: Finnish Receipt Formats

### Input Handling by File Type

| File Type | Processing | Notes |
|-----------|------------|-------|
| **PDF** | Direct text extraction (pdfplumber) | S-Group digital receipts, clean text |
| **Image (JPG/PNG)** | MinerU OCR | Physical receipts, may need preprocessing |
| **Digital screenshot** | MinerU OCR or direct text | Lidl e-kuitti |

**Note:** Price extraction is deferred to a future version. Initial parsers focus on product identification and quantity only.

### S-Group (Prisma, S-Market, Sale)
**Source:** Digital PDF from S-kaupat  
**Detection:** `S-KAUPAT`, `Prisma`, `S-market`, `Sale`, `HOK-ELANTO`

```
KEVYTMAITOJUOMA LAKTON 1,28
MANGO KEITT/KENT/OSTEEN 1,50
0,386 KG 3,89 €/KG              ← Weight item (line after = weight info)
BARISTA KAURAJUOMA 4,50
3 KPL 1,88 €/KPL                ← Multi-quantity (line after = count)
NORM. 5,64                      ← Original price (skip)
ALENNUS -1,14                   ← Discount (skip or associate)
TOIMITUSMAKSU 11,90 11,90       ← Delivery fee (skip)
```

**Parsing rules:**
- Product line: `NAME PRICE` (price at end)
- Weight line follows: `X,XXX KG Y,YY €/KG`
- Quantity line follows: `X KPL Y,YY €/KPL`
- Skip: `NORM.`, `ALENNUS`, `VÄLISUMMA`, `YHTEENSÄ`, `TOIMITUSMAKSU`

### K-Group (K-market, K-Citymarket, K-Supermarket)
**Source:** Physical receipt photo  
**Detection:** `K-market`, `K-Citymarket`, `K-Supermarket`

```
Pilsner Urquell 4,4% 0,5l tlk    3,04
Tolkkipantti 0,15                0,15    ← Deposit (skip)
  1 KPL    0,15 €/KPL                    ← Quantity detail
Mutti kuoritut tomaatit 400g     3,76
  2 KPL    1,88 €/KPL                    ← 2 items
PLUSSA-TASAERÄ 2 KPL/4,00 EUR          ← Bundle deal header
Pirkka juustor 150g emment-moz   4,30   ← Bundle item
  2 KPL    2,15 €/KPL
PLUSSA-ETU                       0,30-  ← Discount (skip)
```

**Parsing rules:**
- Product line: `Name Price` (mixed case)
- Quantity line indented: `X KPL Y,YY €/KPL`
- Skip: `Tolkkipantti`, `PLUSSA-ETU`, `PLUSSA-TASAERÄ`, `YHTEENSÄ`, `KANTA-ASIAKAS`
- Watch for: Price can have `-` suffix for negative (discounts)

### Lidl
**Source:** Digital e-kuitti (screenshot or PDF)  
**Detection:** `Lidl`, `lidl.fi`

```
Grillimaisteri bratwurst         3,29 B
Lidl Plus -säästösi             -0,37     ← Discount (associate with previous)
Tosco.Bonus.ital.makk.c          4,99 B
Lidl Plus -säästösi             -0,57
Sandels 4,7% 24-pack            28,32 A
Päärynä                          1,48 B
0,436 kg x 3,39 EUR/kg                    ← Weight info SAME LINE pattern
Eridanous halloumi               5,78 B
  2 x 2,89    EUR                         ← Multi-quantity NEXT LINE
Baresa vihr.täyt.oliiv.p         1,32 B
  2 x 0,66    EUR
```

**Parsing rules:**
- Product line: `Name Price VATCode` (A/B/C suffix)
- Discount line: `Lidl Plus -säästösi -X,XX` → associate with previous product
- Weight inline: `X,XXX kg x Y,YY EUR/kg` after product name
- Quantity next line: `X x Y,YY EUR`
- Skip: `YHTEENSÄ`, `Korttimaksu`, `Säästöt`, `ALV%`

### Common Skip Patterns (All Stores)
```python
SKIP_PATTERNS = [
    r'^YHTEENSÄ',           # Total
    r'^VÄLISUMMA',          # Subtotal
    r'^ALV',                # VAT lines
    r'^VEROTON',            # Tax-free
    r'Tolkkipantti',        # Deposit
    r'pantti',              # Deposit
    r'^NORM\.',             # Original price
    r'^ALENNUS',            # Discount
    r'PLUSSA-ETU',          # K-group discount
    r'KANTA-ASIAKAS',       # Loyalty
    r'BONUSTA',             # Bonus
    r'Kortti:',             # Card info
    r'Viite:',              # Reference
    r'TOIMITUSMAKSU',       # Delivery
    r'säästösi',            # Lidl savings (handle specially)
]
```

### Preprocessing Requirements
- **PDF:** Use pdfplumber for text extraction (no OCR needed)
- **Images:** 
  - Deskew if rotated
  - Contrast enhancement for thermal receipts
  - MinerU OCR
- **Quality check:** If OCR confidence < 70%, flag for manual review
