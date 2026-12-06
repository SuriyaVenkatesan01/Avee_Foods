from django.db import migrations


def _letter(n):
    letters = ""
    while n > 0:
        n, rest = divmod(n - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return letters


def to_day_letters(apps, schema_editor):
    """B261025-01, B261025-02 -> B261025-A, B261025-B (oldest first per day)."""
    Batch = apps.get_model("website", "Batch")
    seen = {}
    for batch in Batch.objects.order_by("created_at"):
        prefix, _, _ = batch.batch_number.partition("-")
        seen[prefix] = seen.get(prefix, 0) + 1
        batch.batch_number = f"{prefix}-{_letter(seen[prefix])}"
        batch.save(update_fields=["batch_number"])


class Migration(migrations.Migration):

    dependencies = [
        ("website", "0009_batch_stages_and_order_ids"),
    ]

    operations = [
        migrations.RunPython(to_day_letters, migrations.RunPython.noop),
    ]
