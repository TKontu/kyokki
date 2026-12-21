"""RC1: recipe tables migration — single head, down_revision, and upgrade/downgrade cycle."""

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

RECIPE_TABLES = {
    "recipe",
    "recipe_section",
    "recipe_step",
    "ingredient",
    "ingredient_name",
    "recipe_ingredient",
}


def _load_migration():
    (path,) = VERSIONS.glob("*_recipes.py")
    spec = importlib.util.spec_from_file_location("recipes_migration", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _script() -> ScriptDirectory:
    config = Config()
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    return ScriptDirectory.from_config(config)


class TestTheRevision:
    def test_it_follows_join_source_check(self) -> None:
        assert _load_migration().down_revision == "b7d4e2a91c58"

    # Was "the only head" until RC4's d4f8a2c91e63 followed it
    # (`test_cooking_session_migration.py`); that test owns the head now.

    def test_history_stays_one_line_through_it(self) -> None:
        script = _script()
        (head,) = script.get_heads()
        ancestors = {rev.revision for rev in script.walk_revisions("base", head)}
        assert _load_migration().revision in ancestors


def _load_cooking_session_migration():
    (path,) = VERSIONS.glob("*_cooking_session.py")
    spec = importlib.util.spec_from_file_location("cooking_session_dep", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_recipe_swap_migration():
    (path,) = VERSIONS.glob("*_recipe_swap.py")
    spec = importlib.util.spec_from_file_location("recipe_swap_dep", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(sync_conn, step: str) -> None:
    context = MigrationContext.configure(sync_conn)
    with Operations.context(context):
        getattr(_load_migration(), step)()


def _run_cooking_session(sync_conn, step: str) -> None:
    context = MigrationContext.configure(sync_conn)
    with Operations.context(context):
        getattr(_load_cooking_session_migration(), step)()


def _run_recipe_swap(sync_conn, step: str) -> None:
    context = MigrationContext.configure(sync_conn)
    with Operations.context(context):
        getattr(_load_recipe_swap_migration(), step)()


def _table_names(sync_conn) -> set[str]:
    return set(inspect(sync_conn).get_table_names())


class TestUpgradeDowngrade:
    async def test_downgrade_drops_and_upgrade_recreates_all_six_tables(
        self, db_session: AsyncSession
    ) -> None:
        conn = await db_session.connection()

        # The test database starts with Base.metadata.create_all, so the 6 tables exist
        # along with `cooking_session` (which holds a FK to `recipe.id`).
        before = await conn.run_sync(_table_names)
        assert before >= RECIPE_TABLES

        had_recipe_swap = "recipe_swap" in before
        if had_recipe_swap:
            await conn.run_sync(_run_recipe_swap, "downgrade")

        had_cooking_session = "cooking_session" in before
        if had_cooking_session:
            await conn.run_sync(_run_cooking_session, "downgrade")

        await conn.run_sync(_run, "downgrade")
        after_down = await conn.run_sync(_table_names)
        assert RECIPE_TABLES.isdisjoint(after_down)

        await conn.run_sync(_run, "upgrade")
        after_up = await conn.run_sync(_table_names)
        assert after_up >= RECIPE_TABLES

        if had_cooking_session:
            await conn.run_sync(_run_cooking_session, "upgrade")
        if had_recipe_swap:
            await conn.run_sync(_run_recipe_swap, "upgrade")
