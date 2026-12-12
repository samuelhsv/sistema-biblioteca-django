from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from biblioteca.models import Livro

from . import services
from .models import Reserva


def _membro_logado(request):
    return getattr(request.user, "membro", None)


def _destino(request, padrao="portal:inicio"):
    proximo = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(
        proximo,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return proximo
    return reverse(padrao)


@login_required
@require_POST
def solicitar_reserva(request, livro_pk):
    livro = get_object_or_404(Livro, pk=livro_pk)
    membro = _membro_logado(request)

    if membro is None:
        messages.error(
            request,
            "Seu usuário não está vinculado a um membro da biblioteca."
        )
        return redirect(_destino(request))

    try:
        reserva = services.solicitar(membro, livro)
    except ValidationError as erro:
        messages.error(request, " ".join(erro.messages))
    else:
        if reserva.status == Reserva.Status.AGUARDANDO_RETIRADA:
            prazo = timezone.localtime(reserva.expira_em)
            messages.success(
                request,
                f"Exemplar reservado! Retire até {prazo:%d/%m às %H:%M}."
            )
        else:
            messages.success(
                request,
                f"Você entrou na fila (posição {reserva.posicao_na_fila()})."
            )

    return redirect(_destino(request))


@login_required
@require_POST
def cancelar_reserva(request, pk):
    membro = _membro_logado(request)

    if membro is None:
        messages.error(
            request,
            "Seu usuário não possui cadastro de membro."
        )
        return redirect("inicio")

    reserva = get_object_or_404(
        Reserva,
        pk=pk,
        membro=membro,
    )

    try:
        services.cancelar(reserva)
    except ValidationError as erro:
        messages.error(request, " ".join(erro.messages))
    else:
        messages.success(request, "Reserva cancelada com sucesso.")

    return redirect(_destino(request, padrao="minha_conta"))