# saga/management/commands/convertir_metas_a_subramos.py
"""
Convierte las metas de conversión guardadas por RAMO a SUBRAMOS (tipos de fianza).

Cada ramo de una meta se reemplaza por todos sus subramos, con el mismo porcentaje: el avance queda igual
que antes y después se puede ajustar subramo por subramo desde Catálogos.

    python manage.py convertir_metas_a_subramos --simular         # muestra qué haría, sin guardar nada
    python manage.py convertir_metas_a_subramos                   # convierte
    python manage.py convertir_metas_a_subramos --borrar-antiguos # además borra los ramos ya convertidos

Es seguro correrlo más de una vez: las metas que ya tienen subramos no se tocan.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from saga.models import MetaConversion, MetaConversionRamo, MetaConversionTipo


class Command(BaseCommand):
    help = 'Convierte las metas de conversión guardadas por ramo a subramos (tipos de fianza).'

    def add_arguments(self, parser):
        parser.add_argument('--simular', action='store_true', help='Muestra qué haría, sin guardar nada.')
        parser.add_argument(
            '--borrar-antiguos', action='store_true',
            help='Borra los ramos antiguos de las metas que ya quedaron con subramos.',
        )

    def handle(self, *args, simular=False, borrar_antiguos=False, **opciones):
        metas = MetaConversion.objects.prefetch_related('ramos__ramo__tipos', 'tipos').order_by('anio', 'afianzadora_nombre')
        if not metas:
            self.stdout.write('No hay metas de conversión guardadas. No hay nada que convertir.')
            return

        convertidas = omitidas = borradas = 0
        advertencias = []

        with transaction.atomic():
            for meta in metas:
                etiqueta = f'{meta.afianzadora_nombre} {meta.anio}'

                if meta.tipos.all():
                    omitidas += 1
                    self.stdout.write(f'  = {etiqueta}: ya tiene subramos, no se toca.')
                else:
                    nuevos = []
                    for mr in meta.ramos.all():
                        tipos = list(mr.ramo.tipos.all())
                        if not tipos:
                            advertencias.append(
                                f'{etiqueta}: el ramo «{mr.ramo.nombre}» no tiene subramos, así que no se pudo convertir.'
                            )
                        nuevos += [MetaConversionTipo(meta=meta, tipo_fianza=t, porcentaje=mr.porcentaje) for t in tipos]

                    if not nuevos:
                        advertencias.append(f'{etiqueta}: no quedó ningún subramo; revísala en Catálogos.')
                        continue
                    MetaConversionTipo.objects.bulk_create(nuevos)
                    convertidas += 1
                    self.stdout.write(f'  + {etiqueta}: {meta.ramos.count()} ramos -> {len(nuevos)} subramos.')

                # Lo antiguo solo se borra de metas que ya tienen subramos (nunca de una que no se pudo convertir)
                if borrar_antiguos and MetaConversionTipo.objects.filter(meta=meta).exists():
                    borradas += MetaConversionRamo.objects.filter(meta=meta).count()
                    MetaConversionRamo.objects.filter(meta=meta).delete()

            if simular:
                transaction.set_rollback(True)

        self.stdout.write('')
        for a in advertencias:
            self.stdout.write(self.style.WARNING(f'  ! {a}'))
        resumen = f'Convertidas: {convertidas} | ya tenían subramos: {omitidas}'
        if borrar_antiguos:
            resumen += f' | ramos antiguos borrados: {borradas}'
        self.stdout.write(self.style.SUCCESS(resumen + (' (SIMULACIÓN: no se guardó nada)' if simular else '')))