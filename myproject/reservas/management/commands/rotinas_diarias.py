from django.core.management.base import BaseCommand

from biblioteca.services import marcar_atrasados
from reservas.services import expirar_reservas_vencidas, reenviar_avisos_pendentes


class Command(BaseCommand):
    help = "Atualiza empréstimos atrasados e processa reservas vencidas."

    def handle(self, *args, **options):
        atrasados = marcar_atrasados()
        reenviar_avisos_pendentes()
        expiradas, _ = expirar_reservas_vencidas()
        self.stdout.write(f"Empréstimos marcados como atrasados: {atrasados}.")
        self.stdout.write(f"Reservas expiradas: {expiradas}.")
