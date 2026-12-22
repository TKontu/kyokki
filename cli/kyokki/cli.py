"""``kyokki``: the argparse front end. Parse, call the API, print, return an exit code."""

import argparse
import math
import os
import shlex
import sys
import textwrap
import typing
from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation

import httpx

from kyokki import api, commands, idempotency, output
from kyokki.api import USAGE, Api, CliError

LOCATIONS = ["main_fridge", "freezer", "pantry"]
PRIORITIES = ["urgent", "normal", "low"]
EXPORT_FORMATS = ["text", "markdown"]
IMPORT_FORMATS = ["auto", "json_ld", "howtocook"]
UNITS_HELP = (
    "dl, tsp, tbsp, g, pcs (l, ml, kg and the like are converted by the server)"
)
MAX_KEY_LENGTH = 255

EXIT_CODES = """\
exit codes:
  0 ok
  1 error: cannot reach the server, a 5xx, an answer that is not the expected
    JSON, or a change sent that got no answer (it may have been applied)
  2 usage: bad arguments, or the API rejected the request (400 invalid, 422)
  3 not found: nothing matches the name, or no product has the id
  4 ambiguous name: the candidates are printed on stdout
  5 insufficient stock
  6 conflict: the name belongs to another product, or a reused Idempotency-Key
  7 auth: missing or unknown token (401), or a read token on a write (403)"""

ENVIRONMENT = """\
environment:
  KYOKKI_URL    base URL of the Kyokki server (overridden by --url)
  KYOKKI_TOKEN  API token (overridden by --token); sent as a Bearer header only"""


def epilog(*examples: str, extra: str = "", exit_codes: str = EXIT_CODES) -> str:
    lines = ["examples:", *(f"  {example}" for example in examples)]
    parts = ["\n".join(lines)]
    if extra:
        parts.append(extra)
    parts.append(exit_codes)
    return "\n\n".join(parts)


NOT_HERE = "does not occur for this command"


def shopping_exit_codes(
    *,
    answer: str = "JSON",
    changes: bool = True,
    usage: str = "the API rejected the request (400 invalid, 422)",
    not_found: str = "",
    ambiguous: str = "",
    conflict: str = "",
) -> str:
    """The exit table in shopping terms: the same eight codes, each said as it
    applies to the command, and the ones it cannot give marked as such."""
    one = f"error: cannot reach the server, a 5xx, an answer that is not {answer}"
    if changes:
        one += ", or a change sent that got no answer (it may have been applied)"
    meanings = [
        "ok",
        one,
        f"usage: bad arguments, or {usage}",
        f"not found: {not_found or NOT_HERE}",
        f"ambiguous name: {ambiguous or NOT_HERE}",
        f"insufficient stock: {NOT_HERE}",
        f"conflict: {conflict or NOT_HERE}",
        "auth: missing or unknown token (401), or a read token on a write (403)",
    ]
    lines = ["exit codes:"]
    for code, meaning in enumerate(meanings):
        lines.append(
            textwrap.fill(
                f"{code} {meaning}",
                width=80,
                initial_indent="  ",
                subsequent_indent="    ",
            )
        )
    return "\n".join(lines)


# --- argument types -----------------------------------------------------------


def positive_number(text: str) -> int | float:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not value.is_finite() or value <= 0 or not math.isfinite(float(value)):
        raise argparse.ArgumentTypeError(f"must be a number above 0: {text!r}")
    return int(value) if value == value.to_integral_value() else float(value)


def non_negative_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {text!r}") from None
    if value < 0:
        raise argparse.ArgumentTypeError(f"must be 0 or more: {text!r}")
    return value


def iso_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a YYYY-MM-DD date: {text!r}") from None


def product_id(text: str) -> str:
    if not commands.looks_like_uuid(text):
        raise argparse.ArgumentTypeError(
            f"not a product id (a UUID): {text!r}; find it with kyokki product resolve"
        )
    return text


def item_id(text: str) -> str:
    if not commands.looks_like_uuid(text):
        raise argparse.ArgumentTypeError(
            f"not a shopping item id (a UUID): {text!r}; find it with kyokki "
            "shopping list"
        )
    return text


def receipt_id(text: str) -> str:
    if not commands.looks_like_uuid(text):
        raise argparse.ArgumentTypeError(
            f"not a receipt id (a UUID): {text!r}; find it with kyokki receipt upload"
        )
    return text


def swap_id(text: str) -> str:
    if not commands.looks_like_uuid(text):
        raise argparse.ArgumentTypeError(
            f"not a swap id (a UUID): {text!r}; find it with kyokki recipe swaps"
        )
    return text


def cook_swap(text: str) -> tuple[str, str]:
    ingredient, sep, product = text.partition("=")
    ingredient = ingredient.strip()
    product = product.strip()
    if not sep or not ingredient or not product:
        raise argparse.ArgumentTypeError(f"expected INGREDIENT=PRODUCT, got {text!r}")
    return ingredient, product


def _line_number(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"LINE must be a whole number, as kyokki receipt status prints it: {text!r}"
        ) from None


def line_assign(text: str) -> tuple[int, str]:
    line, sep, product_id = text.partition("=")
    if not sep or not product_id:
        raise argparse.ArgumentTypeError(f"expected LINE=PRODUCT_ID, got {text!r}")
    if not commands.looks_like_uuid(product_id):
        raise argparse.ArgumentTypeError(
            f"not a product id (a UUID): {product_id!r}; find it with kyokki product "
            "resolve"
        )
    return _line_number(line), product_id


def line_new(text: str) -> tuple[int, str]:
    line, sep, category = text.partition("=")
    if not sep or not category:
        raise argparse.ArgumentTypeError(f"expected LINE=CATEGORY, got {text!r}")
    return _line_number(line), category


def idempotency_key(text: str) -> str:
    if not text or len(text) > MAX_KEY_LENGTH:
        raise argparse.ArgumentTypeError(
            f"an idempotency key is 1 to {MAX_KEY_LENGTH} characters"
        )
    return text


def generate_source(text: str) -> str | commands.RecipeSourceSpec:
    """Parse ``--from`` for ``shopping generate``: low-stock, low_stock, runout,
    recipe:<id-or-name>, or recipe:<id-or-name>:<servings>."""
    if text in commands.GENERATE_SOURCES:
        return commands.GENERATE_SOURCES[text]
    if text.startswith("recipe:"):
        rest = text[len("recipe:") :]
        if not rest.strip():
            raise argparse.ArgumentTypeError(
                f"expected recipe:<id-or-name>[:servings], got {text!r}"
            )
        head, sep, tail = rest.rpartition(":")
        if sep:
            recipe_ref = head.strip()
            if not recipe_ref:
                raise argparse.ArgumentTypeError(
                    f"missing recipe name or id in {text!r}"
                )
            try:
                servings = positive_number(tail)
            except argparse.ArgumentTypeError as exc:
                raise argparse.ArgumentTypeError(
                    f"invalid servings in {text!r}: {exc}"
                ) from None
            return commands.RecipeSourceSpec(recipe=recipe_ref, servings=servings)
        return commands.RecipeSourceSpec(recipe=rest.strip())
    raise argparse.ArgumentTypeError(
        f"unknown source {text!r}; use low-stock, runout, or "
        "recipe:<id-or-name>[:servings]"
    )


# --- the parser ---------------------------------------------------------------


class Formatter(argparse.RawDescriptionHelpFormatter):
    """Consistent subcommand help alignment across Python 3.12 patch releases."""

    def add_argument(self, action: argparse.Action) -> None:
        super().add_argument(action)
        if action.help is not argparse.SUPPRESS:
            for subaction in self._iter_indented_subactions(action):
                length = len(self._format_action_invocation(subaction))
                action_length = length + self._current_indent
                self._action_max_length = max(self._action_max_length, action_length)


class UsageError(Exception):
    """argparse rejected the command line; argparse has printed usage to stderr."""


class Parser(argparse.ArgumentParser):
    """argparse, but a usage error raises instead of exiting, so --json can report it."""

    def error(self, message: str) -> typing.NoReturn:
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        raise UsageError(message)


class IntermixedParser(Parser):
    """A leaf whose options may come between its positionals, as in
    ``shopping add milk --priority urgent 1 l``: optional positionals would
    otherwise end at the first option and leave ``1 l`` unrecognised.

    The subcommand action calls ``parse_known_args``; this routes it through
    ``parse_known_intermixed_args``, which calls ``parse_known_args`` again itself
    (on 3.12), hence the guard.
    """

    _mixing = False

    def parse_known_args(  # type: ignore[override]
        self,
        args: typing.Sequence[str] | None = None,
        namespace: argparse.Namespace | None = None,
    ) -> tuple[argparse.Namespace, list[str]]:
        if self._mixing:
            return super().parse_known_args(args, namespace)
        self._mixing = True
        try:
            return self.parse_known_intermixed_args(args, namespace)
        finally:
            self._mixing = False


def add_connection_options(parser: argparse.ArgumentParser, *, top: bool) -> None:
    """--url, --token, --json, --verbose: at the top, and again after any command.

    Below the top level the defaults are SUPPRESS, so a leaf never overwrites a value
    given before the command.
    """
    default = None if top else argparse.SUPPRESS
    flag_default = False if top else argparse.SUPPRESS
    group = parser.add_argument_group("connection and output")
    group.add_argument(
        "--url",
        default=default,
        help="Kyokki base URL, e.g. http://kyokki.lan:17300 (default: $KYOKKI_URL)",
    )
    group.add_argument(
        "--token",
        default=default,
        help="API token, sent as a Bearer header and never printed "
        "(default: $KYOKKI_TOKEN)",
    )
    group.add_argument(
        "--json",
        action="store_true",
        default=flag_default,
        help="print JSON: the API's answer, or an error's detail object (the "
        "default when stdout is not a terminal)",
    )
    group.add_argument(
        "--verbose",
        action="store_true",
        default=flag_default,
        help="log each request and its status to stderr",
    )


def add_idempotency_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--idempotency-key",
        type=idempotency_key,
        metavar="KEY",
        help="retry key (at most 255 characters); default: SHA-256 of this command "
        "line and the UTC minute, so a retry within the minute is safe",
    )


def leaf(
    subparsers: "argparse._SubParsersAction[Parser]",
    name: str,
    *,
    summary: str,
    description: str,
    examples: list[str],
    handler: Callable[[commands.Context], commands.Outcome],
    exit_codes: str = EXIT_CODES,
    intermixed: bool = False,
) -> argparse.ArgumentParser:
    saved = subparsers._parser_class
    if intermixed:
        subparsers._parser_class = IntermixedParser
    try:
        parser = subparsers.add_parser(
            name,
            help=summary,
            description=description,
            epilog=epilog(*examples, exit_codes=exit_codes),
            formatter_class=Formatter,
            allow_abbrev=False,
        )
    finally:
        subparsers._parser_class = saved
    parser.set_defaults(handler=handler)
    return parser


def group(
    subparsers: "argparse._SubParsersAction[Parser]",
    name: str,
    *,
    summary: str,
    description: str,
    examples: list[str],
    exit_codes: str = EXIT_CODES,
) -> "argparse._SubParsersAction[Parser]":
    parser = subparsers.add_parser(
        name,
        help=summary,
        description=description,
        epilog=epilog(*examples, exit_codes=exit_codes),
        formatter_class=Formatter,
        allow_abbrev=False,
    )
    children = parser.add_subparsers(
        title="commands", dest=f"{name}_command", metavar="COMMAND", required=True
    )
    return children


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(
        prog="kyokki",
        description="Read and change the Kyokki kitchen inventory over its HTTP API.\n"
        "Built for agents: stable exit codes, and JSON whenever stdout is not a "
        "terminal.",
        epilog=epilog(
            "kyokki doctor",
            "kyokki stock list --expiring 3",
            "kyokki stock consume milk 2 dl --dry-run",
            extra=ENVIRONMENT,
        ),
        formatter_class=Formatter,
        allow_abbrev=False,
    )
    add_connection_options(parser, top=True)
    top = parser.add_subparsers(
        title="commands", dest="command", metavar="COMMAND", required=True
    )

    doctor = leaf(
        top,
        "doctor",
        summary="check the connection and the token",
        description="Check that the server answers (/api/health/live), then which token\n"
        "you are, its scopes, and whether the server has auth on.",
        examples=[
            "kyokki doctor",
            "kyokki doctor --url http://kyokki.lan:17300 --json",
        ],
        handler=commands.doctor,
    )
    add_connection_options(doctor, top=False)

    # stock
    stock = group(
        top,
        "stock",
        summary="list, add, consume and discard stock",
        description="What is in the kitchen, per product, and changing it.",
        examples=[
            "kyokki stock list --location freezer",
            "kyokki stock add milk 1 l --category dairy",
            "kyokki stock consume milk 2 dl",
            "kyokki stock discard --expired --dry-run",
        ],
    )

    listing = leaf(
        stock,
        "list",
        summary="stock per product, soonest to expire first",
        description="Stock per product (and unit), summed over its items, soonest to\n"
        "expire first. A row marked ! expires within 3 days or already has.",
        examples=[
            "kyokki stock list",
            "kyokki stock list --q milk --location main_fridge",
            "kyokki stock list --expiring 3 --json",
        ],
        handler=commands.stock_list,
    )
    listing.add_argument("--q", metavar="NAME", help="part of a product name, any case")
    listing.add_argument("--location", choices=LOCATIONS, help="only this location")
    listing.add_argument(
        "--expiring",
        type=non_negative_int,
        metavar="DAYS",
        help="only products expiring within DAYS days",
    )
    listing.add_argument(
        "--category", metavar="ID", help="only this category id, e.g. dairy"
    )
    add_connection_options(listing, top=False)

    add = leaf(
        stock,
        "add",
        summary="add stock of a product, by name or id",
        description="Add stock. NAME is reused if a product has it (any case) and created\n"
        "otherwise; a new product needs --category. A NAME that is a UUID is\n"
        "sent as the product id. Expiry and location default from the product.",
        examples=[
            "kyokki stock add milk 1 l --category dairy",
            "kyokki stock add 'minced beef' 400 g --location freezer",
            "kyokki stock add 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 6 pcs "
            "--expiry 2026-10-03",
        ],
        handler=commands.stock_add,
    )
    add.add_argument("name", metavar="NAME", help="product name, or product id")
    add.add_argument(
        "quantity",
        type=positive_number,
        metavar="QUANTITY",
        help="how much, in UNIT (a number above 0)",
    )
    add.add_argument(
        "unit",
        nargs="?",
        metavar="UNIT",
        help=f"{UNITS_HELP}; default: the product's own unit",
    )
    add.add_argument(
        "--category", metavar="ID", help="category id for a new product, e.g. dairy"
    )
    add.add_argument(
        "--location",
        choices=LOCATIONS,
        help="where it goes; default: the product's storage",
    )
    add.add_argument(
        "--expiry",
        type=iso_date,
        metavar="YYYY-MM-DD",
        help="expiry date; default: purchase date + shelf life",
    )
    add.add_argument(
        "--purchased",
        type=iso_date,
        metavar="YYYY-MM-DD",
        help="purchase date; default: today",
    )
    add_idempotency_option(add)
    add_connection_options(add, top=False)

    consume = leaf(
        stock,
        "consume",
        summary="use up an amount of a product, first to expire first",
        description="Consume AMOUNT UNIT of a product, taking from the item that expires\n"
        "first. NAME must match a product name exactly (any case). If it only\n"
        "comes close to some, the candidates are printed and the exit code is 4;\n"
        "if it matches nothing, the exit code is 3. A NAME that is a UUID is\n"
        "sent as the product id.",
        examples=[
            "kyokki stock consume milk 2 dl",
            "kyokki stock consume 'minced beef' 0.4 kg --location freezer",
            "kyokki stock consume eggs 3 pcs --dry-run",
        ],
        handler=commands.stock_consume,
    )
    consume.add_argument("name", metavar="NAME", help="product name, or product id")
    consume.add_argument(
        "amount",
        type=positive_number,
        metavar="AMOUNT",
        help="how much, in UNIT (a number above 0)",
    )
    consume.add_argument("unit", metavar="UNIT", help=UNITS_HELP)
    consume.add_argument(
        "--location", choices=LOCATIONS, help="only items in this location"
    )
    consume.add_argument(
        "--allow-partial",
        action="store_true",
        help="consume what there is instead of failing on short stock (exit 5)",
    )
    consume.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would be consumed; change nothing (no Idempotency-Key)",
    )
    add_idempotency_option(consume)
    add_connection_options(consume, top=False)

    discard = leaf(
        stock,
        "discard",
        summary="throw away everything past its expiry date",
        description="Discard every active item whose expiry date is before today: the\n"
        "iPad's expired shelf, in one tap, by name rather than by item id.\n"
        "--expired is the only reason there is today, so it is required (a\n"
        "future reason would be its own flag). --dry-run lists what would be\n"
        "discarded and changes nothing; without it, the items are discarded for\n"
        "real, logged as a discard in consumption_log, can be undone by the\n"
        "general undo, and show up on the Gone screen.",
        examples=[
            "kyokki stock discard --expired --dry-run",
            "kyokki stock discard --expired",
            "kyokki stock discard --expired --location pantry",
        ],
        handler=commands.stock_discard,
    )
    discard.add_argument(
        "--expired",
        action="store_true",
        required=True,
        help="the only reason to discard there is today; required",
    )
    discard.add_argument("--location", choices=LOCATIONS, help="only this location")
    discard.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would be discarded; change nothing (no Idempotency-Key)",
    )
    add_idempotency_option(discard)
    add_connection_options(discard, top=False)

    runout = leaf(
        stock,
        "runout",
        summary="when each product will run out, soonest first",
        description="A daily use rate from the last 60 days of consumption (no\n"
        "seasonality), and the date active stock runs out at that rate. A\n"
        "product without enough history reports insufficient_history. One\n"
        "already out of stock reports out, but is left off the list by\n"
        "default - this answers what will run out soon, not what is gone -\n"
        "unless --include-out is given. Writes nothing.",
        examples=[
            "kyokki stock runout",
            "kyokki stock runout --within 7",
            "kyokki stock runout --include-out",
        ],
        handler=commands.stock_runout,
    )
    runout.add_argument(
        "--within",
        type=non_negative_int,
        metavar="DAYS",
        help="only products running out within DAYS days",
    )
    runout.add_argument(
        "--include-out",
        action="store_true",
        help="also list products already out of stock",
    )
    add_connection_options(runout, top=False)

    # product
    product = group(
        top,
        "product",
        summary="resolve and teach product names",
        description="What a name means to Kyokki, and teaching it new ones.",
        examples=[
            "kyokki product resolve maito",
            "kyokki product name add 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 maito",
        ],
    )

    resolve = leaf(
        product,
        "resolve",
        summary="what a name means: a match, candidates or a suggestion",
        description="Resolve a name: the product it names exactly (canonical or learned),\n"
        "else the closest candidates with a 0-1 score, and the normalised name\n"
        "to create when nothing matched. Never an error for no match.",
        examples=[
            "kyokki product resolve milk",
            "kyokki product resolve 'kevytmaito 1l' --json",
        ],
        handler=commands.product_resolve,
    )
    resolve.add_argument("name", metavar="NAME", help="the name to resolve")
    add_connection_options(resolve, top=False)

    names = product.add_parser(
        "name",
        help="the names a product answers to",
        description="The names a product answers to.",
        epilog=epilog(
            "kyokki product name add 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 maito",
            "kyokki product name add 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 'oat milk'",
        ),
        formatter_class=Formatter,
        allow_abbrev=False,
    )
    name_commands = names.add_subparsers(
        title="commands", dest="name_command", metavar="COMMAND", required=True
    )
    teach = leaf(
        name_commands,
        "add",
        summary="teach a product another name",
        description="Teach a product another name, as the cook's word. Afterwards stock\n"
        "consume and product resolve find the product by it. Exit 6 when the\n"
        "name already belongs to another product.",
        examples=[
            "kyokki product name add 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 maito",
            "kyokki product name add 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 'oat milk'",
        ],
        handler=commands.product_name_add,
    )
    teach.add_argument(
        "product_id",
        type=product_id,
        metavar="PRODUCT_ID",
        help="the product's id (a UUID), from product resolve or stock list --json",
    )
    teach.add_argument("name", metavar="NAME", help="the new name")
    add_idempotency_option(teach)
    add_connection_options(teach, top=False)

    # category
    category = group(
        top,
        "category",
        summary="the category ids for --category",
        description="Product categories.",
        examples=["kyokki category list", "kyokki category list --json"],
    )
    categories = leaf(
        category,
        "list",
        summary="every category: id, icon and name",
        description="Every category: its id (for --category), icon and name.",
        examples=["kyokki category list", "kyokki category list --json"],
        handler=commands.category_list,
    )
    add_connection_options(categories, top=False)

    add_shopping_commands(top)
    add_receipt_commands(top)
    add_recipe_commands(top)

    return parser


def add_shopping_commands(top: "argparse._SubParsersAction[Parser]") -> None:
    item_missing = "no shopping item has the ID"
    reused_key = "a reused Idempotency-Key (409)"
    shopping = group(
        top,
        "shopping",
        summary="read, add to, tick off and generate the shopping list",
        description="The shopping list: open items, adding and ticking them off, filling\n"
        "it from low stock, and exporting it as text.",
        examples=[
            "kyokki shopping list",
            "kyokki shopping add milk 1 l --priority urgent",
            "kyokki shopping generate --dry-run",
        ],
        exit_codes=shopping_exit_codes(
            answer="the expected JSON (or text, for export)",
            not_found=f"{item_missing} (done, remove), or no product has the "
            "--product-id (add)",
            conflict=f"{reused_key} (add, done, generate, remove)",
        ),
    )

    listing = leaf(
        shopping,
        "list",
        summary="the open items, urgent first",
        description="The open (not yet bought) items, urgent first. --all adds the ones\n"
        "already bought. The ID column is what done and remove take. It shows\n"
        "every item: the CLI asks for pages of 500 until the list runs out.",
        examples=[
            "kyokki shopping list",
            "kyokki shopping list --priority urgent",
            "kyokki shopping list --all --json",
        ],
        handler=commands.shopping_list,
        exit_codes=shopping_exit_codes(answer="the expected JSON", changes=False),
    )
    listing.add_argument(
        "--all", action="store_true", help="include items already bought"
    )
    listing.add_argument(
        "--priority", choices=PRIORITIES, help="only items of this priority"
    )
    add_connection_options(listing, top=False)

    add = leaf(
        shopping,
        "add",
        summary="put an item on the list",
        description="Put NAME on the shopping list. NAME is free text and must not be\n"
        "blank. AMOUNT and UNIT go together; without --product-id they may be\n"
        "left out, and the item is 1 pcs.\n\n"
        "--product-id links the item to a product, so generate raises this item\n"
        "instead of adding a second one. --product-id needs AMOUNT UNIT, in the\n"
        "product's unit: generate skips a linked item it cannot count in that\n"
        "unit. Options may come anywhere, also between NAME and AMOUNT.",
        examples=[
            "kyokki shopping add milk 1 l --priority urgent",
            "kyokki shopping add 'dish soap'",
            "kyokki shopping add eggs 12 pcs "
            "--product-id 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01",
        ],
        handler=commands.shopping_add,
        exit_codes=shopping_exit_codes(
            not_found="no product has the --product-id",
            conflict=reused_key,
        ),
        intermixed=True,
    )
    add.add_argument("name", metavar="NAME", help="what to buy, as it should read")
    add.add_argument(
        "amount",
        nargs="?",
        type=positive_number,
        metavar="AMOUNT",
        help="how much, in UNIT (a number above 0); default: 1 pcs, and "
        "required with --product-id",
    )
    add.add_argument(
        "unit", nargs="?", metavar="UNIT", help=f"{UNITS_HELP}; needs AMOUNT"
    )
    add.add_argument(
        "--priority",
        choices=PRIORITIES,
        help="how badly it is needed; default: normal",
    )
    add.add_argument(
        "--product-id",
        type=product_id,
        metavar="UUID",
        help="the product it is (a UUID), from product resolve; needs AMOUNT UNIT",
    )
    add_idempotency_option(add)
    add_connection_options(add, top=False)

    done = leaf(
        shopping,
        "done",
        summary="tick an item off as bought (or back on with --undo)",
        description="Mark item ID as bought, or with --undo as not bought again. Exit 3\n"
        "when no item has the id.",
        examples=[
            "kyokki shopping done 5c1e2d3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f",
            "kyokki shopping done 5c1e2d3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f --undo",
        ],
        handler=commands.shopping_done,
        exit_codes=shopping_exit_codes(not_found=item_missing, conflict=reused_key),
    )
    done.add_argument(
        "item_id",
        type=item_id,
        metavar="ID",
        help="the item's id (a UUID), from shopping list",
    )
    done.add_argument(
        "--undo", action="store_true", help="mark it not bought: back on the list"
    )
    add_idempotency_option(done)
    add_connection_options(done, top=False)

    remove = leaf(
        shopping,
        "remove",
        summary="delete an item from the list",
        description="Delete item ID from the shopping list, bought or not. Exit 3 when\n"
        "no item has the id, also when an earlier remove already deleted it.\n\n"
        "Sends an Idempotency-Key like the other mutations: a retry with the\n"
        "same key replays the first 204 instead of a second (harmless) delete.\n"
        "Removing is safe to repeat even without one: if a remove got no\n"
        "answer, run it again, and exit 3 then means it was already removed.",
        examples=[
            "kyokki shopping remove 5c1e2d3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f",
            "kyokki shopping remove 5c1e2d3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f --json",
        ],
        handler=commands.shopping_remove,
        exit_codes=shopping_exit_codes(
            not_found=f"{item_missing}, also when an earlier remove already deleted it",
            conflict=reused_key,
        ),
    )
    remove.add_argument(
        "item_id",
        type=item_id,
        metavar="ID",
        help="the item's id (a UUID), from shopping list",
    )
    add_idempotency_option(remove)
    add_connection_options(remove, top=False)

    generate = leaf(
        shopping,
        "generate",
        summary="put what the kitchen is short of on the list",
        description="Fill the list from the kitchen. low-stock: every product with a\n"
        "minimum stock whose stock is below it needs its reorder amount, or the\n"
        "shortfall when it has no reorder amount, in the product's own unit.\n"
        "runout: products forecast to run out soon. recipe:<id-or-name>[:servings]:\n"
        "net missing ingredients for a recipe. Repeat --from to combine sources.\n"
        "An open item for a product is raised to the need rather than joined by\n"
        "a second one. The answer groups the lines into added, updated,\n"
        "unchanged and skipped (with the reason).",
        examples=[
            "kyokki shopping generate --dry-run",
            "kyokki shopping generate --from low-stock --from runout",
            "kyokki shopping generate --from 'recipe:Tomato Egg Stir-Fry:2' --from low-stock",
        ],
        handler=commands.shopping_generate,
        exit_codes=shopping_exit_codes(
            usage="the API rejected the request (400 invalid or any other 400, 422)",
            not_found="no recipe matches the --from recipe name or id",
            ambiguous="a --from recipe name matched more than one recipe (candidates "
            "printed on stdout)",
            conflict=reused_key,
        ),
    )
    generate.add_argument(
        "--from",
        dest="sources",
        action="append",
        type=generate_source,
        metavar="SOURCE",
        help="low-stock, runout, or recipe:<id-or-name>[:servings]; repeatable "
        "(default: low-stock)",
    )
    generate.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would change; change nothing (no Idempotency-Key)",
    )
    add_idempotency_option(generate)
    add_connection_options(generate, top=False)

    export = leaf(
        shopping,
        "export",
        summary="the open list as plain text or a Markdown checklist",
        description="Print the open list, urgent first and then by name, exactly as the\n"
        "server renders it: text is '- name amount unit' per line, markdown a\n"
        "'- [ ] name (amount unit)' checklist. The body is written as it is,\n"
        'also when stdout is a file or a pipe; JSON ({"format": ..., "text":\n'
        "...}) only with --json.",
        examples=[
            "kyokki shopping export",
            "kyokki shopping export --format markdown > list.md",
            "kyokki shopping export --json",
        ],
        handler=commands.shopping_export,
        exit_codes=shopping_exit_codes(
            answer="text/plain or text/markdown", changes=False
        ),
    )
    export.add_argument(
        "--format",
        choices=EXPORT_FORMATS,
        default="text",
        help="text or markdown; default: text",
    )
    add_connection_options(export, top=False)


def add_receipt_commands(top: "argparse._SubParsersAction[Parser]") -> None:
    receipt_missing = "no receipt has the ID"
    receipt = group(
        top,
        "receipt",
        summary="upload a receipt, watch it process, and confirm its matched lines",
        description="Receipts: scan to stock. Upload a photo or PDF, wait for the model\n"
        "to read it, then confirm the lines it matched to a product.",
        examples=[
            "kyokki receipt upload receipt.jpg --wait",
            "kyokki receipt status 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01",
            "kyokki receipt confirm 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 --all-matched",
        ],
        exit_codes=shopping_exit_codes(
            usage="an --assign/--new line is unknown, non-food or named twice, or "
            "the API rejected the request (400 invalid, 422)",
            not_found=receipt_missing,
            conflict="a duplicate upload, an unready receipt, or unmatched food "
            "lines without --assign/--new/--skip-unmatched",
        ),
    )

    upload = leaf(
        receipt,
        "upload",
        summary="upload a receipt image or PDF for processing",
        description="Upload FILE (an image or PDF) for OCR and extraction, which runs\n"
        "in the background. Prints the new receipt's id and status. With --wait,\n"
        "polls kyokki receipt status every few seconds (bounded by --timeout,\n"
        "default 2400 s: a receipt can take up to ~35 minutes when the model\n"
        "re-reads it) until the read finishes, then prints the lines. A file that\n"
        "cannot be read, or is over the server's upload limit (413), is exit 2\n"
        "before anything is sent; a duplicate (the server already has this file)\n"
        "is exit 6, with the existing receipt's id. Like scan itself, upload sends\n"
        "no Idempotency-Key; a retried upload of the same file answers the same\n"
        "409 duplicate.",
        examples=[
            "kyokki receipt upload receipt.jpg",
            "kyokki receipt upload receipt.pdf --wait",
            "kyokki receipt upload receipt.jpg --wait --timeout 120",
        ],
        handler=commands.receipt_upload,
        exit_codes=shopping_exit_codes(
            usage="the file cannot be read, it is over the server's upload limit "
            "(413), or the API rejected it (400 invalid, 422)",
            conflict="the file was already uploaded (409); the message names the "
            "existing receipt id",
        ),
    )
    upload.add_argument("file", metavar="FILE", help="path to the receipt image or PDF")
    upload.add_argument(
        "--wait",
        action="store_true",
        help="poll until the read finishes, then print the lines",
    )
    upload.add_argument(
        "--timeout",
        type=positive_number,
        default=commands.DEFAULT_RECEIPT_WAIT_TIMEOUT,
        metavar="SECONDS",
        help=f"give up waiting after this long; default: "
        f"{commands.DEFAULT_RECEIPT_WAIT_TIMEOUT} (needs --wait)",
    )
    add_connection_options(upload, top=False)

    status_cmd = leaf(
        receipt,
        "status",
        summary="a receipt's processing status, and its lines once read",
        description="Status of receipt ID, and once it has been read, its lines: index,\n"
        "printed name, generic name, the matched product (and whether verified),\n"
        "quantity and unit, and whether it is non-food.",
        examples=[
            "kyokki receipt status 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01",
            "kyokki receipt status 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 --json",
        ],
        handler=commands.receipt_status,
        exit_codes=shopping_exit_codes(not_found=receipt_missing, changes=False),
    )
    status_cmd.add_argument(
        "receipt_id",
        type=receipt_id,
        metavar="ID",
        help="the receipt's id (a UUID), from receipt upload",
    )
    add_connection_options(status_cmd, top=False)

    confirm = leaf(
        receipt,
        "confirm",
        summary="confirm the receipt's matched lines into stock",
        description="Confirm receipt ID: send every line with a matched product, using\n"
        "its own quantity and unit, and the receipt's purchase date (or\n"
        "--purchase-date, required when the receipt has none). Non-food lines are\n"
        "never stocked. Confirm is final: a line not sent is never stocked.\n\n"
        "If any food line is unmatched, this refuses (exit 6) and lists them. Fix\n"
        "them with --assign (an existing product) or --new (a new one), both\n"
        "repeatable, or leave them out with --skip-unmatched. The receipt must be\n"
        "read (not still processing, failed, or already confirmed), also exit 6.\n"
        "--dry-run prints exactly what would be sent and sends nothing. The\n"
        "confirm endpoint has no Idempotency-Key, so a retried confirm answers\n"
        "from the server instead of replaying: 409 (already confirmed) is exit 6,\n"
        "400 (the request was rejected, e.g. a since-deleted product id; re-run\n"
        "receipt status) is exit 2.",
        examples=[
            "kyokki receipt confirm 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 --all-matched",
            "kyokki receipt confirm 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 --all-matched "
            "--assign 1=0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 --new 2=pantry",
            "kyokki receipt confirm 0b6f7a3e-8d4c-4a53-9d1e-2f6c1b7e9a01 --all-matched "
            "--skip-unmatched",
        ],
        handler=commands.receipt_confirm,
        exit_codes=shopping_exit_codes(
            usage="the receipt has no purchase date and --purchase-date was not "
            "given, an --assign/--new line is unknown, non-food or named twice, or "
            "the API rejected the request (400 invalid, 422; also a retried "
            "confirm's stale item, since confirm has no Idempotency-Key)",
            not_found=receipt_missing,
            conflict="unmatched food lines without --assign/--new/--skip-unmatched, "
            "a receipt not ready to confirm (still processing, failed, or already "
            "confirmed), or a retried confirm that already succeeded (409)",
        ),
    )
    confirm.add_argument(
        "receipt_id",
        type=receipt_id,
        metavar="ID",
        help="the receipt's id (a UUID), from receipt upload",
    )
    confirm.add_argument(
        "--all-matched",
        action="store_true",
        required=True,
        help="confirm every matched food line (the only mode there is today)",
    )
    confirm.add_argument(
        "--assign",
        action="append",
        type=line_assign,
        default=[],
        metavar="LINE=PRODUCT_ID",
        help="attach line LINE (as receipt status numbers it) to an existing "
        "product; counts as matched; repeatable",
    )
    confirm.add_argument(
        "--new",
        action="append",
        type=line_new,
        default=[],
        metavar="LINE=CATEGORY",
        help="create a new product for line LINE, named by its generic name (the "
        "printed name if it has none), in CATEGORY; counts as matched; repeatable",
    )
    confirm.add_argument(
        "--skip-unmatched",
        action="store_true",
        help="leave unmatched food lines out of the request instead of refusing",
    )
    confirm.add_argument(
        "--purchase-date",
        type=iso_date,
        metavar="YYYY-MM-DD",
        help="required when the receipt itself has none",
    )
    confirm.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would be sent; send nothing",
    )
    add_connection_options(confirm, top=False)


def add_recipe_commands(top: "argparse._SubParsersAction[Parser]") -> None:
    recipe = group(
        top,
        "recipe",
        summary="search, inspect, check cookability and cook recipes",
        description="Recipes in Kyokki: search, inspect ingredients and steps, see what\n"
        "you can cook from current stock, and cook a recipe (deducting stock).",
        examples=[
            "kyokki recipe search pasta",
            "kyokki recipe can-cook --expiring",
            "kyokki recipe cook 'Tomato Egg Stir-Fry' --servings 2 --dry-run",
        ],
    )

    search = leaf(
        recipe,
        "search",
        summary="search recipes by name or linked product",
        description="List recipes, optionally filtered by a search query and/or a\n"
        "linked product (by product id or name).",
        examples=[
            "kyokki recipe search",
            "kyokki recipe search tomato",
            "kyokki recipe search --product eggs --json",
        ],
        handler=commands.recipe_search,
    )
    search.add_argument(
        "query",
        nargs="?",
        metavar="QUERY",
        help="part of a recipe name, any case",
    )
    search.add_argument(
        "--product",
        metavar="PRODUCT",
        help="only recipes linked to this product (name or UUID)",
    )
    add_connection_options(search, top=False)

    show = leaf(
        recipe,
        "show",
        summary="show a recipe's ingredients and steps",
        description="Show a recipe by UUID or unique name, optionally scaled to\n"
        "--servings N. Exits 3 when nothing matches and 4 when a name matches\n"
        "more than one recipe.",
        examples=[
            "kyokki recipe show 'Tomato Egg Stir-Fry'",
            "kyokki recipe show 'Tomato Egg Stir-Fry' --servings 2",
        ],
        handler=commands.recipe_show,
    )
    show.add_argument("recipe", metavar="RECIPE", help="recipe name or id (UUID)")
    show.add_argument(
        "--servings",
        type=positive_number,
        metavar="N",
        help="scale ingredient amounts to N servings",
    )
    add_connection_options(show, top=False)

    can_cook = leaf(
        recipe,
        "can-cook",
        summary="rank recipes by what you have in stock",
        description="Rank recipes by current stock availability. With --expiring,\n"
        "prioritise recipes that use stock expiring soon.",
        examples=[
            "kyokki recipe can-cook",
            "kyokki recipe can-cook --expiring --servings 2",
        ],
        handler=commands.recipe_can_cook,
    )
    can_cook.add_argument(
        "--expiring",
        action="store_true",
        help="rank by soon-expiring stock usage first",
    )
    can_cook.add_argument(
        "--servings",
        type=positive_number,
        metavar="N",
        help="check availability for N servings",
    )
    add_connection_options(can_cook, top=False)

    cook = leaf(
        recipe,
        "cook",
        summary="cook a recipe and deduct its ingredients from stock",
        description="Cook a recipe by UUID or unique name, deducting linked ingredients\n"
        "FEFO. Use --dry-run first to preview deductions and shortages without\n"
        "changing stock. Without --allow-partial, any required shortage returns\n"
        "exit 6 (conflict) with the shortages listed. Repeat --swap\n"
        "INGREDIENT=PRODUCT to substitute an ingredient for this cook only.",
        examples=[
            "kyokki recipe cook 'Tomato Egg Stir-Fry' --servings 2 --dry-run",
            "kyokki recipe cook 'Tomato Egg Stir-Fry' --servings 2",
            "kyokki recipe cook 'Tomato Egg Stir-Fry' --swap 'sour cream'='Greek yoghurt' --dry-run",
        ],
        handler=commands.recipe_cook,
    )
    cook.add_argument("recipe", metavar="RECIPE", help="recipe name or id (UUID)")
    cook.add_argument(
        "--servings",
        type=positive_number,
        metavar="N",
        help="cook N servings instead of the recipe's default",
    )
    cook.add_argument(
        "--swap",
        dest="swaps",
        action="append",
        type=cook_swap,
        default=[],
        metavar="INGREDIENT=PRODUCT",
        help="substitute INGREDIENT with PRODUCT for this cook only (name or UUID); "
        "repeatable",
    )
    cook.add_argument(
        "--dry-run",
        action="store_true",
        help="preview deductions and shortages; change nothing (no Idempotency-Key)",
    )
    cook.add_argument(
        "--allow-partial",
        action="store_true",
        help="deduct available stock even when some ingredients are short",
    )
    add_idempotency_option(cook)
    add_connection_options(cook, top=False)

    swaps = leaf(
        recipe,
        "swaps",
        summary="list substitution candidates for a recipe ingredient",
        description="List ranked substitution candidates for INGREDIENT in RECIPE (by\n"
        "UUID or name). Confirmed swaps appear first, followed by in-stock\n"
        "neighbours and same-category products. Only call this when the user\n"
        "asks for swaps; --suggest additionally asks the model for in-stock\n"
        "suggestions.",
        examples=[
            "kyokki recipe swaps 'Tomato Egg Stir-Fry' eggs",
            "kyokki recipe swaps 'Tomato Egg Stir-Fry' 'spring onion' --suggest",
        ],
        handler=commands.recipe_swaps,
    )
    swaps.add_argument("recipe", metavar="RECIPE", help="recipe name or id (UUID)")
    swaps.add_argument(
        "ingredient",
        metavar="INGREDIENT",
        help="recipe ingredient name or id (UUID)",
    )
    swaps.add_argument(
        "--suggest",
        action="store_true",
        help="also ask the model for in-stock swap suggestions (default: off)",
    )
    add_connection_options(swaps, top=False)

    swap_confirm = leaf(
        recipe,
        "swap-confirm",
        summary="remember a confirmed swap for a recipe ingredient",
        description="Confirm (or update) a substitution of PRODUCT for INGREDIENT in\n"
        "RECIPE without changing the ingredient's product link. RECIPE,\n"
        "INGREDIENT and PRODUCT may be UUIDs or names.",
        examples=[
            "kyokki recipe swap-confirm 'Tomato Egg Stir-Fry' 'sour cream' 'Greek yoghurt'",
            "kyokki recipe swap-confirm 'Tomato Egg Stir-Fry' 'heavy cream' 'oat cream' --ratio 1.2",
        ],
        handler=commands.recipe_swap_confirm,
    )
    swap_confirm.add_argument(
        "recipe", metavar="RECIPE", help="recipe name or id (UUID)"
    )
    swap_confirm.add_argument(
        "ingredient",
        metavar="INGREDIENT",
        help="recipe ingredient name or id (UUID)",
    )
    swap_confirm.add_argument(
        "product",
        metavar="PRODUCT",
        help="substitute product name or id (UUID)",
    )
    swap_confirm.add_argument(
        "--ratio",
        type=positive_number,
        metavar="RATIO",
        help="amount multiplier above 0 (default: 1)",
    )
    add_connection_options(swap_confirm, top=False)

    swap_forget = leaf(
        recipe,
        "swap-forget",
        summary="forget a previously confirmed swap",
        description="Delete a previously confirmed swap SWAP_ID from INGREDIENT in\n"
        "RECIPE. Find SWAP_ID with kyokki recipe swaps.",
        examples=[
            "kyokki recipe swap-forget 'Tomato Egg Stir-Fry' eggs "
            "5c1e2d3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f",
            "kyokki recipe swap-forget 'Tomato Egg Stir-Fry' eggs "
            "5c1e2d3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f --json",
        ],
        handler=commands.recipe_swap_forget,
    )
    swap_forget.add_argument(
        "recipe", metavar="RECIPE", help="recipe name or id (UUID)"
    )
    swap_forget.add_argument(
        "ingredient",
        metavar="INGREDIENT",
        help="recipe ingredient name or id (UUID)",
    )
    swap_forget.add_argument(
        "swap_id",
        type=swap_id,
        metavar="SWAP_ID",
        help="confirmed swap id (UUID), from kyokki recipe swaps",
    )
    add_connection_options(swap_forget, top=False)

    import_cmd = leaf(
        recipe,
        "import",
        summary="import a recipe from JSON-LD or HowToCook Format 1 JSON",
        description="Import a recipe from a local JSON file (or - for stdin) in\n"
        "schema.org JSON-LD or HowToCook Format 1 format. Import never creates\n"
        "products; unlinked ingredients are reported so they can be linked\n"
        "later. Use --dry-run first to preview the import. Re-importing a\n"
        "recipe that was edited in Kyokki exits 6 (conflict) unless --force is\n"
        "passed. --source-url attaches metadata only; the CLI never fetches URLs.",
        examples=[
            "kyokki recipe import recipe.json --dry-run",
            "kyokki recipe import recipe.json --source-url https://example.com/recipe",
            "kyokki recipe import - --format howtocook --dry-run",
        ],
        handler=commands.recipe_import,
    )
    import_cmd.add_argument(
        "file",
        metavar="FILE",
        help="path to a JSON file, or - to read from stdin",
    )
    import_cmd.add_argument(
        "--format",
        choices=IMPORT_FORMATS,
        default="auto",
        help="input format: auto, json_ld, or howtocook (default: auto)",
    )
    import_cmd.add_argument(
        "--source-url",
        metavar="URL",
        help="source URL metadata to attach (the CLI never fetches URLs)",
    )
    import_cmd.add_argument(
        "--source-hash",
        metavar="HASH",
        help="override content hash metadata for re-import deduplication",
    )
    import_cmd.add_argument(
        "--dry-run",
        action="store_true",
        help="preview the import without saving; change nothing (no Idempotency-Key)",
    )
    import_cmd.add_argument(
        "--force",
        action="store_true",
        help="overwrite a previously imported recipe that was edited in Kyokki",
    )
    add_idempotency_option(import_cmd)
    add_connection_options(import_cmd, top=False)


# --- running ------------------------------------------------------------------


def secrets_in(argv: list[str]) -> list[str]:
    """Every token this run could know: the environment's and any --token value, each
    as given and without its surrounding whitespace."""
    found = [os.environ.get("KYOKKI_TOKEN", "")]
    for i, arg in enumerate(argv):
        if arg == "--token" and i + 1 < len(argv):
            found.append(argv[i + 1])
        elif arg.startswith("--token="):
            found.append(arg.split("=", 1)[1])
    return [v for s in found for v in {s, s.strip()} if v]


def report(error: CliError, as_json: bool) -> None:
    detail = error.detail
    if as_json:
        output.print_json(detail)
        return
    if isinstance(detail, dict) and detail.get("candidates"):
        candidates = detail["candidates"]
        if candidates and "recipe_id" in candidates[0]:
            print(commands.recipe_candidates_table(candidates))
        elif candidates and "ingredient_id" in candidates[0]:
            print(commands.ingredient_candidates_table(candidates))
        else:
            print(commands.candidates_table(candidates))
    message = f"error: {error}"
    if isinstance(detail, dict):
        if detail.get("code") == "insufficient_stock":
            message += (
                f" (available: {output.number(detail.get('available'))} "
                f"{detail.get('unit', '')})"
            )
        if detail.get("code") == "conflict" and detail.get("product_name"):
            message += (
                f" (it names {detail['product_name']}, {detail.get('product_id')})"
            )
        if detail.get("shortages"):
            message += f"\n{commands.shortages_lines(detail['shortages'])}"
        if detail.get("hint"):
            message += f"\nhint: {detail['hint']}"
    output.note(message)


def retry_command(argv: list[str], key: str) -> str:
    """The command line to rerun with ``key``: less --token (its value is never
    printed) and any earlier --idempotency-key."""
    kept: list[str] = []
    skip_next = False
    for arg in argv:
        if skip_next:
            skip_next = False
            continue
        if arg in ("--token", "--idempotency-key"):
            skip_next = True
            continue
        if arg.startswith(("--token=", "--idempotency-key=")):
            continue
        kept.append(arg)
    return shlex.join(["kyokki", *kept, "--idempotency-key", key])


def with_retry(error: CliError, argv: list[str]) -> CliError:
    """An ``unknown_outcome`` gains the exact command that replays the change."""
    if error.code != "unknown_outcome" or not isinstance(error.detail, dict):
        return error
    retry = retry_command(argv, str(error.detail["idempotency_key"]))
    error.detail["retry"] = retry
    error.detail["hint"] = f"retry with: {retry}"
    return error


def run(argv: list[str], transport: httpx.BaseTransport | None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except UsageError as exc:
        if output.wants_json("--json" in argv):
            output.print_json({"code": "usage", "message": str(exc)})
        return USAGE
    except SystemExit as exit_:  # -h, and a missing command (argparse prints help)
        return exit_.code if isinstance(exit_.code, int) else USAGE

    as_json = output.wants_json(args.json)
    try:
        url = api.base_url(args.url or os.environ.get("KYOKKI_URL") or "")
        token = api.clean_token(args.token or os.environ.get("KYOKKI_TOKEN"))
    except CliError as error:  # a usage error: text on stderr, and JSON if wanted
        output.note(f"error: {error}")
        if as_json:
            output.print_json(error.detail)
        return error.exit_code

    key = getattr(args, "idempotency_key", None) or idempotency.derive_key(
        argv, idempotency.utc_now()
    )
    client = Api(url, token, transport=transport, verbose=args.verbose)
    try:
        outcome = args.handler(commands.Context(client, args, key))
    except CliError as error:
        report(with_retry(error, argv), as_json)
        return error.exit_code
    finally:
        client.close()

    if outcome.replayed:
        output.note("note: replayed the answer to an identical earlier request")
    if outcome.raw and not args.json:
        # A body meant to be piped (export > list.md): JSON only when asked for.
        sys.stdout.write(outcome.human())
    elif as_json:
        document = outcome.document
        if hasattr(args, "idempotency_key") and isinstance(document, dict):
            document = {**document, "replayed": outcome.replayed}
        output.print_json(document)
    else:
        print(outcome.human())
    return api.OK


def main(
    argv: list[str] | None = None, transport: httpx.BaseTransport | None = None
) -> int:
    """The console script. ``transport`` lets the tests put a fake API underneath."""
    if argv is None:
        argv = sys.argv[1:]
    with output.redacted(secrets_in(argv)):
        return run(argv, transport)
