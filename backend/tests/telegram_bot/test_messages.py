"""Reply texts for the Telegram bot."""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.schemas.receipt import ReceiptResponse
from app.telegram_bot import messages


def _receipt(lines: list[dict], **overrides) -> ReceiptResponse:
    data = {
        "id": uuid4(),
        "store_chain": "s-group",
        "purchase_date": date(2026, 1, 2),
        "image_path": "data/receipts/x.pdf",
        "batch_id": None,
        "ocr_raw_text": None,
        "content_sha256": "abc",
        "ocr_structured": {"method": "text", "lines": lines},
        "processing_status": "completed",
        "items_extracted": len(lines),
        "items_matched": sum(1 for line in lines if line.get("product_id")),
        "created_at": datetime(2026, 1, 2, 12, 0),
    }
    data.update(overrides)
    return ReceiptResponse.model_validate(data)


def _line(name: str, matched: bool = False) -> dict:
    return {
        "name": name,
        "quantity": 1,
        "weight_kg": None,
        "category": "dairy",
        "product_id": str(uuid4()) if matched else None,
        "product_name": name.title() if matched else None,
    }


class TestResultText:
    def test_heuristic_receipt_says_it_was_read_without_the_model(self):
        receipt = _receipt(
            [_line("MAITO")],
            ocr_structured={
                "method": "heuristic",
                "fallback_reason": "Model unavailable: timed out",
                "lines": [_line("MAITO")],
            },
        )

        text = messages.result_text(receipt)

        assert "Luettu ilman tekoälymallia; nimet ovat kuitin mukaisia." in text
        assert text.endswith("Tarkista iPadilla.")

    def test_model_read_receipt_has_no_fallback_note(self):
        assert "ilman tekoälymallia" not in messages.result_text(
            _receipt([_line("MAITO")])
        )

    def test_summary_lists_unmatched_names_and_the_rest_as_a_count(self):
        lines = [_line(f"PRODUCT {i}") for i in range(46)] + [
            _line(f"KNOWN {i}", matched=True) for i in range(3)
        ]

        text = messages.result_text(_receipt(lines))

        assert text.startswith("S-ryhmä, 2.1.2026: 49 tuotetta, 3 tunnistettu.")
        assert (
            "Uudet: PRODUCT 0, PRODUCT 1, PRODUCT 2, PRODUCT 3, PRODUCT 4, PRODUCT 5, PRODUCT 6, PRODUCT 7, … (+38)"
            in text
        )
        assert "KNOWN 0" not in text
        assert text.endswith("Tarkista iPadilla.")

    def test_all_matched_has_no_new_line(self):
        text = messages.result_text(_receipt([_line("MAITO", matched=True)]))
        assert "Uudet:" not in text
        assert "1 tuote, 1 tunnistettu." in text

    def test_zero_items_uses_partitive(self):
        text = messages.result_text(_receipt([]))
        assert "0 tuotetta, 0 tunnistettu." in text

    def test_few_unmatched_names_are_listed_without_a_count(self):
        text = messages.result_text(_receipt([_line("MAITO"), _line("LEIPÄ")]))
        assert "Uudet: MAITO, LEIPÄ\n" in text + "\n"
        assert "(+" not in text

    @pytest.mark.parametrize(
        ("chain", "expected"),
        [
            ("s-group", "S-ryhmä"),
            ("k-group", "K-ryhmä"),
            ("lidl", "Lidl"),
            ("tokmanni", "Tokmanni"),
            (None, "Tuntematon kauppa"),
            ("", "Tuntematon kauppa"),
            ("prisma", "Prisma"),
        ],
    )
    def test_store_names_in_finnish(self, chain, expected):
        text = messages.result_text(_receipt([_line("MAITO")], store_chain=chain))
        assert text.startswith(f"{expected}, ")

    def test_unknown_store_and_date(self):
        text = messages.result_text(
            _receipt([_line("MAITO")], store_chain=None, purchase_date=None)
        )
        assert text.startswith(
            "Tuntematon kauppa, päivämäärää ei luettu: 1 tuote, 0 tunnistettu."
        )

    def test_long_names_stay_under_telegram_limit(self):
        lines = [_line("X" * 500) for _ in range(40)]
        assert (
            len(messages.result_text(_receipt(lines))) <= messages.TELEGRAM_TEXT_LIMIT
        )


class TestOtherTexts:
    def test_unknown_chat_reveals_only_the_chat_id(self):
        text = messages.unknown_chat_text(-100123)
        assert "-100123" in text
        assert "TELEGRAM_ALLOWED_CHAT_IDS" in text
        assert "kyokki-telegram" in text

    def test_help_asks_for_photos_as_files_and_lists_finnish_commands(self):
        text = messages.help_text()
        assert "PDF" in text
        assert "tiedostona" in text
        for cmd in ("/lista", "/lisaa", "/ostettu", "/kaytetty", "/peru", "/ohje"):
            assert cmd in text
        assert "lisää maitoa ja leipää" in text

    def test_received_mentions_queue_position(self):
        assert "luetaan" in messages.received_text(0)
        assert "2 edellä" in messages.received_text(2)

    def test_duplicate_of_completed_receipt_repeats_the_result(self):
        receipt = _receipt([_line("MAITO")])
        text = messages.duplicate_text(receipt)
        assert text.startswith("Kuitti on jo vastaanotettu.")
        assert "1 tuote, 0 tunnistettu" in text

    def test_duplicate_still_processing(self):
        receipt = _receipt([], processing_status="processing", ocr_structured=None)
        assert "luetaan yhä" in messages.duplicate_text(receipt)

    def test_duplicate_still_queued(self):
        receipt = _receipt([], processing_status="queued", ocr_structured=None)
        assert "luetaan yhä" in messages.duplicate_text(receipt)

    def test_duplicate_failed(self):
        receipt = _receipt([], processing_status="failed", ocr_structured=None)
        text = messages.duplicate_text(receipt)
        assert "jo vastaanotettu" in text
        assert "ei voitu lukea" in text

    def test_failure_is_short(self):
        text = messages.failure_text("Receipt processing failed: " + "x" * 1000)
        assert text.startswith("Kuittia ei voitu lukea.")
        assert len(text) < 400

    def test_failure_text_with_no_reason(self):
        text = messages.failure_text(None)
        assert text.startswith("Kuittia ei voitu lukea.")

    def test_failure_text_for_a_deleted_receipt(self):
        text = messages.failure_text("the receipt was deleted")
        assert text.startswith("Kuitti poistettiin.")

    def test_failure_text_for_a_superseded_receipt_says_busy(self):
        reason = (
            "The receipt stopped processing (failed as stale or queued again) "
            "before the read finished"
        )
        text = messages.failure_text(reason)
        assert "varattu" in text.lower()

    @pytest.mark.parametrize(
        "reason",
        [
            "Receipt processing failed: ConnectionError: "
            "http://192.168.0.94:9292/v1/chat/completions",
            "Receipt processing failed: HTTPStatusError: 503 Service Unavailable "
            "for url 'http://gateway.internal:9292/v1'",
            "Receipt processing failed: TimeoutError: read timed out after 90s "
            "from 10.0.0.5:8008",
            "Receipt processing failed: KeyError: 'model_name_override'",
        ],
    )
    def test_failure_text_never_echoes_gateway_internals(self, reason):
        text = messages.failure_text(reason)

        assert "http://" not in text
        assert "https://" not in text
        assert "192.168" not in text
        assert "10.0.0.5" not in text
        assert "ConnectionError" not in text
        assert "HTTPStatusError" not in text
        assert "TimeoutError" not in text
        assert "KeyError" not in text
        assert "9292" not in text
        assert "503" not in text
        assert text.startswith("Kuittia ei voitu lukea.")

    def test_review_link_is_appended_when_a_public_url_is_set(self):
        receipt_id = uuid4()
        text = messages.with_review_link(
            "Tarkista iPadilla.", "https://kyokki.example", receipt_id
        )
        assert (
            text == f"Tarkista iPadilla.\nhttps://kyokki.example/receipt/{receipt_id}"
        )

    def test_review_link_has_no_double_slash(self):
        receipt_id = uuid4()
        text = messages.with_review_link("x", "https://kyokki.example/", receipt_id)
        assert text == f"x\nhttps://kyokki.example/receipt/{receipt_id}"

    @pytest.mark.parametrize("public_url", ["", None])
    def test_no_review_link_without_a_public_url(self, public_url):
        assert messages.with_review_link("x", public_url, uuid4()) == "x"

    def test_review_link_survives_the_telegram_limit(self):
        receipt_id = uuid4()
        long_text = messages.result_text(
            _receipt([_line("X" * 500) for _ in range(40)])
        )
        text = messages.with_review_link(
            long_text, "https://kyokki.example", receipt_id
        )
        assert len(text) <= messages.TELEGRAM_TEXT_LIMIT
        assert text.endswith(f"\nhttps://kyokki.example/receipt/{receipt_id}")

    def test_unsupported_and_too_large(self):
        assert "PDF" in messages.unsupported_text()
        assert "20 MB" in messages.too_large_text()


class TestCommandTexts:
    def test_units_are_displayed_in_finnish(self):
        rows = [
            SimpleNamespace(
                name="Kananmuna", quantity=Decimal("6"), unit="pcs", priority="normal"
            ),
            SimpleNamespace(
                name="Suola", quantity=Decimal("2"), unit="tsp", priority="urgent"
            ),
            SimpleNamespace(
                name="Öljy", quantity=Decimal("1"), unit="tbsp", priority="low"
            ),
            SimpleNamespace(
                name="Maito", quantity=Decimal("10"), unit="dl", priority="normal"
            ),
        ]
        assert messages.shopping_list_text(rows).splitlines() == [
            "1. Kananmuna — 6 kpl",
            "2. Suola — 2 tl (kiireellinen)",
            "3. Öljy — 1 rkl (matala)",
            "4. Maito — 10 dl",
        ]
        assert "2 tl" in messages.added_text("Suola", Decimal("2"), "tsp", linked=True)
        assert "1 rkl" in messages.added_text(
            "Öljy", Decimal("1"), "tbsp", linked=False
        )
        assert "6 → 5 kpl" in messages.used_text(
            "Kananmuna", Decimal("6"), Decimal("5"), "pcs"
        )
        assert "2 tl" in messages.used_needs_amount_text("Suola", "tsp")
        assert "1 rkl" in messages.insufficient_text("Öljy", Decimal("1"), "tbsp")

    def test_no_such_number_singular_and_plural(self):
        assert "1 rivi." in messages.no_such_number_text(5, 1)
        assert "3 riviä." in messages.no_such_number_text(5, 3)

    def test_unknown_unit_lists_finnish_units(self):
        text = messages.unknown_unit_text("pullo")
        assert "'pullo'" in text
        for unit in ("tl", "rkl", "kpl"):
            assert unit in text


@pytest.mark.parametrize(
    ("start", "text"),
    [
        (None, "Odotetaan näytönohjainta."),
        (
            datetime(2026, 12, 20, 14, 10, tzinfo=UTC),
            "Odotetaan näytönohjainta. Lukeminen alkaa arviolta klo 16:10.",
        ),
        # 22:30 UTC is already Monday in Helsinki
        (
            datetime(2026, 12, 20, 22, 30, tzinfo=UTC),
            "Odotetaan näytönohjainta. Lukeminen alkaa arviolta maanantaina klo 00:30.",
        ),
        # A week on, the weekday alone would read as today
        (
            datetime(2026, 12, 27, 7, 5, tzinfo=UTC),
            "Odotetaan näytönohjainta. Lukeminen alkaa arviolta 27. joulukuuta klo 09:05.",
        ),
    ],
)
def test_the_wait_names_its_start_in_helsinki_time(start, text):
    now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    assert messages.gpu_waiting_text(start, now) == text


@pytest.mark.parametrize(
    ("day_offset", "expected_weekday"),
    [
        (1, "maanantaina"),
        (2, "tiistaina"),
        (3, "keskiviikkona"),
        (4, "torstaina"),
        (5, "perjantaina"),
        (6, "lauantaina"),
    ],
)
def test_gpu_waiting_finnish_weekdays(day_offset, expected_weekday):
    # 2026-12-20 is a Sunday
    now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    start = datetime(2026, 12, 20 + day_offset, 10, 0, tzinfo=UTC)
    assert f"arviolta {expected_weekday} klo 12:00." in messages.gpu_waiting_text(
        start, now
    )


def test_gpu_waiting_sunday_weekday():
    # 2026-12-21 is Monday; 2026-12-27 is Sunday (6 days later)
    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    start = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)
    assert "arviolta sunnuntaina klo 12:00." in messages.gpu_waiting_text(start, now)


@pytest.mark.parametrize(
    ("month", "expected_month"),
    [
        (1, "tammikuuta"),
        (2, "helmikuuta"),
        (3, "maaliskuuta"),
        (4, "huhtikuuta"),
        (5, "toukokuuta"),
        (6, "kesäkuuta"),
        (7, "heinäkuuta"),
        (8, "elokuuta"),
        (9, "syyskuuta"),
        (10, "lokakuuta"),
        (11, "marraskuuta"),
        (12, "joulukuuta"),
    ],
)
def test_gpu_waiting_finnish_months(month, expected_month):
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    start = datetime(2026 if month > 1 else 2027, month, 15, 10, 0, tzinfo=UTC)
    assert f"15. {expected_month} klo " in messages.gpu_waiting_text(start, now)


class TestPlainMessageTexts:
    def test_understood_add_formats_optional_amounts_and_units(self):
        text = messages.understood_add_text(
            [
                ("maito", Decimal("2"), "l"),
                ("kananmuna", Decimal("6"), "pcs"),
                ("leipä", None, None),
            ]
        )
        assert text == "Ymmärsin: lisää maito (2 l), kananmuna (6 kpl), leipä."

    def test_understood_bought_and_list(self):
        assert messages.understood_list_text() == "Ymmärsin: näytä ostoslista."
        assert (
            messages.understood_bought_text(["maito", "leipä"])
            == "Ymmärsin: merkitse ostetuksi maito, leipä."
        )

    def test_plain_action_reply_respects_undo_and_limit(self):
        reply = messages.plain_action_reply(
            "Ymmärsin: lisää maito.", ["Lisätty maito."], can_undo=True
        )
        assert reply.startswith("Ymmärsin: lisää maito.")
        assert "/peru" in reply

        no_undo = messages.plain_action_reply(
            "Ymmärsin: näytä ostoslista.", ["Ostoslista on tyhjä."], can_undo=False
        )
        assert "/peru" not in no_undo

        huge = messages.plain_action_reply(
            "Ymmärsin: lisää.", ["X" * 5000], can_undo=True
        )
        assert len(huge) <= messages.TELEGRAM_TEXT_LIMIT

    def test_undo_unclear_and_unavailable_texts(self):
        assert messages.undone_add_text(["Maito", "Leipä"]) == (
            "Peruttu: poistettu listalta Maito, Leipä."
        )
        assert messages.undone_bought_text(["Maito"]) == (
            "Peruttu: palautettu listalle Maito."
        )
        assert messages.nothing_to_undo_text() == "Ei peruttavaa muutosta."
        assert "mitään ei muutettu" in messages.nl_unclear_text().lower()
        assert "/ohje" in messages.nl_unclear_text()
        assert "/lista" in messages.nl_unavailable_text()
        assert "/lisaa" in messages.nl_unavailable_text()
