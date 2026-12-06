
from django.urls import path
from apps.clientes import views

app_name = "clientes"

urlpatterns = [
    path("", views.lista_clientes, name="lista"),
    path("nuevo/", views.crear_cliente, name="crear"),
    path("<int:pk>/", views.detalle_cliente, name="detalle"),
    path("<int:pk>/editar/", views.editar_cliente, name="editar"),
    path(
        "<int:pk>/cambiar-estado/",
        views.cambiar_estado_cliente,
        name="cambiar_estado",
    ),
]
