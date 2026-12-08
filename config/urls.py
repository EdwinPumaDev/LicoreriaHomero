
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.views.static import serve

from apps.usuarios.views import dashboard
from apps.auditoria.views import LoginAuditoriaView, LogoutAuditoriaView


urlpatterns = [
    # ADMINISTRADOR DE DJANGO
    path("admin/", admin.site.urls),

    # PÁGINA PÚBLICA
    path("", include("apps.publico.urls")),

    # ACCESO ADMINISTRATIVO
    path(
        "acceso/",
        LoginAuditoriaView.as_view(
            template_name="usuarios/login.html",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),

    path("dashboard/", dashboard, name="dashboard"),

    # MÓDULOS ADMINISTRATIVOS
    path("usuarios/", include("apps.usuarios.urls")),
    path("productos/", include("apps.productos.urls")),
    path("proveedores/", include("apps.proveedores.urls")),
    path("compras/", include("apps.compras.urls")),
    path("inventario/", include("apps.inventario.urls")),
    path("ventas/", include("apps.ventas.urls")),
    path("caja/", include("apps.caja.urls")),
    path("reportes/", include("apps.reportes.urls")),
    path("auditoria/", include("apps.auditoria.urls")),
    path("clientes/", include("apps.clientes.urls")),

    # PERSONALIZACIÓN
    path(
        "personalizacion/",
        include("apps.configuracion.urls"),
    ),

    # CERRAR SESIÓN
    path(
        "cerrar-sesion/",
        LogoutAuditoriaView.as_view(),
        name="logout",
    ),
]


# ==========================================================
# ARCHIVOS MULTIMEDIA
# DEMOSTRACIÓN EN RENDER
# ==========================================================

urlpatterns += [
    re_path(
        r"^media/(?P<path>.*)$",
        serve,
        {
            "document_root": settings.MEDIA_ROOT,
        },
    ),
]
