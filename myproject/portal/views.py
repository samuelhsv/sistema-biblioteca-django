
from django.shortcuts import render
from django.db.models import Q, Count, F, Value, Exists, OuterRef, Case, When, Sum
from django.views.generic import ListView, DetailView
from django.db.models.functions import Greatest, Concat

from biblioteca.models import Livro, Categoria, Autor
from biblioteca.utils import obter_membro
from reservas.services import expirar_reservas_vencidas, situacao_reserva, Situacao
from reservas.models import Reserva


class CatalogoView(ListView):
    model = Livro
    template_name = 'portal/catalogo.html'
    context_object_name = 'livros'
    paginate_by = 12

    def get_queryset(self):
        expirar_reservas_vencidas()

        qs = Livro.objects.select_related(
            'categoria'
        ).prefetch_related(
            'autores'
        ).annotate(
            reservas_aguardando=Count(
                'reservas',
                filter=Q(
                    reservas__status=Reserva.Status.AGUARDANDO_RETIRADA
                ),
                distinct=True
            ),
            reservas_na_fila=Count(
                'reservas',
                filter=Q(
                    reservas__status=Reserva.Status.NA_FILA
                ),
                distinct=True
            )
        ).annotate(
            qtd_livre=Case(
                When(disponivel=False, then=Value(0)),
                default=Greatest(
                    F('qtd_disponivel') - F('reservas_aguardando'),
                    Value(0)
                )
            )
        ).order_by('titulo')

        termo = self.request.GET.get('q', '').strip()

        if termo:
            autores_encontrados = Livro.objects.filter(
                pk=OuterRef('pk')
            ).annotate(
                nome_completo=Concat(
                    'autores__primeiro_nome',
                    Value(' '),
                    'autores__sobrenome'
                )
            ).filter(
                nome_completo__icontains=termo
            )
            qs = qs.annotate(
                autor_encontrado=Exists(autores_encontrados)
            ).filter(
                Q(titulo__icontains=termo) |
                Q(autor_encontrado=True)
            )

        categoria = self.request.GET.get('categoria')

        if categoria:
            qs = qs.filter(categoria_id=categoria)

        if self.request.GET.get('disponiveis'):
            qs = qs.filter(qtd_livre__gt=0)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context['categorias'] = Categoria.objects.all().order_by('nome')
        context['busca'] = self.request.GET.get('q', '')
        context['categoria_selecionada'] = self.request.GET.get('categoria', '')
        context['somente_disponiveis'] = self.request.GET.get('disponiveis', '')

        return context


class DetalheLivroView(DetailView):
    model = Livro
    template_name = 'portal/detalhe_livro.html'
    context_object_name = 'livro'

    def get_queryset(self):
        return Livro.objects.select_related(
            'categoria'
        ).prefetch_related(
            'autores'
        ).annotate(
            reservas_na_fila=Count(
                'reservas',
                filter=Q(
                    reservas__status=Reserva.Status.NA_FILA
                ),
                distinct=True
            ),
            reservas_aguardando=Count(
                'reservas',
                filter=Q(
                    reservas__status=Reserva.Status.AGUARDANDO_RETIRADA
                ),
                distinct=True
            )
        ).annotate(
            qtd_livre=Case(
                When(disponivel=False, then=Value(0)),
                default=Greatest(
                    F('qtd_disponivel') - F('reservas_aguardando'),
                    Value(0)
                )
            )
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        membro = obter_membro(self.request)
        context['situacao'] = situacao_reserva(membro, self.object)
        context['Situacao'] = Situacao

        return context


def inicio(request):
    expirar_reservas_vencidas()
    total_titulos = Livro.objects.count()

    total_disponiveis = Livro.objects.aggregate(
        total=Sum('qtd_disponivel')
    )['total'] or 0

    total_categorias = Categoria.objects.count()

    livros_recentes = Livro.objects.select_related(
        'categoria'
    ).prefetch_related(
        'autores'
    ).order_by(
        '-id'
    )[:6]

    return render(request, 'portal/inicio.html', {
        'total_titulos': total_titulos,
        'total_disponiveis': total_disponiveis,
        'total_categorias': total_categorias,
        'livros_recentes': livros_recentes
    })