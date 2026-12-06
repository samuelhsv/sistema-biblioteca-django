
from django.shortcuts import render
from biblioteca.models import Livro, Categoria
from reservas.services import expirar_reservas_vencidas
from django.db.models import Q, Count, F, Value
from django.views.generic import ListView, DetailView
from django.db.models.functions import Greatest, Concat
from reservas.models import Reserva
from biblioteca.utils import obter_membro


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
            qtd_livre=Greatest(
                F('qtd_disponivel') - F('reservas_aguardando'),
                Value(0)
            )
        ).order_by('titulo')

        termo = self.request.GET.get('q', '').strip()

        if termo:
            qs = qs.annotate(
                nome_autor=Concat(
                    'autores__primeiro_nome',
                    Value(' '),
                    'autores__sobrenome'
                )
            ).filter(
                Q(titulo__icontains=termo) |
                Q(nome_autor__icontains=termo)
            ).distinct()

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
            )
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        membro = obter_membro(self.request)

        context['possui_pendencia'] = (
            membro.possui_pendencia() if membro else False
        )
        context['qtd_livre'] = self.object.qtd_livre_para_reserva

        return context


def inicio(request):
    expirar_reservas_vencidas()
    total_titulos = Livro.objects.count()

    total_disponiveis = sum(
        Livro.objects.values_list('qtd_disponivel', flat=True)
    )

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
<<<<<<< HEAD
=======



>>>>>>> origin/develop
