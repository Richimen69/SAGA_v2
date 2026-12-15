import django.core.validators
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('saga', '0023_metaconversionmes'),
    ]

    operations = [
        migrations.AddField(
            model_name='comisionmovimiento',
            name='descuento_programa_proveedores',
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=5, null=True,
                validators=[django.core.validators.MinValueValidator(Decimal('0')),
                            django.core.validators.MaxValueValidator(Decimal('100'))],
                verbose_name='% que se descuenta de la comisión en programa de proveedores'),
        ),
    ]
