from django.db import migrations, models

TABLE = "kapo_listingprojection"
FTS = "kapo_search_fts"
FIELDS = ("lexical_title", "lexical_description", "lexical_model")


def build(apps, editor):
    from kapo.lexical import lexical_fields

    projection = apps.get_model("kapo", "ListingProjection")
    rows = projection.objects.using(editor.connection.alias)
    pending = []
    for row in rows.all().iterator(chunk_size=128):
        for name, value in lexical_fields(
            row.title, row.description, row.verified_attributes
        ).items():
            setattr(row, name, value)
        pending.append(row)
        if len(pending) == 128:
            rows.bulk_update(pending, FIELDS)
            pending.clear()
    if pending:
        rows.bulk_update(pending, FIELDS)
    if editor.connection.vendor == "sqlite":
        columns = ", ".join(FIELDS)
        values = ", ".join("new." + field for field in FIELDS)
        editor.execute(f"CREATE VIRTUAL TABLE {FTS} USING fts5({columns}, tokenize='unicode61')")
        editor.execute(f"INSERT INTO {FTS}(rowid, {columns}) SELECT rowid, {columns} FROM {TABLE}")
        insert = f"INSERT INTO {FTS}(rowid, {columns}) VALUES (new.rowid, {values});"
        delete = f"DELETE FROM {FTS} WHERE rowid = old.rowid;"
        for action, statements in (
            ("insert", insert),
            ("update", delete + insert),
            ("delete", delete),
        ):
            event = "UPDATE OF " + columns if action == "update" else action
            editor.execute(
                f"CREATE TRIGGER {FTS}_{action} AFTER {event} ON {TABLE} BEGIN {statements} END"
            )
    elif editor.connection.vendor == "postgresql":
        for name, fields in (("title", FIELDS[:1]), ("combined", FIELDS)):
            document = " || ".join(f"to_tsvector('simple'::regconfig, {field})" for field in fields)
            editor.execute(f"CREATE INDEX search_{name}_gin ON {TABLE} USING gin (({document}))")
        editor.execute(
            "CREATE INDEX search_embedding_hnsw ON kapo_listingembedding "
            "USING hnsw ((vector::vector(1024)) vector_l2_ops) WHERE dimensions = 1024"
        )


def remove(apps, editor):
    if editor.connection.vendor == "sqlite":
        for action in ("insert", "update", "delete"):
            editor.execute(f"DROP TRIGGER {FTS}_{action}")
        editor.execute(f"DROP TABLE {FTS}")
    elif editor.connection.vendor == "postgresql":
        editor.execute("DROP INDEX search_embedding_hnsw")
        for name in ("title", "combined"):
            editor.execute(f"DROP INDEX search_{name}_gin")


class Migration(migrations.Migration):
    dependencies = [("kapo", "0010_search_history_title")]
    operations = [
        *[
            migrations.AddField(
                model_name="listingprojection",
                name=field,
                field=models.TextField(blank=True, default=""),
            )
            for field in FIELDS
        ],
        migrations.AddIndex(
            model_name="listingprojection",
            index=models.Index(fields=["eligible", "brand", "category"], name="search_brand_facet"),
        ),
        migrations.AddIndex(
            model_name="listingprojection",
            index=models.Index(
                fields=["eligible", "geography", "category"], name="search_geo_facet"
            ),
        ),
        migrations.RunPython(build, remove),
    ]
