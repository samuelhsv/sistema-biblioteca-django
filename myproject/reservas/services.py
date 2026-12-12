import logging
from datetime import timedelta
import time
from django.utils.timezone import now

from django.core.exceptions import ValidationError
from django.db import OperationalError, connection, transaction
from django.db.models import F
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from dataclasses import dataclass
from typing import Optional

from biblioteca.models import Livro
from biblioteca.utils import enviar_email
from .models import Reserva

logger = logging.getLogger(__name__)

PRAZO_RETIRADA = timedelta(hours=24)
LIMITE_RESERVAS_ATIVAS = 3
STATUS_ATIVOS = (Reserva.Status.NA_FILA, Reserva.Status.AGUARDANDO_RETIRADA)


def validar_solicitacao(membro, livro):
    """
    Levanta ValidationError com o motivo se o membro NÃO pode reservar o livro.
    """
    if not livro.disponivel and livro.qtd_disponivel > 0:
        raise ValidationError("Este livro está indisponível para novas reservas.")

    if membro.possui_pendencia():
        raise ValidationError("Você tem devolução pendente e não pode reservar novos livros.")

    ativas = Reserva.objects.filter(membro=membro, status__in=STATUS_ATIVOS)

    if ativas.filter(livro=livro).exists():
        raise ValidationError("Você já tem uma reserva ativa deste livro.")

    if membro.livros_emprestados.filter(
        livro=livro, status__in=["EMPRESTADO", "ATRASADO"]
    ).exists():
        raise ValidationError("Você já está com este livro emprestado.")

    if ativas.count() >= LIMITE_RESERVAS_ATIVAS:
        raise ValidationError(
            f"Você atingiu o limite de {LIMITE_RESERVAS_ATIVAS} reservas ativas."
        )


def liberar_para_retirada(reserva, agora=None):
    """
    Marca a reserva como aguardando retirada. NÃO salva: quem chama salva.
    """
    agora = agora or timezone.now()
    reserva.status = Reserva.Status.AGUARDANDO_RETIRADA
    reserva.notificada_em = None
    reserva.avisada_por_email = False
    reserva.expira_em = agora + PRAZO_RETIRADA


@transaction.atomic
def enviar_aviso_reserva(reserva_id):
    """Envia após a transação da reserva e mantém falhas disponíveis para reenvio."""
    reserva = (
        Reserva.objects.select_for_update()
        .select_related("membro", "livro")
        .filter(pk=reserva_id, status=Reserva.Status.AGUARDANDO_RETIRADA,
                expira_em__gt=now(), avisada_por_email=False)
        .first()
    )
    if reserva is None or not reserva.membro.email:
        return False

    email = reserva.membro.email
    prazo = timezone.localtime(reserva.expira_em)
    prazo_formatado = f"{prazo:%d/%m às %H:%M}"
    url = settings.SITE_URL.rstrip("/") + reverse("reservas:responder", args=[reserva.token])
    try:
        enviados = enviar_email(
            assunto=f"Seu livro está disponível: retire até {prazo_formatado}",
            template="emails/reserva_disponivel.txt",
            contexto={
                "livro": reserva.livro,
                "prazo": prazo,
                "prazo_formatado": prazo_formatado,
                "endereco": "IFMG — Campus Ibirité, Sala 407 ou T07",
                "horario": "Segunda a sexta-feira, das 9h às 18h",
                "url_resposta": url,
            },
            destinatario=email,
        )
    except (OSError, TimeoutError):
        logger.exception("Falha no envio do aviso da reserva %s", reserva.pk)
        return False
    if not enviados:
        return False
    reserva.avisada_por_email = True
    reserva.notificada_em = now()
    reserva.save(update_fields=["avisada_por_email", "notificada_em"])
    return True


def reenviar_avisos_pendentes():
    ids = Reserva.objects.filter(
        status=Reserva.Status.AGUARDANDO_RETIRADA, expira_em__gt=now(),
        avisada_por_email=False, membro__email__isnull=False,
    ).values_list("pk", flat=True)
    return sum(enviar_aviso_reserva(pk) for pk in list(ids))


def _bloquear_livro(livro_id):
    """Bloqueia a escrita do livro antes de lê-lo, inclusive no SQLite."""
    Livro.objects.filter(pk=livro_id).update(qtd_total=F("qtd_total"))
    return Livro.objects.get(pk=livro_id)


@transaction.atomic
def _solicitar_atomic(membro, livro):
    """
    SQLite não oferece bloqueio por linha. Este UPDATE sem alteração efetiva
    adquire o bloqueio de escrita antes de consultar a disponibilidade.
    """
    Livro.objects.filter(pk=livro.pk).update(qtd_total=F("qtd_total"))
    livro = Livro.objects.get(pk=livro.pk)
    validar_solicitacao(membro, livro)
    fila_vazia = not Reserva.objects.filter(
        livro=livro,
        status=Reserva.Status.NA_FILA,
    ).exists()
    reserva = Reserva(membro=membro, livro=livro)
    if fila_vazia and livro.qtd_livre_para_reserva > 0:
        liberar_para_retirada(reserva)
    reserva.save()
    if reserva.status == Reserva.Status.AGUARDANDO_RETIRADA:
        transaction.on_commit(lambda pk=reserva.pk: enviar_aviso_reserva(pk), robust=True)
    return reserva


def solicitar(membro, livro):
    """Repete a transação quando o SQLite sinaliza conflito de escrita."""
    tentativas = 5 if connection.vendor == "sqlite" else 1
    for tentativa in range(tentativas):
        try:
            return _solicitar_atomic(membro, livro)
        except OperationalError as erro:
            bloqueio_sqlite = (
                connection.vendor == "sqlite"
                and "locked" in str(erro).lower()
            )
            if not bloqueio_sqlite or tentativa == tentativas - 1:
                raise
            time.sleep(0.05 * (tentativa + 1))


def pode_responder(reserva):
    return (
        reserva.status == Reserva.Status.AGUARDANDO_RETIRADA
        and reserva.expira_em is not None
        and not reserva.esta_vencida()
    )


@transaction.atomic
def cancelar(reserva, *, por_link=False):
    livro = _bloquear_livro(reserva.livro_id)
    reserva = Reserva.objects.select_for_update().get(pk=reserva.pk)
    if por_link and not pode_responder(reserva):
        raise ValidationError("Este link não é mais válido.")
    if reserva.status not in STATUS_ATIVOS:
        raise ValidationError("Esta reserva não pode mais ser cancelada.")
    estava_aguardando = reserva.status == Reserva.Status.AGUARDANDO_RETIRADA
    reserva.status = Reserva.Status.CANCELADA
    reserva.encerrada_em = timezone.now()
    reserva.save()
    if estava_aguardando:
        promover_fila(livro)

class Situacao:
    SEM_LOGIN = "SEM_LOGIN"
    NA_FILA = "NA_FILA"
    AGUARDANDO_RETIRADA = "AGUARDANDO_RETIRADA"
    PENDENCIA = "PENDENCIA"
    LIVRE = "LIVRE"
    SEM_EXEMPLAR = "SEM_EXEMPLAR"
    INDISPONIVEL = "INDISPONIVEL"


@dataclass(frozen=True)
class SituacaoReserva:
    codigo: str
    reserva: Optional[Reserva] = None
    posicao: Optional[int] = None
    fila: int = 0


def situacao_reserva(membro, livro):
    """membro=None quer dizer: visitante ou usuário sem Membro vinculado."""
    fila = Reserva.objects.filter(livro=livro, status=Reserva.Status.NA_FILA).count()

    if membro is None:
        return SituacaoReserva(Situacao.SEM_LOGIN, fila=fila)

    reserva = Reserva.objects.filter(membro=membro, livro=livro, status__in=STATUS_ATIVOS).first()
    if reserva is not None:
        if reserva.status == Reserva.Status.AGUARDANDO_RETIRADA:
            return SituacaoReserva(Situacao.AGUARDANDO_RETIRADA, reserva=reserva, fila=fila)
        return SituacaoReserva(Situacao.NA_FILA, reserva=reserva,
                               posicao=reserva.posicao_na_fila(), fila=fila)

    if membro.possui_pendencia():
        return SituacaoReserva(Situacao.PENDENCIA, fila=fila)
    if not livro.disponivel and livro.qtd_disponivel > 0:
        return SituacaoReserva(Situacao.INDISPONIVEL, fila=fila)
    if fila:
        return SituacaoReserva(Situacao.NA_FILA, fila=fila)
    if livro.qtd_livre_para_reserva > 0:
        return SituacaoReserva(Situacao.LIVRE, fila=fila)
    return SituacaoReserva(Situacao.SEM_EXEMPLAR, fila=fila)

@transaction.atomic
def promover_fila(livro, agora=None, vagas_liberadas=None):
    """Promove a fila para ocupar vagas livres, na ordem de chegada.

    ``vagas_liberadas`` limita a promoção quando chamado pela rotina de
    expiração. Sem esse limite, preenche todas as vagas disponíveis.
    """
    livro = _bloquear_livro(livro.pk)
    agora = agora or now()
    vagas = livro.qtd_livre_para_reserva
    if vagas_liberadas is not None:
        vagas = min(vagas, vagas_liberadas)
    if not vagas:
        return []

    promovidas = []
    while len(promovidas) < vagas and livro.qtd_livre_para_reserva > 0:
        proxima = (
            Reserva.objects.select_for_update()
            .filter(livro=livro, status=Reserva.Status.NA_FILA)
            .order_by("criada_em", "pk")
            .first()
        )
        if proxima is None:
            break
        liberar_para_retirada(proxima, agora=agora)
        proxima.save(
            update_fields=["status", "notificada_em", "expira_em", "avisada_por_email"]
        )
        transaction.on_commit(lambda pk=proxima.pk: enviar_aviso_reserva(pk), robust=True)
        promovidas.append(proxima)
    return promovidas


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
    if not pode_responder(reserva):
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
