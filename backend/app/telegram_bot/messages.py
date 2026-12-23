"""Reply texts. Plain text only (no parse mode), so product names need no escaping."""

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from app.schemas.receipt import ReceiptResponse, ReceiptStatus
from app.services.runout import TZ

TELEGRAM_TEXT_LIMIT = 4096
MAX_NEW_NAMES = 8
MAX_NAME_CHARS = 60

_STORE_NAMES = {
    "s-group": "S-ryhmä",
    "k-group": "K-ryhmä",
    "lidl": "Lidl",
    "tokmanni": "Tokmanni",
}

_UNIT_LABELS = {
    "pcs": "kpl",
    "tsp": "tl",
    "tbsp": "rkl",
}

_LOCATION_LABELS = {
    "main_fridge": "jääkaappi",
    "fridge": "jääkaappi",
    "freezer": "pakastin",
    "pantry": "kuivakaappi",
    "counter": "työtaso",
}

_WEEKDAYS = (
    "maanantaina",
    "tiistaina",
    "keskiviikkona",
    "torstaina",
    "perjantaina",
    "lauantaina",
    "sunnuntaina",
)

_MONTHS = (
    "",
    "tammikuuta",
    "helmikuuta",
    "maaliskuuta",
    "huhtikuuta",
    "toukokuuta",
    "kesäkuuta",
    "heinäkuuta",
    "elokuuta",
    "syyskuuta",
    "lokakuuta",
    "marraskuuta",
    "joulukuuta",
)


def unit_text(unit: str) -> str:
    """Display canonical units in natural Finnish (``pcs`` -> ``kpl``, ``tsp`` -> ``tl``)."""
    return _UNIT_LABELS.get(unit, unit)


def location_text(location: str) -> str:
    """Display storage locations in Finnish."""
    return _LOCATION_LABELS.get(location, location)


def _expiry_text(expiry_date: date, *, today: date | None = None) -> str:
    ref = today or date.today()
    date_str = f"{expiry_date.day}.{expiry_date.month}.{expiry_date.year}"
    if expiry_date < ref:
        return f"vanhentunut {date_str}"
    if expiry_date == ref:
        return f"tänään ({date_str})"
    if expiry_date == ref + timedelta(days=1):
        return f"huomenna ({date_str})"
    return date_str


def help_text() -> str:
    return (
        "Jaa kuitit tänne, niin Kyokki lukee ne.\n"
        "- Tilaus-PDF:t (S-kaupat, K-Ruoka)\n"
        "- S-ryhmän ja K-Plussan sovelluskuitit tai kuvakaappaukset\n"
        "- Valokuvat paperikuiteista, mieluiten tiedostona (pakkaamattomana)\n"
        "Saat yhteenvedon, kun kuitti on luettu. Tarkista se iPadilla.\n"
        "\n"
        "Komennot (myös englanninkieliset komennot toimivat):\n"
        "/lista - ostoslista numeroituna\n"
        "/lisaa <nimi> [määrä] [yksikkö] - lisää listalle, esim. /lisaa maito 2 l\n"
        "/ostettu <numero tai nimi> - merkitse rivi ostetuksi, esim. /ostettu 2\n"
        "/kaytetty <nimi> [määrä] [yksikkö] - kirjaa käytetyksi, esim. /kaytetty maito 2 dl\n"
        "/varasto [nimi] - tarkista varasto, esim. /varasto maito\n"
        "/vanhenevat [päivät] - pian vanhenevat tuotteet, esim. /vanhenevat 7\n"
        "/peru - peruuta edellinen viestillä tehty ostoslistamuutos\n"
        "/ohje - tämä ohje\n"
        "\n"
        "Voit myös kirjoittaa suomeksi, esim. "
        '"lisää maitoa ja leipää", "mitä kauppalistalla on?", '
        '"ostin maidon", "onko meillä maitoa?" tai "mikä vanhenee?".'
    )


def unknown_chat_text(chat_id: int) -> str:
    return (
        f"Tämä botti on yksityinen. Keskustelutunnuksesi on {chat_id}.\n"
        "Ota se käyttöön lisäämällä tunnus asetukseen TELEGRAM_ALLOWED_CHAT_IDS "
        "ja käynnistämällä kyokki-telegram uudelleen."
    )


def received_text(ahead: int) -> str:
    if ahead <= 0:
        return "Vastaanotettu, luetaan kuittia…"
    return f"Vastaanotettu, jonossa ({ahead} edellä)…"


def gpu_waiting_text(start: datetime | None, now: datetime) -> str:
    """The receipt waits for the GPU (GQ2); ``start`` None when nobody knows how long."""
    if start is None:
        return "Odotetaan näytönohjainta."
    local, today = start.astimezone(TZ), now.astimezone(TZ).date()
    if local.date() == today:
        day = ""
    elif local.date() < today + timedelta(days=7):
        day = f"{_WEEKDAYS[local.weekday()]} "
    else:
        day = f"{local.day}. {_MONTHS[local.month]} "
    return f"Odotetaan näytönohjainta. Lukeminen alkaa arviolta {day}klo {local:%H:%M}."


def gpu_refused_text() -> str:
    return (
        "Kuitti on tallennettu, mutta lukeminen on pysähtynyt. "
        "Tarkista palvelimen asetukset."
    )


def unsupported_text() -> str:
    return (
        "Tiedostotyyppiä ei tueta. Lähetä kuitti PDF-, JPEG-, PNG- tai WebP-tiedostona."
    )


def too_large_text() -> str:
    return (
        "Tiedosto on yli 20 MB, jota botit eivät voi ladata. Lähetä pienempi tiedosto."
    )


def download_failed_text() -> str:
    return "Tiedoston lataus Telegramista epäonnistui. Yritä lähettää se uudelleen."


def failure_text(reason: str | None) -> str:
    """A cook-facing sentence for a failed receipt.

    ``reason`` may be the raw error stored on the receipt, which can carry pipeline
    internals (a gateway URL, an HTTP status, an exception string, a model name). This
    never echoes any part of it back; it only classifies it into one of a few fixed,
    safe sentences. The caller is responsible for logging the raw reason, at INFO.
    """
    lowered = (reason or "").lower()
    if "deleted" in lowered:
        text = "Kuitti poistettiin. Skannaa se uudelleen, jos se on vielä tallessa."
    elif (
        "stale" in lowered
        or "queued again" in lowered
        or "stopped processing" in lowered
    ):
        text = (
            "Lukija on varattu, yritä myöhemmin uudelleen. "
            "Kuitti on tallennettu; yritä uudelleen iPadilla."
        )
    else:
        text = "Kuittia ei voitu lukea. Se on tallennettu; yritä uudelleen iPadilla."
    return text[:TELEGRAM_TEXT_LIMIT]


def _store(receipt: ReceiptResponse) -> str:
    chain = receipt.store_chain
    if not chain:
        return "Tuntematon kauppa"
    return _STORE_NAMES.get(chain, chain[:1].upper() + chain[1:])


def _date(receipt: ReceiptResponse) -> str:
    day = receipt.purchase_date
    if day is None:
        return "päivämäärää ei luettu"
    return f"{day.day}.{day.month}.{day.year}"


def _short(name: str) -> str:
    return name if len(name) <= MAX_NAME_CHARS else name[: MAX_NAME_CHARS - 1] + "…"


EMPTY_REPLY_MARKUP: dict[str, Any] = {"inline_keyboard": []}
_EXACT_MATCH_SOURCES = frozenset({"alias", "name"})


def is_telegram_confirmable(receipt: ReceiptResponse) -> bool:
    """True iff every food line matched by an exact key and the receipt can be confirmed from Telegram."""
    if receipt.processing_status != ReceiptStatus.COMPLETED:
        return False
    if receipt.extraction_method == "heuristic":
        return False
    food_items = [item for item in receipt.items if not item.non_food]
    if not food_items:
        return False
    return all(
        item.product_id is not None
        and item.match_source in _EXACT_MATCH_SOURCES
        and item.suggestion is None
        and item.quantity > 0
        for item in food_items
    )


def receipt_confirm_markup(receipt_id: UUID) -> dict[str, Any]:
    """Inline keyboard offering one-tap confirmation or iPad review (CL1)."""
    return {
        "inline_keyboard": [
            [
                {
                    "text": "Vahvista varastoon",
                    "callback_data": f"rc:{receipt_id.hex}",
                },
                {
                    "text": "Tarkista iPadilla",
                    "callback_data": f"rr:{receipt_id.hex}",
                },
            ]
        ]
    }


def _receipt_summary_line(receipt: ReceiptResponse) -> str:
    items = receipt.items
    matched = sum(1 for item in items if item.product_id is not None)
    noun = "tuote" if len(items) == 1 else "tuotetta"
    return (
        f"{_store(receipt)}, {_date(receipt)}: {len(items)} {noun}, "
        f"{matched} tunnistettu."
    )


def result_text(
    receipt: ReceiptResponse, *, allow_telegram_confirm: bool = True
) -> str:
    """E.g. ``S-ryhmä, 2.1.2026: 49 tuotetta, 3 tunnistettu. Uudet: A, B, … (+38). Tarkista iPadilla.``"""
    items = receipt.items
    lines = [_receipt_summary_line(receipt)]

    new_names = [
        _short(item.name)
        for item in items
        if item.product_id is None and not item.non_food
    ]
    if new_names:
        shown = ", ".join(new_names[:MAX_NEW_NAMES])
        rest = len(new_names) - MAX_NEW_NAMES
        lines.append(f"Uudet: {shown}, … (+{rest})" if rest > 0 else f"Uudet: {shown}")

    if receipt.extraction_method == "heuristic":
        lines.append(
            "Luettu ilman tekoälymallia; nimet ovat kuitin mukaisia. "
            "Yritä uudelleen iPadilla, kun malli on taas käytettävissä."
        )
    if receipt.processing_status == ReceiptStatus.CONFIRMED:
        lines.append("Vahvistettu varastoon.")
    elif allow_telegram_confirm and is_telegram_confirmable(receipt):
        lines.append(
            "Kaikki rivit tunnistettu. Vahvista varastoon alta tai tarkista iPadilla."
        )
    else:
        lines.append("Tarkista iPadilla.")
    return "\n".join(lines)[:TELEGRAM_TEXT_LIMIT]


def receipt_confirmed_text(receipt: ReceiptResponse, items_created: int) -> str:
    noun = "tuote" if items_created == 1 else "tuotetta"
    lines = [
        _receipt_summary_line(receipt),
        f"Vahvistettu varastoon Telegramista ({items_created} {noun} lisätty).",
    ]
    return "\n".join(lines)[:TELEGRAM_TEXT_LIMIT]


def receipt_not_ready_text() -> str:
    return "Kuitti ei ole vielä valmis vahvistettavaksi."


def receipt_confirm_failed_text() -> str:
    return "Kuitin vahvistus epäonnistui. Tarkista kuitti iPadilla."


def callback_confirmed_text(items_created: int) -> str:
    noun = "tuote" if items_created == 1 else "tuotetta"
    return f"Vahvistettu varastoon ({items_created} {noun})."


def callback_already_confirmed_text() -> str:
    return "Kuitti on jo vahvistettu."


def callback_needs_ipad_text() -> str:
    return "Kuitti vaatii tarkistuksen iPadilla."


def callback_not_ready_text() -> str:
    return "Kuitti ei ole vielä valmis."


def callback_deleted_text() -> str:
    return "Kuitti on poistettu."


def callback_invalid_text() -> str:
    return "Toiminto ei kelpaa tai epäonnistui."


def callback_dismissed_text() -> str:
    return "Tarkista kuitti iPadilla."


def review_url(public_url: str | None, receipt_id: UUID) -> str | None:
    """The receipt's review page on the PWA, or None when no public URL is configured."""
    base = (public_url or "").strip().rstrip("/")
    if not base:
        return None
    return f"{base}/receipt/{receipt_id}"


def with_review_link(text: str, public_url: str | None, receipt_id: UUID) -> str:
    """``text`` ending with a line linking to the review page (CL5), within the limit."""
    url = review_url(public_url, receipt_id)
    if url is None:
        return text
    link = "\n" + url
    return text[: TELEGRAM_TEXT_LIMIT - len(link)] + link


def duplicate_text(receipt: ReceiptResponse) -> str:
    status = receipt.processing_status
    if status in (ReceiptStatus.COMPLETED, ReceiptStatus.CONFIRMED):
        return "Kuitti on jo vastaanotettu.\n" + result_text(receipt)
    if status == ReceiptStatus.FAILED:
        return (
            "Kuitti on jo vastaanotettu, mutta sitä ei voitu lukea. "
            "Yritä uudelleen iPadilla."
        )
    return "Kuitti on jo vastaanotettu, sitä luetaan yhä."


# Commands (CL3)

MAX_CANDIDATES = 5
_PRIORITY_NOTES = {"urgent": " (kiireellinen)", "low": " (matala)"}


def amount_text(value: Decimal) -> str:
    """``2.00`` as ``2``, ``1.50`` as ``1.5``: no trailing zeros, no exponent."""
    text = format(Decimal(value), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def shopping_list_text(rows: Sequence[Any]) -> str:
    """Numbered open lines, ``1. Maito — 2 l (kiireellinen)``, in the order given."""
    lines = [
        f"{number}. {_short(str(row.name))} — {amount_text(row.quantity)} {unit_text(str(row.unit))}"
        f"{_PRIORITY_NOTES.get(str(row.priority), '')}"
        for number, row in enumerate(rows, start=1)
    ]
    return "\n".join(lines)[:TELEGRAM_TEXT_LIMIT]


def list_empty_text() -> str:
    return "Ostoslista on tyhjä."


def added_text(name: str, quantity: Decimal, unit: str, *, linked: bool) -> str:
    link = (
        "yhdistetty tuotteeseen"
        if linked
        else "ei yhdistetty tuotteeseen, joten varaston täydennys ei kuittaa sitä ostetuksi"
    )
    return (
        f"Lisätty {_short(name)} — {amount_text(quantity)} {unit_text(unit)} ({link})."
    )


def add_usage_text() -> str:
    return "Kerro mitä lisätään, esim. /lisaa maito tai /lisaa maito 2 l."


def unknown_unit_text(unit: str) -> str:
    return (
        f"Tuntematon yksikkö {_short(unit)!r}. "
        "Käytä yksikköä l, dl, cl, ml, kg, g, tl, rkl tai kpl."
    )


def bought_usage_text() -> str:
    return (
        "Kerro mikä rivi, esim. /ostettu 2 (numero komennosta /lista) "
        "tai /ostettu maito."
    )


def bought_text(name: str) -> str:
    return f"Merkitty ostetuksi: {_short(name)}."


def list_changed_text() -> str:
    return (
        "Lista on muuttunut viimeisimmän /lista-komennon jälkeen. "
        "Lähetä /lista ja yritä uudelleen."
    )


def no_such_number_text(number: int, count: int) -> str:
    noun = "rivi" if count == 1 else "riviä"
    return f"Riviä {number} ei ole: viimeisimmässä /lista-viestissä oli {count} {noun}."


def bought_not_found_text(name: str) -> str:
    return f"Listalla ei ole riviä nimeltä {_short(name)!r}. Katso lista komennolla /lista."


def bought_ambiguous_text(names: Sequence[str]) -> str:
    shown = ", ".join(_short(name) for name in names[:MAX_CANDIDATES])
    rest = len(names) - MAX_CANDIDATES
    more = f", … (+{rest})" if rest > 0 else ""
    return f"Useampi rivi täsmää: {shown}{more}. Lähetä /lista ja kuittaa numerolla."


def used_usage_text() -> str:
    return "Kerro mitä käytettiin, esim. /kaytetty kananmunat tai /kaytetty maito 2 dl."


def used_text(name: str, before: Decimal, after: Decimal, unit: str) -> str:
    return (
        f"Käytetty {_short(name)}: {amount_text(before)} → "
        f"{amount_text(after)} {unit_text(unit)}."
    )


def used_needs_amount_text(name: str, unit: str) -> str:
    return (
        f"Kuinka paljon tuotetta {_short(name)} käytettiin? "
        f"Lisää määrä, esim. /kaytetty {_short(name).lower()} 2 {unit_text(unit)}."
    )


def not_found_text(name: str) -> str:
    return f"Tuotetta nimeltä {_short(name)!r} ei löytynyt. Mitään ei muutettu."


def ambiguous_text(name: str, candidates: Sequence[str]) -> str:
    lines = [
        f"Mikä näistä on {_short(name)!r}? Mitään ei muutettu. Kokeile jotain näistä:"
    ]
    lines.extend(f"- {_short(candidate)}" for candidate in candidates[:MAX_CANDIDATES])
    return "\n".join(lines)


def insufficient_text(name: str, available: Decimal, unit: str) -> str:
    return (
        f"Varastossa on vain {amount_text(available)} {unit_text(unit)} "
        f"tuotetta {_short(name)}. Mitään ei muutettu."
    )


def invalid_consume_text(reason: str) -> str:
    return f"Mitään ei muutettu: {reason[:200]}"


# Plain-message shopping replies & undo (MS2)


def understood_list_text() -> str:
    return "Ymmärsin: näytä ostoslista."


def understood_add_text(
    items: Sequence[tuple[str, Decimal | None, str | None]],
) -> str:
    parts: list[str] = []
    for name, amount, unit in items:
        label = _short(name)
        if amount is not None and unit is not None:
            parts.append(f"{label} ({amount_text(amount)} {unit_text(unit)})")
        elif amount is not None:
            parts.append(f"{label} ({amount_text(amount)})")
        else:
            parts.append(label)
    return f"Ymmärsin: lisää {', '.join(parts)}."[:TELEGRAM_TEXT_LIMIT]


def understood_bought_text(targets: Sequence[str]) -> str:
    shown = ", ".join(_short(target) for target in targets)
    return f"Ymmärsin: merkitse ostetuksi {shown}."[:TELEGRAM_TEXT_LIMIT]


def plain_action_reply(
    understood: str,
    lines: Sequence[str],
    *,
    can_undo: bool,
) -> str:
    parts = [understood, *lines]
    if can_undo:
        parts.append("Voit perua komennolla /peru.")
    return "\n".join(parts)[:TELEGRAM_TEXT_LIMIT]


def undone_add_text(names: Sequence[str]) -> str:
    shown = ", ".join(_short(name) for name in names)
    return f"Peruttu: poistettu listalta {shown}."[:TELEGRAM_TEXT_LIMIT]


def undone_bought_text(names: Sequence[str]) -> str:
    shown = ", ".join(_short(name) for name in names)
    return f"Peruttu: palautettu listalle {shown}."[:TELEGRAM_TEXT_LIMIT]


def nothing_to_undo_text() -> str:
    return "Ei peruttavaa muutosta."


# Stock & expiring replies (MS3)


def stock_empty_text() -> str:
    return "Varasto on tyhjä."


def stock_not_found_text(name: str) -> str:
    return f"Tuotetta nimeltä {_short(name)!r} ei löytynyt."


def stock_product_empty_text(name: str) -> str:
    return f"Tuotetta {_short(name)} ei ole tällä hetkellä varastossa."


def _format_stock_row_detail(row: Any, *, today: date | None = None) -> str:
    unit = unit_text(str(row.unit))
    total = f"{amount_text(row.total)} {unit}"
    locations: dict[str, Decimal] = getattr(row, "locations", {}) or {}
    if len(locations) == 1:
        only_loc = next(iter(locations))
        loc_part = location_text(only_loc)
    elif locations:
        loc_part = ", ".join(
            f"{location_text(loc)} {amount_text(qty)} {unit}"
            for loc, qty in locations.items()
        )
    else:
        loc_part = ""
    expiry = _expiry_text(row.earliest_expiry, today=today)
    if loc_part:
        return f"{total} ({loc_part}), vanhin {expiry}"
    return f"{total}, vanhin {expiry}"


def stock_product_text(
    name: str,
    rows: Sequence[Any],
    *,
    today: date | None = None,
) -> str:
    if not rows:
        return stock_product_empty_text(name)
    if len(rows) == 1:
        detail = _format_stock_row_detail(rows[0], today=today)
        return f"{_short(name)}: {detail}."[:TELEGRAM_TEXT_LIMIT]
    lines = [f"{_short(name)}:"]
    for row in rows:
        lines.append(f"- {_format_stock_row_detail(row, today=today)}")
    return "\n".join(lines)[:TELEGRAM_TEXT_LIMIT]


def stock_summary_text(
    rows: Sequence[Any],
    *,
    limit: int = 20,
    today: date | None = None,
) -> str:
    if not rows:
        return stock_empty_text()
    shown = rows[:limit]
    rest = len(rows) - len(shown)
    lines = [
        f"- {_short(str(row.product_name))} — "
        f"{amount_text(row.total)} {unit_text(str(row.unit))} "
        f"({_expiry_text(row.earliest_expiry, today=today)})"
        for row in shown
    ]
    if rest > 0:
        lines.append(f"… (+{rest} muuta)")
    return "\n".join(lines)[:TELEGRAM_TEXT_LIMIT]


def expiring_usage_text() -> str:
    return "Anna päivien määrä väliltä 1–30, esim. /vanhenevat tai /vanhenevat 7."


def expiring_empty_text(days: int) -> str:
    return f"Ei vanhenevia tuotteita {days} päivän sisällä."


def expiring_list_text(
    items: Sequence[Any],
    *,
    days: int,
    today: date | None = None,
) -> str:
    if not items:
        return expiring_empty_text(days)
    lines = [f"Vanhenevat ({days} pv):"]
    for item in items:
        expiry = _expiry_text(item.expiry_date, today=today)
        lines.append(f"- {_short(str(item.name))} — {expiry}")
    return "\n".join(lines)[:TELEGRAM_TEXT_LIMIT]


def understood_stock_text(query: str | None) -> str:
    if query:
        return f"Ymmärsin: tarkista varasto ({_short(query)})."[:TELEGRAM_TEXT_LIMIT]
    return "Ymmärsin: näytä varasto."


def understood_expiring_text(days: int | None) -> str:
    if days is not None:
        return f"Ymmärsin: näytä vanhenevat tuotteet ({days} pv)."
    return "Ymmärsin: näytä pian vanhenevat tuotteet."


def nl_unclear_text() -> str:
    return (
        "En ollut varma, mitä tarkoitit, joten mitään ei muutettu.\n"
        'Kokeile esimerkiksi "lisää maitoa ja leipää", '
        '"mitä kauppalistalla on?", "ostin maidon", '
        '"onko meillä maitoa?" tai "mikä vanhenee?", '
        "tai katso komennot komennolla /ohje."
    )


def nl_unavailable_text() -> str:
    return (
        "Tavallisten viestien ymmärtäminen ei ole juuri nyt käytettävissä. "
        "Komennot (/lista, /lisaa, /ostettu, /varasto, /vanhenevat, /ohje) "
        "toimivat normaalisti."
    )
