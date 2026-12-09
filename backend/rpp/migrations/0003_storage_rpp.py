# Los archivos del RPP usan rpp_storage (storage "rpp" privado si está configurado). Sin cambios de base de datos.

import rpp.models
import rpp.storage
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("rpp", "0002_oficinas"),
    ]

    operations = [
        migrations.AlterField(
            model_name="tramiterpp",
            name="certificado",
            field=models.FileField(
                blank=True,
                null=True,
                storage=rpp.storage.rpp_storage,
                upload_to=rpp.models.ruta_certificado,
            ),
        ),
        migrations.AlterField(
            model_name="tramiterpp",
            name="comprobante_pago",
            field=models.FileField(
                blank=True,
                null=True,
                storage=rpp.storage.rpp_storage,
                upload_to=rpp.models.ruta_comprobante,
            ),
        ),
        migrations.AlterField(
            model_name="tramiterpp",
            name="documento",
            field=models.FileField(
                blank=True,
                null=True,
                storage=rpp.storage.rpp_storage,
                upload_to=rpp.models.ruta_documento,
            ),
        ),
        migrations.AlterField(
            model_name="tramiterpp",
            name="factura_pdf",
            field=models.FileField(
                blank=True,
                null=True,
                storage=rpp.storage.rpp_storage,
                upload_to=rpp.models.ruta_factura_pdf,
            ),
        ),
        migrations.AlterField(
            model_name="tramiterpp",
            name="factura_xml",
            field=models.FileField(
                blank=True,
                null=True,
                storage=rpp.storage.rpp_storage,
                upload_to=rpp.models.ruta_factura_xml,
            ),
        ),
    ]
