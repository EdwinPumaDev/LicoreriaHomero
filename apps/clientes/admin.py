
from django.contrib import admin
from apps.clientes.models import Cliente


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "nombre",
        "telefono",
        "ci_nit",
        "activo",
        "creado_en",
    )

    list_display_links = ("id", "nombre")

    search_fields = (
        "nombre",
        "telefono",
        "ci_nit",
    )

    list_filter = (
        "activo",
        "creado_en",
    )

    ordering = ("nombre",)

    list_per_page = 20
