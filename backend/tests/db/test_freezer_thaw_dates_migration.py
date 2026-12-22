"""SL2: freezer thaw tracking columns migration — single head, down_revision, and upgrade/downgrade cycle."""

import importlib.util
from pathlib import Path

from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession

BACKEND = Path(__file__).resolve().parents[2]
VERSIONS = BACKEND / "alembic" / "versions"

NEW_COLUMNS = {"frozen_at", "pre_freeze_expiry_date", "pre_freeze_expiry_source"}


def _load_migration():
    (path,) = VERSIONS.glob("*_freezer_thaw_dates.py")
    spec = importlib.util.spec_from_file_location("freezer_thaw_dates_migration", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _script() -> ScriptDirectory:
    config = Config()
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    return ScriptDirectory.from_config(config)


class TestTheRevision:
    def test_it_follows_recipe_swap(self) -> None:
        assert _load_migration().down_revision == "e7b2c4d89a15"

    def test_it_is_the_only_head(self) -> None:
        (head,) = _script().get_heads()
        assert head == _load_migration().revision

    def test_history_stays_one_line_through_it(self) -> None:
        script = _script()
        (head,) = script.get_heads()
        ancestors = {rev.revision for rev in script.walk_revisions("base", head)}
        assert _load_migration().revision in ancestors


def _run(sync_conn, step: str) -> None:
    context = MigrationContext.configure(sync_conn)
    with Operations.context(context):
        getattr(_load_migration(), step)()


def _column_names(sync_conn) -> set[str]:
    return {col["name"] for col in inspect(sync_conn).get_columns("inventory_item")}


class TestUpgradeDowngrade:
    async def test_downgrade_drops_and_upgrade_recreates_freezer_columns(
        self, db_session: AsyncSession
    ) -> None:
        conn = await db_session.connection()

        before = await conn.run_sync(_column_names)
        assert before >= NEW_COLUMNS

        await conn.run_sync(_run, "downgrade")
        after_down = await conn.run_sync(_column_names)
        assert NEW_COLUMNS.isdisjoint(after_down)

        await conn.run_sync(_run, "upgrade")
        after_up = await conn.run_sync(_column_names)
        assert after_up >= NEW_COLUMNS
