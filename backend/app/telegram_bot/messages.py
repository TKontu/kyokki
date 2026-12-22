"""Reply texts. Plain text only (no parse mode), so product names need no escaping."""

from collections.abc import Sequence
from datetime import datetime, timedelta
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
        "/peru - peruuta edellinen viestillä tehty ostoslistamuutos\n"
        "/ohje - tämä ohje\n"
        "\n"
        "Voit myös kirjoittaa ostoslistasta suomeksi, esim. "
        '"lisää maitoa ja leipää", "mitä kauppalistalla on?" tai "ostin maidon".'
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


def result_text(receipt: ReceiptResponse) -> str:
    """E.g. ``S-ryhmä, 2.1.2026: 49 tuotetta, 3 tunnistettu. Uudet: A, B, … (+38). Tarkista iPadilla.``"""
    items = receipt.items
    matched = sum(1 for item in items if item.product_id is not None)
    noun = "tuote" if len(items) == 1 else "tuotetta"
    lines = [
        f"{_store(receipt)}, {_date(receipt)}: {len(items)} {noun}, {matched} tunnistettu."
    ]

    new_names = [_short(item.name) for item in items if item.product_id is None]
    if new_names:
        shown = ", ".join(new_names[:MAX_NEW_NAMES])
        rest = len(new_names) - MAX_NEW_NAMES
        lines.append(f"Uudet: {shown}, … (+{rest})" if rest > 0 else f"Uudet: {shown}")

    if receipt.extraction_method == "heuristic":
        lines.append(
            "Luettu ilman tekoälymallia; nimet ovat kuitin mukaisia. "
            "Yritä uudelleen iPadilla, kun malli on taas käytettävissä."
        )
    lines.append("Tarkista iPadilla.")
    return "\n".join(lines)[:TELEGRAM_TEXT_LIMIT]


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


def nl_unclear_text() -> str:
    return (
        "En ollut varma, mitä tarkoitit, joten mitään ei muutettu.\n"
        'Kokeile esimerkiksi "lisää maitoa ja leipää", '
        '"mitä kauppalistalla on?" tai "ostin maidon", '
        "tai katso komennot komennolla /ohje."
    )


def nl_unavailable_text() -> str:
    return (
        "Tavallisten viestien ymmärtäminen ei ole juuri nyt käytettävissä. "
        "Komennot (/lista, /lisaa, /ostettu, /ohje) toimivat normaalisti."
    )
