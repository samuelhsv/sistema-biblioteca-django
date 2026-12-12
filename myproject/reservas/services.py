import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils.timezone import now

from biblioteca.models import Livro

from .models import Reserva


logger = logging.getLogger(__name__)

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
        reserva.notificada_em = None
        reserva.save(update_fields=["status", "expira_em", "notificada_em"])
        transaction.on_commit(lambda pk=reserva.pk: notificar_reserva(pk))


@transaction.atomic
def expirar_reservas_vencidas():
    """Encerra as reservas vencidas e libera seus lugares na fila."""
    agora = now()
    vencidas = Reserva.objects.filter(
        status=Reserva.Status.AGUARDANDO_RETIRADA, expira_em__lte=agora
    )
    livros = Livro.objects.select_for_update().filter(
        pk__in=vencidas.values("livro_id")
    ).order_by("pk")
    total = 0
    afetados = set()
    for livro in livros:
        expiradas = list(vencidas.select_for_update().filter(livro=livro).order_by("pk"))
        for reserva in expiradas:
            reserva.status = Reserva.Status.EXPIRADA
            reserva.encerrada_em = agora
            reserva.save(update_fields=["status", "encerrada_em"])
        if expiradas:
            total += len(expiradas)
            afetados.add(livro.pk)
            promover_fila(livro, agora, len(expiradas))
    return total, afetados


@transaction.atomic
def notificar_reserva(pk):
    reserva = (
        Reserva.objects.select_for_update().select_related("livro", "membro")
        .filter(pk=pk, status=Reserva.Status.AGUARDANDO_RETIRADA,
                expira_em__gt=now(), notificada_em__isnull=True)
        .first()
    )
    if reserva is None or not reserva.membro.email:
        return False

    link = settings.SITE_URL.rstrip("/") + reverse("minha_conta")
    try:
        enviados = send_mail(
            "Sua reserva está disponível para retirada",
            f'O livro "{reserva.livro.titulo}" está disponível. '
            f'Acesse sua conta para conferir o prazo e confirmar ou liberar a reserva: {link}',
            settings.DEFAULT_FROM_EMAIL,
            [reserva.membro.email],
        )
    except Exception:
        logger.exception("Falha ao enviar aviso da reserva %s", pk)
        return False

    if enviados:
        reserva.notificada_em = now()
        reserva.save(update_fields=["notificada_em"])
    return bool(enviados)


def reenviar_avisos_pendentes():
    pendentes = Reserva.objects.filter(
        status=Reserva.Status.AGUARDANDO_RETIRADA,
        expira_em__gt=now(),
        notificada_em__isnull=True,
    ).values_list("pk", flat=True)
    return sum(notificar_reserva(pk) for pk in list(pendentes))


@transaction.atomic
def responder_reserva(membro, pk, decisao):
    reservas = Reserva.objects.filter(pk=pk, membro=membro)
    livro_id = reservas.values_list("livro_id", flat=True).first()
    if livro_id is None:
        return None
    livro = Livro.objects.select_for_update().get(pk=livro_id)
    reserva = reservas.select_for_update().first()
    if reserva is None:
        return None
    agora = now()
    if reserva.status != Reserva.Status.AGUARDANDO_RETIRADA or reserva.esta_vencida():
        return False

    if decisao == "aceitar":
        if reserva.aceita_em is None:
            reserva.aceita_em = agora
            reserva.save(update_fields=["aceita_em"])
    else:
        reserva.status = Reserva.Status.CANCELADA
        reserva.encerrada_em = agora
        reserva.save(update_fields=["status", "encerrada_em"])
        promover_fila(livro, agora, 1)
    return True
