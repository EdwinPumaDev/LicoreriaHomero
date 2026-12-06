
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, Sum, Count, Max
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from apps.clientes.models import Cliente
from apps.clientes.forms import ClienteForm
from apps.ventas.models import Venta
from apps.usuarios.permisos import todos_los_cargos


@login_required
@todos_los_cargos
def lista_clientes(request):
    busqueda = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "").strip()

    clientes = Cliente.objects.all()

    if busqueda:
        clientes = clientes.filter(
            Q(nombre__icontains=busqueda)
            | Q(telefono__icontains=busqueda)
            | Q(ci_nit__icontains=busqueda)
        )

    if estado == "activos":
        clientes = clientes.filter(activo=True)
    elif estado == "inactivos":
        clientes = clientes.filter(activo=False)

    paginator = Paginator(clientes, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "clientes/lista.html",
        {
            "clientes": page_obj.object_list,
            "page_obj": page_obj,
            "q": busqueda,
            "estado": estado,
            "total_clientes": Cliente.objects.count(),
            "clientes_activos": Cliente.objects.filter(activo=True).count(),
        },
    )


@login_required
@todos_los_cargos
def crear_cliente(request):
    if request.method == "POST":
        form = ClienteForm(request.POST)

        if form.is_valid():
            cliente = form.save()
            messages.success(
                request,
                f"El cliente {cliente.nombre} fue registrado correctamente.",
            )
            return redirect("clientes:lista")
    else:
        form = ClienteForm()

    return render(
        request,
        "clientes/crear.html",
        {"form": form},
    )


@login_required
@todos_los_cargos
def detalle_cliente(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)

    # Fecha actual según la zona horaria del proyecto.
    hoy = timezone.localdate()

    # Obtener únicamente las ventas confirmadas del cliente.
    ventas_cliente = Venta.objects.filter(
        cliente=cliente,
        estado=Venta.Estado.CONFIRMADA,
    ).select_related(
        "usuario"
    ).order_by(
        "-fecha"
    )

    # Estadísticas generales de compras del cliente.
    estadisticas = ventas_cliente.aggregate(
        total_comprado=Sum("total"),
        cantidad_compras=Count("id"),
        ultima_compra=Max("fecha"),
    )

    total_comprado = estadisticas["total_comprado"] or Decimal("0.00")
    cantidad_compras = estadisticas["cantidad_compras"] or 0
    ultima_compra = estadisticas["ultima_compra"]

    # Compras realizadas durante el mes actual.
    ventas_mes_cliente = ventas_cliente.filter(
        fecha__year=hoy.year,
        fecha__month=hoy.month,
    )

    estadisticas_mes = ventas_mes_cliente.aggregate(
        total_mes=Sum("total"),
        cantidad_mes=Count("id"),
    )

    total_mes_cliente = estadisticas_mes["total_mes"] or Decimal("0.00")
    cantidad_mes_cliente = estadisticas_mes["cantidad_mes"] or 0

    # Identificar al cliente que más compró durante el mes.
    top_cliente_mes = (
        Cliente.objects.filter(
            ventas__estado=Venta.Estado.CONFIRMADA,
            ventas__fecha__year=hoy.year,
            ventas__fecha__month=hoy.month,
        )
        .annotate(
            total_mes=Sum("ventas__total"),
            cantidad_ventas_mes=Count("ventas__id"),
        )
        .order_by("-total_mes", "nombre")
        .first()
    )

    cliente_es_top_mes = (
        top_cliente_mes is not None
        and top_cliente_mes.pk == cliente.pk
    )

    # Paginación del historial de compras.
    paginator = Paginator(ventas_cliente, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "clientes/detalle.html",
        {
            "cliente": cliente,
            "ventas": page_obj.object_list,
            "page_obj": page_obj,
            "total_comprado": total_comprado,
            "cantidad_compras": cantidad_compras,
            "ultima_compra": ultima_compra,
            "total_mes_cliente": total_mes_cliente,
            "cantidad_mes_cliente": cantidad_mes_cliente,
            "top_cliente_mes": top_cliente_mes,
            "cliente_es_top_mes": cliente_es_top_mes,
            "nombre_mes": hoy.strftime("%B %Y"),
        },
    )


@login_required
@todos_los_cargos
def editar_cliente(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)

    if request.method == "POST":
        form = ClienteForm(request.POST, instance=cliente)

        if form.is_valid():
            cliente = form.save()
            messages.success(
                request,
                f"Los datos de {cliente.nombre} fueron actualizados.",
            )
            return redirect("clientes:detalle", pk=cliente.pk)
    else:
        form = ClienteForm(instance=cliente)

    return render(
        request,
        "clientes/crear.html",
        {
            "form": form,
            "cliente": cliente,
            "modo_edicion": True,
        },
    )


@login_required
@todos_los_cargos
def cambiar_estado_cliente(request, pk):
    if request.method == "POST":
        cliente = get_object_or_404(Cliente, pk=pk)
        cliente.activo = not cliente.activo
        cliente.save(update_fields=["activo", "actualizado_en"])

        estado = "activado" if cliente.activo else "desactivado"

        messages.success(
            request,
            f"El cliente {cliente.nombre} fue {estado} correctamente.",
        )

    return redirect("clientes:lista")
