from django.contrib import admin, messages
from django.db import models, transaction
from django.utils import timezone
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin
from django.core.exceptions import ValidationError

from .models import Autor, Categoria, Curso, Emprestimo, Livro, Membro

admin.site.site_title = "Biblioteca FLUI"
admin.site.site_header = "Biblioteca FLUI · Administração"
admin.site.index_title = "Painel de Controle e Gestão"

from biblioteca.services import marcar_atrasados


@admin.register(Categoria)
class CategoriaAdmin(SimpleHistoryAdmin):
    list_display = ("nome",)
    search_fields = ("nome",)


@admin.register(Autor)
class AutorAdmin(admin.ModelAdmin):
    list_display = ("primeiro_nome", "sobrenome")
    search_fields = ("primeiro_nome", "sobrenome")


@admin.register(Curso)
class CursoAdmin(SimpleHistoryAdmin):
    list_display = ("nome",)
    search_fields = ("nome",)
    ordering = ("nome",)


class EmprestimoInline(admin.TabularInline):
    model = Emprestimo
    fields = (
        "livro",
        "data_emprestimo",
        "data_prevista_devolucao",
        "data_devolucao",
        "status",
    )
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

class SituacaoMembroFilter(admin.SimpleListFilter):
    title = "Situação"
    parameter_name = "situacao"

    def lookups(self, request, model_admin):
        return [
            ("regular", "Regular"),
            ("bloqueado", "Bloqueado"),
        ]

    def queryset(self, request, queryset):
        hoje = timezone.localdate()
        pendentes = Emprestimo.objects.filter(
            membro=models.OuterRef("pk")
        ).filter(
            models.Q(status="ATRASADO")
            | models.Q(
                status="EMPRESTADO",
                data_prevista_devolucao__lt=hoje,
            )
        )
        if self.value() == "bloqueado":
            return queryset.filter(models.Exists(pendentes))
        if self.value() == "regular":
            return queryset.exclude(models.Exists(pendentes))
        return queryset

@admin.register(Membro)
class MembroAdmin(SimpleHistoryAdmin):
    autocomplete_fields = ("usuario",)

    list_display = (
        "nome_completo",
        "tipo_membro",
        "ra",
        "siape",
        "curso",
        "periodo",
        "email",
        "situacao_regular",
    )

    list_filter = ("tipo_membro", "curso", SituacaoMembroFilter)
    search_fields = ("nome_completo", "ra", "siape", "email")
    list_select_related = ("curso",)
    inlines = (EmprestimoInline,)

    fieldsets = (
        (
            "Vínculo",
            {
                "fields": ("usuario",)
            },
        ),
        (
            "Dados pessoais",
            {"fields": ("nome_completo", "tipo_membro", "email", "telefone")},
        ),
        (
            "Vínculo acadêmico",
            {"fields": ("ra", "siape", "curso", "periodo")},
        ),
    )
    @admin.display(boolean=True, description="Situação (Regular)")
    def situacao_regular(self, obj):
        return not obj.possui_pendencia()

@admin.register(Emprestimo)
class EmprestimoAdmin(SimpleHistoryAdmin):
    list_display = (
        "membro",
        "livro",
        "data_emprestimo",
        "data_prevista_devolucao",
        "status_colorido",
        "dias_de_atraso",
    )
    list_filter = ("status", "membro__tipo_membro", "data_emprestimo")
    date_hierarchy = "data_emprestimo"
    search_fields = (
        "membro__nome_completo",
        "membro__ra",
        "membro__siape",
        "livro__titulo",
    )
    autocomplete_fields = ("membro", "livro")
    list_select_related = ("membro", "livro")
    actions = ("marcar_como_devolvido",
               "atualizar_atrasos_agora",
               "renovar_selecionados",
               )

    @admin.display(description="Status", ordering="status")
    def status_colorido(self, obj):
        cores = {
            "EMPRESTADO": "#1d4ed8",
            "ATRASADO": "#b91c1c",
            "DEVOLVIDO": "#15803d",
        }
        return format_html(
            '<strong style="color: {}">{}</strong>',
            cores.get(obj.status, "inherit"),
            obj.get_status_display(),
        )

    @admin.display(description="Dias de atraso")
    def dias_de_atraso(self, obj):
        if not obj.data_prevista_devolucao:
            return None

        if obj.status == "DEVOLVIDO":
            if not obj.data_devolucao:
                return None
            referencia = obj.data_devolucao
        else:
            referencia = timezone.localdate()

        return max((referencia - obj.data_prevista_devolucao).days, 0)

    @admin.action(description="Marcar como devolvido", permissions=["change"])
    def marcar_como_devolvido(self, request, queryset):
        ativos = {"EMPRESTADO", "ATRASADO"}
        data_devolucao = timezone.localdate()
        devolvidos = ignorados = 0

        for pk in queryset.values_list("pk", flat=True):
            with transaction.atomic():
                emprestimo = (
                    Emprestimo.objects.select_for_update().filter(pk=pk).first()
                )
                if (
                    emprestimo is None
                    or emprestimo.status not in ativos
                    or not self.has_change_permission(request, emprestimo)
                ):
                    ignorados += 1
                    continue

                emprestimo.livro = Livro.objects.select_for_update().get(
                    pk=emprestimo.livro_id
                )
                emprestimo.status = "DEVOLVIDO"
                emprestimo.data_devolucao = data_devolucao
                emprestimo.save(update_fields=["status", "data_devolucao"])
                devolvidos += 1

        if devolvidos:
            self.message_user(
                request,
                f"Devoluções registradas: {devolvidos}.",
                messages.SUCCESS,
            )

        if ignorados:
            self.message_user(
                request,
                f"Registros ignorados: {ignorados}.",
                messages.WARNING,
            )


    @admin.action(description="Atualizar atrasos agora")
    def atualizar_atrasos_agora(self, request, queryset):
        total = marcar_atrasados()

        self.message_user(
            request,
            f"{total} empréstimo(s) atualizado(s) para ATRASADO."
        )

    @admin.action(description="Renovar empréstimos selecionados")
    def renovar_selecionados(self, request, queryset):
        renovados = 0
        motivos_ignorados = {}

        for emprestimo in queryset:
            pode_renovar, motivo = emprestimo.pode_renovar()

            if not pode_renovar:
                motivos_ignorados[motivo] = (
                    motivos_ignorados.get(motivo, 0) + 1
                )
                continue

            try:
                emprestimo.renovar()
                renovados += 1
            except ValidationError as erro:
                motivo = "; ".join(erro.messages)
                motivos_ignorados[motivo] = (
                    motivos_ignorados.get(motivo, 0) + 1
                )

        if renovados:
            self.message_user(
                request,
                f"{renovados} empréstimo(s) renovado(s) com sucesso.",
                messages.SUCCESS,
            )

        for motivo, quantidade in motivos_ignorados.items():
            self.message_user(
                request,
                f"{quantidade} empréstimo(s) não renovado(s): {motivo}",
                messages.WARNING,
            )

@admin.register(Livro)
class LivroAdmin(SimpleHistoryAdmin):
    fields = (
        "capa",
        "image_preview",
        "titulo",
        "autores",
        "categoria",
        "qtd_total",
        "qtd_disponivel",
        "disponivel",
    )
    readonly_fields = ("image_preview", "qtd_disponivel")
    list_display = (
        "titulo",
        "image_preview",
        "categoria",
        "qtd_total",
        "qtd_disponivel",
        "disponivel",
    )
    list_filter = ("categoria", "disponivel")
    search_fields = ("titulo", "autores__primeiro_nome", "autores__sobrenome")
    filter_horizontal = ("autores",)
    actions = ["verificar_consistencia_estoque", "reprocessar_fila"]

    def save_model(self, request, obj, form, change):
        emprestimos_ativos = Emprestimo.objects.filter(
            livro_id=obj.pk,
            status__in=["EMPRESTADO", "ATRASADO"],
        ).count()

        obj.qtd_disponivel = max(
            0, obj.qtd_total - emprestimos_ativos
        )

        if not change and obj.qtd_disponivel == 0:
            obj.disponivel = False

        super().save_model(request, obj, form, change)
        
    @admin.display(description="Capa")
    def image_preview(self, obj):
        if obj and obj.capa:
            return format_html(
                '<img src="{}" style="width: 90px; height: auto;" />',
                obj.capa.url,
            )
        return "Sem imagem"

    @admin.action(description="Verificar consistência do estoque")
    def verificar_consistencia_estoque(self, request, queryset):
        inconsistencias = []

        for livro in queryset:
            emprestimos_ativos = livro.livros_emprestados.filter(
                status__in=("EMPRESTADO", "ATRASADO")
            ).count()

            emprestimos_registrados = livro.qtd_total - livro.qtd_disponivel

            if emprestimos_registrados != emprestimos_ativos:
                inconsistencias.append(
                    f"{livro.titulo}: estoque indica {emprestimos_registrados} "
                    f"emprestado(s), mas existem {emprestimos_ativos} empréstimo(s) ativo(s)."
                )

        if inconsistencias:
            self.message_user(
                request,
                "Inconsistências encontradas: " + " | ".join(inconsistencias)
            )
        else:
            self.message_user(
                request,
                "Estoque consistente para todos os livros selecionados."
            )

    @admin.action(description="Reprocessar fila", permissions=["change"])
    def reprocessar_fila(self, request, queryset):
        from reservas.services import promover_fila

        total_promovidas = 0
        for livro_id in queryset.values_list("pk", flat=True):
            livro = Livro.objects.get(pk=livro_id)
            total_promovidas += len(promover_fila(livro))

        self.message_user(
            request,
            f"Reservas promovidas: {total_promovidas}.",
            messages.SUCCESS,
        )
