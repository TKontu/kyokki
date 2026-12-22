"""RC6: recipe_swap table migration — single head, down_revision, and upgrade/downgrade cycle."""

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


def _load_migration():
    (path,) = VERSIONS.glob("*_recipe_swap.py")
    spec = importlib.util.spec_from_file_location("recipe_swap_migration", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _script() -> ScriptDirectory:
    config = Config()
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    return ScriptDirectory.from_config(config)


class TestTheRevision:
    def test_it_follows_cooking_session(self) -> None:
        assert _load_migration().down_revision == "d4f8a2c91e63"

    # Was "the only head" until SL2's f3a9d1c48b20 followed it
    # (`test_freezer_thaw_dates_migration.py`); that test owns the head now.

    def test_history_stays_one_line_through_it(self) -> None:
        script = _script()
        (head,) = script.get_heads()
        ancestors = {rev.revision for rev in script.walk_revisions("base", head)}
        assert _load_migration().revision in ancestors


def _run(sync_conn, step: str) -> None:
    context = MigrationContext.configure(sync_conn)
    with Operations.context(context):
        getattr(_load_migration(), step)()


def _table_names(sync_conn) -> set[str]:
    return set(inspect(sync_conn).get_table_names())


class TestUpgradeDowngrade:
    async def test_downgrade_drops_and_upgrade_recreates_recipe_swap(
        self, db_session: AsyncSession
    ) -> None:
        conn = await db_session.connection()

        before = await conn.run_sync(_table_names)
        assert "recipe_swap" in before

        await conn.run_sync(_run, "downgrade")
        after_down = await conn.run_sync(_table_names)
        assert "recipe_swap" not in after_down

        await conn.run_sync(_run, "upgrade")
        after_up = await conn.run_sync(_table_names)
        assert "recipe_swap" in after_up
