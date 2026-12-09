# Oficinas como catálogo de cada afianzadora.
# El campo `oficina` pasa de texto libre a FK; se quita y se vuelve a crear porque PostgreSQL no puede
# convertir texto a clave foránea con datos (el módulo aún no tenía datos reales).

import django.db.models.deletion
import simple_history.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("rpp", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="HistoricalOficinaRPP",
            fields=[
                (
                    "id",
                    models.BigIntegerField(
                        auto_created=True, blank=True, db_index=True, verbose_name="ID"
                    ),
                ),
                ("nombre", models.CharField(max_length=150)),
                ("activo", models.BooleanField(default=True)),
                ("history_id", models.AutoField(primary_key=True, serialize=False)),
                ("history_date", models.DateTimeField(db_index=True)),
                ("history_change_reason", models.CharField(max_length=100, null=True)),
                (
                    "history_type",
                    models.CharField(
                        choices=[("+", "Created"), ("~", "Changed"), ("-", "Deleted")],
                        max_length=1,
                    ),
                ),
                (
                    "afianzadora",
                    models.ForeignKey(
                        blank=True,
                        db_constraint=False,
                        null=True,
                        on_delete=django.db.models.deletion.DO_NOTHING,
                        related_name="+",
                        to="rpp.afianzadorarpp",
                    ),
                ),
                (
                    "history_user",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "historical Oficina RPP",
                "verbose_name_plural": "historical Oficinas RPP",
                "ordering": ("-history_date", "-history_id"),
                "get_latest_by": ("history_date", "history_id"),
            },
            bases=(simple_history.models.HistoricalChanges, models.Model),
        ),
        migrations.CreateModel(
            name="OficinaRPP",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("nombre", models.CharField(max_length=150)),
                ("activo", models.BooleanField(default=True)),
                (
                    "afianzadora",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="oficinas",
                        to="rpp.afianzadorarpp",
                    ),
                ),
            ],
            options={
                "verbose_name": "Oficina RPP",
                "verbose_name_plural": "Oficinas RPP",
                "ordering": ["afianzadora__nombre", "nombre"],
            },
        ),
        migrations.RemoveField(model_name="historicaltramiterpp", name="oficina"),
        migrations.AddField(
            model_name="historicaltramiterpp",
            name="oficina",
            field=models.ForeignKey(
                blank=True,
                db_constraint=False,
                null=True,
                on_delete=django.db.models.deletion.DO_NOTHING,
                related_name="+",
                to="rpp.oficinarpp",
            ),
        ),
        migrations.RemoveField(model_name="tramiterpp", name="oficina"),
        migrations.AddField(
            model_name="tramiterpp",
            name="oficina",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="tramites",
                to="rpp.oficinarpp",
            ),
        ),
        migrations.AddConstraint(
            model_name="oficinarpp",
            constraint=models.UniqueConstraint(
                fields=("afianzadora", "nombre"), name="rpp_oficina_unica"
            ),
        ),
    ]
