from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views import View

from reservas.models import Reserva

from .models import Emprestimo
from reservas.services import responder_reserva


def inicio(request):
    membro = None

    if request.user.is_authenticated:
        try:
            membro = request.user.membro
        except ObjectDoesNotExist:
            pass

    return render(
        request,
        "biblioteca/inicio.html",
        {"membro": membro},
    )


class MinhaContaView(LoginRequiredMixin, View):
    template_name = "biblioteca/minha_conta.html"

    def get(self, request):
        try:
            membro = request.user.membro
        except ObjectDoesNotExist:
            messages.warning(
                request,
                "Seu usuário não possui um cadastro de membro."
            )
            return redirect("inicio")

        emprestimos_ativos = membro.livros_emprestados.filter(
            status__in=["EMPRESTADO", "ATRASADO"]
        ).select_related("livro").annotate(
            livro_na_fila=Exists(
                Reserva.objects.filter(
                    livro_id=OuterRef("livro_id"),
                    status=Reserva.Status.NA_FILA,
                )
            )
        ).order_by("data_prevista_devolucao")

        hoje = timezone.localdate()

        possui_pendencia = membro.possui_pendencia()

        for emprestimo in emprestimos_ativos:
            diferenca = (
                emprestimo.data_prevista_devolucao - hoje
            ).days

            emprestimo.dias_restantes = max(diferenca, 0)
            emprestimo.dias_atraso = max(-diferenca, 0)
            emprestimo.vence_hoje = diferenca == 0

            pode, motivo = emprestimo.pode_renovar(
                possui_pendencia=possui_pendencia,
                livro_na_fila=emprestimo.livro_na_fila,
            )
            emprestimo.pode_renovacao = pode
            emprestimo.motivo_renovacao = motivo

        reservas = membro.reservas.select_related(
            "livro"
        ).order_by("criada_em")

        historico = membro.livros_emprestados.filter(
            status="DEVOLVIDO"
        ).select_related("livro").order_by("-data_devolucao")

        paginador = Paginator(historico, 5)
        pagina = request.GET.get("pagina")
        historico_paginado = paginador.get_page(pagina)

        return render(
            request,
            self.template_name,
            {
                "membro": membro,
                "emprestimos_ativos": emprestimos_ativos,
                "reservas": reservas,
                "historico": historico_paginado,
            },
        )


class RenovarEmprestimoView(LoginRequiredMixin, View):

    def post(self, request, pk):
        try:
            membro = request.user.membro
        except ObjectDoesNotExist:
            messages.error(request, "Você não possui cadastro de membro.")
            return redirect("inicio")

        emprestimo = get_object_or_404(
            Emprestimo,
            pk=pk,
            membro=membro,
        )

        try:
            emprestimo.renovar()
            messages.success(request, "Empréstimo renovado com sucesso!")
        except ValidationError as erro:
            messages.error(request, " ".join(erro.messages))

        return redirect("minha_conta")


class ResponderReservaView(LoginRequiredMixin, View):
    def post(self, request, pk):
        membro = getattr(request.user, "membro", None)
        if membro is None:
            raise Http404
        decisao = request.POST.get("decisao")
        if decisao not in {"aceitar", "recusar"}:
            return HttpResponseBadRequest("Resposta inválida.")
        resultado = responder_reserva(membro, pk, decisao)
        if resultado is None:
            raise Http404
        if resultado:
            messages.success(request, "Resposta registrada.")
        else:
            messages.warning(request, "Esta reserva já foi encerrada ou está vencida.")
        return redirect("minha_conta")
