from collections import Counter
from datetime import timedelta

from django.db import transaction
from django.utils.timezone import now

from biblioteca.models import Livro

from .models import Reserva


PRAZO_RETIRADA = timedelta(hours=24)


def promover_fila(livro, agora, vagas_liberadas):
    """Preenche as vagas liberadas pela expiração, na ordem de chegada."""
    vagas = min(livro.qtd_livre_para_reserva, vagas_liberadas)
    if not vagas:
        return

    fila = (
        livro.reservas.select_for_update()
        .filter(status=Reserva.Status.NA_FILA)
        .order_by("criada_em", "pk")[:vagas]
    )
    for reserva in fila:
        reserva.status = Reserva.Status.AGUARDANDO_RETIRADA
        reserva.expira_em = agora + PRAZO_RETIRADA
        reserva.save(update_fields=["status", "expira_em"])


@transaction.atomic
def expirar_reservas_vencidas():
    """Encerra as reservas vencidas e libera seus lugares na fila."""
    agora = now()
    vencidas = (
        Reserva.objects.select_for_update()
        .filter(status=Reserva.Status.AGUARDANDO_RETIRADA, expira_em__lte=agora)
        .order_by("pk")
    )
    vagas_por_livro = Counter()
    for reserva in vencidas:
        reserva.status = Reserva.Status.EXPIRADA
        reserva.encerrada_em = agora
        reserva.save(update_fields=["status", "encerrada_em"])
        vagas_por_livro[reserva.livro_id] += 1

    if vagas_por_livro:
        livros = (
            Livro.objects.select_for_update()
            .filter(pk__in=vagas_por_livro)
            .order_by("pk")
        )
        for livro in livros:
            promover_fila(livro, agora, vagas_por_livro[livro.pk])

    return sum(vagas_por_livro.values()), set(vagas_por_livro)
