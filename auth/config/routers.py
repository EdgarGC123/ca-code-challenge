"""Database router for the `legacy` WordPress alias (DEC-001, DEC-002).

`legacy` is the read-only WordPress source. This router routes no model to it
and never migrates it. Importer code (later slices) reads it explicitly with
`.using("legacy")`. Same router as app/config/routers.py.
"""


class LegacyRouter:
    legacy_alias = "legacy"

    def db_for_read(self, model, **hints):
        return None

    def db_for_write(self, model, **hints):
        return None

    def allow_relation(self, obj1, obj2, **hints):
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if db == self.legacy_alias:
            return False
        return None
