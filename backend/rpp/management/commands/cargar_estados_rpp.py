from django.core.management.base import BaseCommand

from rpp.models import EstadoRPP

ESTADOS = [
    'Aguascalientes', 'Baja California', 'Baja California Sur', 'Campeche', 'Chiapas', 'Chihuahua',
    'Ciudad de México', 'Coahuila', 'Colima', 'Durango', 'Estado de México', 'Guanajuato', 'Guerrero',
    'Hidalgo', 'Jalisco', 'Michoacán', 'Morelos', 'Nayarit', 'Nuevo León', 'Oaxaca', 'Puebla',
    'Querétaro', 'Quintana Roo', 'San Luis Potosí', 'Sinaloa', 'Sonora', 'Tabasco', 'Tamaulipas',
    'Tlaxcala', 'Veracruz', 'Yucatán', 'Zacatecas',
]


class Command(BaseCommand):
    help = 'Carga los 32 estados de México al catálogo del RPP (no duplica los existentes).'

    def handle(self, *args, **opts):
        creados = sum(EstadoRPP.objects.get_or_create(nombre=n)[1] for n in ESTADOS)
        self.stdout.write(self.style.SUCCESS(f'Estados creados: {creados} (total {EstadoRPP.objects.count()})'))
