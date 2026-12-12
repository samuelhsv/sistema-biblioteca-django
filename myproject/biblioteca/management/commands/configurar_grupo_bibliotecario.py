from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = "Cria o grupo Bibliotecário com permissões operacionais mínimas."

    MODELOS = {
        "biblioteca": ("autor", "categoria", "curso", "emprestimo", "livro", "membro"),
        "reservas": ("reserva",),
        "inventario": ("conferencia", "itemconferencia"),
    }

    @transaction.atomic
    def handle(self, *args, **options):
        grupo, _ = Group.objects.get_or_create(name="Bibliotecário")
        permissoes = Permission.objects.none()
        for app_label, modelos in self.MODELOS.items():
            permissoes |= Permission.objects.filter(
                content_type__app_label=app_label,
                content_type__model__in=modelos,
                codename__in=[
                    f"{acao}_{modelo}"
                    for modelo in modelos
                    for acao in ("view", "add", "change")
                ],
            )
        grupo.permissions.set(permissoes)
        self.stdout.write(
            self.style.SUCCESS(
                f"Grupo Bibliotecário configurado com {permissoes.count()} permissões. "
                "Adicione somente os usuários autorizados pelo admin do Django."
            )
        )
