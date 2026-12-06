from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from collections import defaultdict
from xml.sax.saxutils import escape

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Count, F
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from apps.ventas.models import Venta, DetalleVenta
from apps.productos.models import Producto
from apps.caja.models import IngresoCaja
from apps.usuarios.permisos import administrador_o_encargado


CERO = Decimal("0.00")


# =========================================================
# FILTROS DE FECHAS
# =========================================================

def obtener_filtros(request):
    hoy = timezone.localdate()
    inicio_predeterminado = hoy.replace(day=1)

    fecha_inicio = request.GET.get("desde") or inicio_predeterminado.isoformat()
    fecha_fin = request.GET.get("hasta") or hoy.isoformat()

    try:
        desde = date.fromisoformat(fecha_inicio)
        hasta = date.fromisoformat(fecha_fin)

        if desde > hasta:
            raise ValueError

    except (TypeError, ValueError):
        desde = inicio_predeterminado
        hasta = hoy
        fecha_inicio = desde.isoformat()
        fecha_fin = hasta.isoformat()

    return desde, hasta, fecha_inicio, fecha_fin


# =========================================================
# FUNCIONES AUXILIARES
# =========================================================

def _suma(queryset, campo):
    resultado = queryset.aggregate(
        total=Sum(campo)
    )["total"]

    return resultado if resultado is not None else CERO


def _costo_detalle(detalles):
    """
    Calcula los costos en Python para evitar conflictos
    de agregación con expresiones F() en Django.
    """
    total = CERO

    for detalle in detalles:
        total += (
            detalle.costo_unitario * detalle.cantidad
        )

    return total


def _utilidad_detalle(detalles):
    """
    Utilidad estimada por detalle:
    (precio - costo) * cantidad - descuento.
    """
    total = CERO

    for detalle in detalles:
        utilidad = (
            (detalle.precio_unitario - detalle.costo_unitario)
            * detalle.cantidad
        ) - detalle.descuento

        total += utilidad

    return total


def _nombre_usuario(usuario):
    if usuario is None:
        return "Usuario no disponible"

    nombre = ""

    if hasattr(usuario, "get_full_name"):
        nombre = usuario.get_full_name()

    if nombre:
        return nombre

    if hasattr(usuario, "get_username"):
        return usuario.get_username()

    return str(usuario.pk)


def _agregar_nombres_usuarios(filas):
    ids = [
        fila["usuario_id"]
        for fila in filas
        if fila.get("usuario_id")
    ]

    usuarios = get_user_model().objects.in_bulk(ids)

    resultado = []

    for fila in filas:
        copia = dict(fila)

        copia["usuario_nombre"] = _nombre_usuario(
            usuarios.get(fila.get("usuario_id"))
        )

        resultado.append(copia)

    return resultado


# =========================================================
# AGRUPAR PRODUCTOS, CATEGORÍAS Y MARCAS EN PYTHON
# =========================================================

def _agrupar_detalles(detalles):
    productos = {}
    categorias = {}
    marcas = {}

    for detalle in detalles:
        producto = detalle.producto

        cantidad = detalle.cantidad
        subtotal = detalle.subtotal
        costo = detalle.costo_unitario * cantidad

        # PRODUCTOS
        clave_producto = producto.pk

        if clave_producto not in productos:
            productos[clave_producto] = {
                "producto__codigo": producto.codigo,
                "producto__nombre": producto.nombre,
                "cantidad": 0,
                "total": CERO,
                "costo": CERO,
                "utilidad": CERO,
            }

        productos[clave_producto]["cantidad"] += cantidad
        productos[clave_producto]["total"] += subtotal
        productos[clave_producto]["costo"] += costo
        productos[clave_producto]["utilidad"] += subtotal - costo

        # CATEGORÍAS
        nombre_categoria = (
            producto.categoria.nombre
            if producto.categoria
            else "Sin categoría"
        )

        if nombre_categoria not in categorias:
            categorias[nombre_categoria] = {
                "categoria_nombre": nombre_categoria,
                "cantidad": 0,
                "total": CERO,
                "costo": CERO,
                "utilidad": CERO,
            }

        categorias[nombre_categoria]["cantidad"] += cantidad
        categorias[nombre_categoria]["total"] += subtotal
        categorias[nombre_categoria]["costo"] += costo
        categorias[nombre_categoria]["utilidad"] += subtotal - costo

        # MARCAS
        nombre_marca = (
            producto.marca.nombre
            if producto.marca
            else "Sin marca"
        )

        if nombre_marca not in marcas:
            marcas[nombre_marca] = {
                "marca_nombre": nombre_marca,
                "cantidad": 0,
                "total": CERO,
            }

        marcas[nombre_marca]["cantidad"] += cantidad
        marcas[nombre_marca]["total"] += subtotal

    productos_lista = sorted(
        productos.values(),
        key=lambda x: (-x["cantidad"], x["producto__nombre"])
    )[:10]

    categorias_lista = sorted(
        categorias.values(),
        key=lambda x: x["total"],
        reverse=True,
    )

    marcas_lista = sorted(
        marcas.values(),
        key=lambda x: x["total"],
        reverse=True,
    )

    return productos_lista, categorias_lista, marcas_lista


# =========================================================
# OBTENER DATOS DE REPORTES
# =========================================================

def obtener_datos_reportes(desde, hasta):

    # -----------------------------------------------------
    # COMPARACIÓN CON EL PERIODO ANTERIOR
    # Se compara contra un periodo de igual cantidad de días.
    # -----------------------------------------------------

    duracion_periodo = (hasta - desde).days + 1
    periodo_anterior_hasta = desde - timedelta(days=1)
    periodo_anterior_desde = (
        periodo_anterior_hasta - timedelta(days=duracion_periodo - 1)
    )

    ventas_periodo_anterior = Venta.objects.filter(
        estado=Venta.Estado.CONFIRMADA,
        fecha__date__gte=periodo_anterior_desde,
        fecha__date__lte=periodo_anterior_hasta,
    )

    total_ventas_periodo_anterior = _suma(
        ventas_periodo_anterior,
        "total",
    )

    # VENTAS CONFIRMADAS
    ventas = Venta.objects.filter(
        estado=Venta.Estado.CONFIRMADA,
        fecha__date__gte=desde,
        fecha__date__lte=hasta,
    )

    # DETALLES DE LAS VENTAS
    detalles = list(
        DetalleVenta.objects.filter(
            venta__in=ventas
        ).select_related(
            "producto",
            "producto__categoria",
            "producto__marca",
            "venta",
        )
    )

    # INGRESOS VÁLIDOS DE CAJA
    ingresos = IngresoCaja.objects.filter(
        anulado=False,
        fecha__date__gte=desde,
        fecha__date__lte=hasta,
        venta__estado=Venta.Estado.CONFIRMADA,
    ).select_related(
        "usuario",
        "venta",
    )

    # -----------------------------------------------------
    # RESUMEN GENERAL
    # -----------------------------------------------------

    total_ventas = _suma(ventas, "total")
    cantidad_ventas = ventas.count()

    variacion_ventas = total_ventas - total_ventas_periodo_anterior

    if total_ventas_periodo_anterior > CERO:
        porcentaje_variacion = (
            variacion_ventas / total_ventas_periodo_anterior
        ) * Decimal("100")
    else:
        # No existe una base anterior para calcular un porcentaje real.
        porcentaje_variacion = None

    if variacion_ventas > CERO:
        comparacion_tendencia = "subida"
    elif variacion_ventas < CERO:
        comparacion_tendencia = "bajada"
    else:
        comparacion_tendencia = "igual"

    total_ingresos = _suma(ingresos, "monto")

    total_costos = _costo_detalle(detalles)

    utilidad = total_ventas - total_costos

    utilidad_detallada = _utilidad_detalle(detalles)

    # -----------------------------------------------------
    # PRODUCTOS, CATEGORÍAS Y MARCAS
    # -----------------------------------------------------

    (
        productos_mas_vendidos,
        ventas_por_categoria,
        ventas_por_marca,
    ) = _agrupar_detalles(detalles)

    # -----------------------------------------------------
    # MÉTODOS DE PAGO
    # -----------------------------------------------------

    metodos_pago = list(
        ingresos.values("metodo_pago")
        .annotate(
            cantidad=Count("id"),
            total=Sum("monto"),
        )
        .order_by("-total")
    )

    nombres_metodos = dict(IngresoCaja.MetodoPago.choices)

    for metodo in metodos_pago:
        metodo["metodo_pago_nombre"] = nombres_metodos.get(
            metodo["metodo_pago"],
            metodo["metodo_pago"],
        )

    # -----------------------------------------------------
    # VENTAS POR DÍA
    # -----------------------------------------------------

    ventas_por_dia = list(
        ventas.values("fecha__date")
        .annotate(
            cantidad=Count("id"),
            total=Sum("total"),
        )
        .order_by("fecha__date")
    )

    # -----------------------------------------------------
    # VENTAS POR USUARIO
    # -----------------------------------------------------

    ventas_usuario_raw = list(
        ventas.values("usuario_id")
        .annotate(
            cantidad=Count("id"),
            total=Sum("total"),
        )
        .order_by("-total")
    )

    ventas_por_usuario = _agregar_nombres_usuarios(
        ventas_usuario_raw
    )

    # -----------------------------------------------------
    # INGRESOS DE CAJA POR USUARIO
    # -----------------------------------------------------

    ingresos_usuario_raw = list(
        ingresos.values("usuario_id")
        .annotate(
            operaciones=Count("id"),
            total=Sum("monto"),
        )
        .order_by("-total")
    )

    ingresos_por_usuario = _agregar_nombres_usuarios(
        ingresos_usuario_raw
    )

    # -----------------------------------------------------
    # CLIENTES QUE MÁS COMPRAN EN EL PERÍODO
    # -----------------------------------------------------

    clientes_top = list(
        ventas.filter(cliente__isnull=False)
        .values(
            "cliente_id",
            "cliente__nombre",
            "cliente__telefono",
        )
        .annotate(
            total_comprado=Sum("total"),
            cantidad_compras=Count("id"),
        )
        .order_by("-total_comprado", "cliente__nombre")[:10]
    )

    mejor_cliente = clientes_top[0] if clientes_top else None

    # -----------------------------------------------------
    # ESTADO ACTUAL DEL INVENTARIO
    # -----------------------------------------------------

    productos_agotados = list(
        Producto.objects.filter(
            activo=True,
            stock__lte=0,
        ).select_related(
            "categoria",
            "marca",
        ).order_by("nombre")
    )

    productos_stock_bajo = list(
        Producto.objects.filter(
            activo=True,
            stock__gt=0,
            stock__lte=F("stock_minimo"),
        ).select_related(
            "categoria",
            "marca",
        ).order_by("stock", "nombre")
    )

    cantidad_productos_agotados = len(productos_agotados)
    cantidad_productos_stock_bajo = len(productos_stock_bajo)
    cantidad_productos_reponer = (
        cantidad_productos_agotados + cantidad_productos_stock_bajo
    )

    # -----------------------------------------------------
    # GRÁFICOS
    # -----------------------------------------------------

    grafico_ventas_labels = [
        fila["fecha__date"].strftime("%d/%m/%Y")
        for fila in ventas_por_dia
    ]

    grafico_ventas_valores = [
        float(fila["total"] or 0)
        for fila in ventas_por_dia
    ]

    grafico_metodos_labels = [
        fila["metodo_pago_nombre"]
        for fila in metodos_pago
    ]

    grafico_metodos_valores = [
        float(fila["total"] or 0)
        for fila in metodos_pago
    ]

    grafico_categorias_labels = [
        fila["categoria_nombre"]
        for fila in ventas_por_categoria
    ]

    grafico_categorias_valores = [
        float(fila["total"] or 0)
        for fila in ventas_por_categoria
    ]

    return {
        "total_ventas": total_ventas,
        "cantidad_ventas": cantidad_ventas,
        "total_ventas_periodo_anterior": total_ventas_periodo_anterior,
        "variacion_ventas": variacion_ventas,
        "porcentaje_variacion": porcentaje_variacion,
        "comparacion_tendencia": comparacion_tendencia,
        "periodo_anterior_inicio": periodo_anterior_desde,
        "periodo_anterior_fin": periodo_anterior_hasta,
        "total_ingresos": total_ingresos,
        "total_costos": total_costos,
        "utilidad": utilidad,
        "utilidad_detallada": utilidad_detallada,

        "metodos_pago": metodos_pago,
        "productos_mas_vendidos": productos_mas_vendidos,
        "ventas_por_categoria": ventas_por_categoria,
        "ventas_por_marca": ventas_por_marca,
        "ventas_por_dia": ventas_por_dia,
        "ventas_por_usuario": ventas_por_usuario,
        "ingresos_por_usuario": ingresos_por_usuario,

        # Clientes
        "clientes_top": clientes_top,
        "mejor_cliente": mejor_cliente,

        # Alertas de inventario
        "productos_agotados": productos_agotados,
        "productos_stock_bajo": productos_stock_bajo,
        "cantidad_productos_agotados": cantidad_productos_agotados,
        "cantidad_productos_stock_bajo": cantidad_productos_stock_bajo,
        "cantidad_productos_reponer": cantidad_productos_reponer,

        "grafico_ventas_labels": grafico_ventas_labels,
        "grafico_ventas_valores": grafico_ventas_valores,
        "grafico_metodos_labels": grafico_metodos_labels,
        "grafico_metodos_valores": grafico_metodos_valores,
        "grafico_categorias_labels": grafico_categorias_labels,
        "grafico_categorias_valores": grafico_categorias_valores,
    }


# =========================================================
# DASHBOARD
# =========================================================

@login_required
@administrador_o_encargado
def dashboard_reportes(request):
    desde, hasta, fecha_inicio, fecha_fin = obtener_filtros(request)

    contexto = obtener_datos_reportes(desde, hasta)

    contexto.update({
        "fecha_inicio": fecha_inicio,
        "fecha_fin": fecha_fin,
    })

    return render(
        request,
        "reportes/dashboard.html",
        contexto,
    )


# =========================================================
# TABLAS PDF
# =========================================================

def _tabla_pdf(datos, anchos, color_vino):
    tabla = Table(
        datos,
        colWidths=anchos,
        repeatRows=1,
        hAlign="LEFT",
    )

    tabla.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), color_vino),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.35,
             colors.HexColor("#DDDDDD")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                colors.white,
                colors.HexColor("#F8F5F6"),
            ]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )

    return tabla


def _texto(valor):
    return escape(str(valor if valor is not None else ""))


# =========================================================
# EXPORTAR PDF
# =========================================================

@login_required
@administrador_o_encargado
def exportar_pdf(request):
    desde, hasta, fecha_inicio, fecha_fin = obtener_filtros(request)

    datos = obtener_datos_reportes(desde, hasta)

    buffer = BytesIO()

    documento = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=1.3 * cm,
        leftMargin=1.3 * cm,
        topMargin=1.3 * cm,
        bottomMargin=1.3 * cm,
        title="Reporte de Licorería Homero",
        author="Licorería Homero",
    )

    estilos = getSampleStyleSheet()
    vino = colors.HexColor("#701E32")

    titulo = ParagraphStyle(
        "TituloHomero",
        parent=estilos["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=vino,
        alignment=TA_CENTER,
        spaceAfter=6,
    )

    subtitulo = ParagraphStyle(
        "SubtituloHomero",
        parent=estilos["Normal"],
        fontSize=9,
        leading=13,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#666666"),
    )

    encabezado = ParagraphStyle(
        "EncabezadoHomero",
        parent=estilos["Heading2"],
        fontSize=11,
        textColor=vino,
        spaceBefore=12,
        spaceAfter=6,
    )

    normal = ParagraphStyle(
        "CeldaHomero",
        parent=estilos["Normal"],
        fontSize=8,
        leading=10,
    )

    contenido = [
        Paragraph("LICORERÍA HOMERO", titulo),
        Paragraph("INFORME GENERAL DE REPORTES", subtitulo),
        Spacer(1, 5),
        Paragraph(
            f"Periodo: {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}"
            f" &nbsp; | &nbsp; Generado: "
            f"{timezone.localtime():%d/%m/%Y %H:%M}",
            subtitulo,
        ),
        Spacer(1, 12),
        Paragraph("1. RESUMEN GENERAL", encabezado),
    ]

    # RESUMEN
    resumen = [
        ["Indicador", "Resultado"],
        ["Ventas confirmadas", str(datos["cantidad_ventas"])],
        ["Total vendido", f"Bs {datos['total_ventas']:,.2f}"],
        ["Costos de productos", f"Bs {datos['total_costos']:,.2f}"],
        ["Utilidad estimada", f"Bs {datos['utilidad']:,.2f}"],
        ["Ingresos válidos de caja", f"Bs {datos['total_ingresos']:,.2f}"],
    ]

    contenido.append(
        _tabla_pdf(resumen, [12 * cm, 8 * cm], vino)
    )

    # PRODUCTOS
    contenido.append(
        Paragraph("2. PRODUCTOS MÁS VENDIDOS", encabezado)
    )

    filas = [[
        "Código", "Producto", "Unidades",
        "Total vendido", "Costo", "Utilidad estimada",
    ]]

    for p in datos["productos_mas_vendidos"]:
        filas.append([
            _texto(p["producto__codigo"]),
            Paragraph(_texto(p["producto__nombre"]), normal),
            str(p["cantidad"]),
            f"Bs {p['total']:,.2f}",
            f"Bs {p['costo']:,.2f}",
            f"Bs {p['utilidad']:,.2f}",
        ])

    if len(filas) == 1:
        filas.append([
            "-", "Sin registros", "0",
            "Bs 0.00", "Bs 0.00", "Bs 0.00",
        ])

    contenido.append(
        _tabla_pdf(
            filas,
            [3 * cm, 7 * cm, 2 * cm, 3 * cm, 3 * cm, 3.5 * cm],
            vino,
        )
    )

    # CATEGORÍAS
    contenido.append(
        Paragraph("3. VENTAS POR CATEGORÍA", encabezado)
    )

    filas = [[
        "Categoría", "Unidades", "Total vendido",
        "Costo", "Utilidad estimada",
    ]]

    for p in datos["ventas_por_categoria"]:
        filas.append([
            Paragraph(_texto(p["categoria_nombre"]), normal),
            str(p["cantidad"]),
            f"Bs {p['total']:,.2f}",
            f"Bs {p['costo']:,.2f}",
            f"Bs {p['utilidad']:,.2f}",
        ])

    if len(filas) == 1:
        filas.append([
            "Sin registros", "0", "Bs 0.00",
            "Bs 0.00", "Bs 0.00",
        ])

    contenido.append(
        _tabla_pdf(
            filas,
            [7 * cm, 2.5 * cm, 4 * cm, 3.5 * cm, 4.5 * cm],
            vino,
        )
    )

    # MARCAS
    contenido.append(
        Paragraph("4. VENTAS POR MARCA", encabezado)
    )

    filas = [["Marca", "Unidades", "Total vendido"]]

    for p in datos["ventas_por_marca"]:
        filas.append([
            Paragraph(_texto(p["marca_nombre"]), normal),
            str(p["cantidad"]),
            f"Bs {p['total']:,.2f}",
        ])

    if len(filas) == 1:
        filas.append(["Sin registros", "0", "Bs 0.00"])

    contenido.append(
        _tabla_pdf(filas, [9 * cm, 4 * cm, 5 * cm], vino)
    )

    # MÉTODOS DE PAGO
    contenido.append(
        Paragraph("5. INGRESOS POR MÉTODO DE PAGO", encabezado)
    )

    filas = [["Método de pago", "Operaciones", "Total"]]

    for p in datos["metodos_pago"]:
        filas.append([
            p["metodo_pago_nombre"],
            str(p["cantidad"]),
            f"Bs {p['total']:,.2f}",
        ])

    if len(filas) == 1:
        filas.append(["Sin registros", "0", "Bs 0.00"])

    contenido.append(
        _tabla_pdf(filas, [8 * cm, 4 * cm, 5 * cm], vino)
    )

    # VENTAS POR DÍA
    contenido.append(
        Paragraph("6. VENTAS POR DÍA", encabezado)
    )

    filas = [["Fecha", "Ventas", "Total vendido"]]

    for p in datos["ventas_por_dia"]:
        filas.append([
            p["fecha__date"].strftime("%d/%m/%Y"),
            str(p["cantidad"]),
            f"Bs {p['total']:,.2f}",
        ])

    if len(filas) == 1:
        filas.append(["Sin registros", "0", "Bs 0.00"])

    contenido.append(
        _tabla_pdf(filas, [6 * cm, 4 * cm, 6 * cm], vino)
    )

    # VENTAS POR USUARIO
    contenido.append(
        Paragraph("7. VENTAS POR USUARIO RESPONSABLE", encabezado)
    )

    filas = [["Usuario", "Ventas registradas", "Total vendido"]]

    for p in datos["ventas_por_usuario"]:
        filas.append([
            Paragraph(_texto(p["usuario_nombre"]), normal),
            str(p["cantidad"]),
            f"Bs {p['total']:,.2f}",
        ])

    if len(filas) == 1:
        filas.append(["Sin registros", "0", "Bs 0.00"])

    contenido.append(
        _tabla_pdf(filas, [8 * cm, 4 * cm, 5 * cm], vino)
    )

    # INGRESOS DE CAJA POR USUARIO
    contenido.append(
        Paragraph("8. INGRESOS DE CAJA POR USUARIO", encabezado)
    )

    filas = [["Usuario", "Operaciones de caja", "Total recibido"]]

    for p in datos["ingresos_por_usuario"]:
        filas.append([
            Paragraph(_texto(p["usuario_nombre"]), normal),
            str(p["operaciones"]),
            f"Bs {p['total']:,.2f}",
        ])

    if len(filas) == 1:
        filas.append(["Sin registros", "0", "Bs 0.00"])

    contenido.append(
        _tabla_pdf(filas, [8 * cm, 4 * cm, 5 * cm], vino)
    )

    # CLIENTES CON MAYOR VOLUMEN DE COMPRAS
    contenido.append(
        Paragraph("9. CLIENTES CON MAYOR VOLUMEN DE COMPRAS", encabezado)
    )

    filas = [[
        "Cliente", "Teléfono", "Compras", "Total comprado",
    ]]

    for cliente in datos["clientes_top"]:
        filas.append([
            Paragraph(_texto(cliente["cliente__nombre"]), normal),
            _texto(cliente["cliente__telefono"] or "—"),
            str(cliente["cantidad_compras"]),
            f"Bs {cliente['total_comprado']:,.2f}",
        ])

    if len(filas) == 1:
        filas.append(["Sin clientes registrados", "—", "0", "Bs 0.00"])

    contenido.append(
        _tabla_pdf(
            filas,
            [7 * cm, 4 * cm, 2.5 * cm, 4 * cm],
            vino,
        )
    )

    # PRODUCTOS AGOTADOS Y CON STOCK BAJO
    contenido.append(
        Paragraph("10. ALERTAS DE INVENTARIO", encabezado)
    )

    filas = [[
        "Código", "Producto", "Stock", "Stock mínimo", "Estado",
    ]]

    for producto in datos["productos_agotados"]:
        filas.append([
            _texto(producto.codigo),
            Paragraph(_texto(producto.nombre), normal),
            str(producto.stock),
            str(producto.stock_minimo),
            "AGOTADO",
        ])

    for producto in datos["productos_stock_bajo"]:
        filas.append([
            _texto(producto.codigo),
            Paragraph(_texto(producto.nombre), normal),
            str(producto.stock),
            str(producto.stock_minimo),
            "STOCK BAJO",
        ])

    if len(filas) == 1:
        filas.append(["—", "Sin alertas de inventario", "—", "—", "Correcto"])

    contenido.append(
        _tabla_pdf(
            filas,
            [3 * cm, 8 * cm, 2 * cm, 3 * cm, 3 * cm],
            vino,
        )
    )

    contenido.append(Spacer(1, 14))

    contenido.append(
        Paragraph(
            "Nota: la utilidad mostrada es una estimación basada en el costo guardado "
            "en el costo guardado en cada detalle de venta. "
            "No representa necesariamente la utilidad neta "
            "contable del negocio.",
            subtitulo,
        )
    )

    documento.build(contenido)

    pdf = buffer.getvalue()
    buffer.close()

    respuesta = HttpResponse(
        pdf,
        content_type="application/pdf",
    )

    respuesta["Content-Disposition"] = (
        f'attachment; filename="reporte_licoreria_homero_'
        f'{fecha_inicio}_{fecha_fin}.pdf"'
    )

    return respuesta


# =========================================================
# FUNCIONES PARA EXCEL
# =========================================================

def _preparar_hoja(
    hoja,
    titulo,
    encabezados,
    desde,
    hasta,
    vino,
    blanco,
    borde,
):
    hoja.sheet_view.showGridLines = False

    columnas = max(len(encabezados), 1)

    hoja.merge_cells(
        start_row=1,
        start_column=1,
        end_row=1,
        end_column=columnas,
    )

    celda = hoja.cell(row=1, column=1, value=titulo)
    celda.font = Font(
        name="Arial",
        size=15,
        bold=True,
        color=vino,
    )
    celda.alignment = Alignment(horizontal="center")

    hoja.merge_cells(
        start_row=2,
        start_column=1,
        end_row=2,
        end_column=columnas,
    )

    celda = hoja.cell(
        row=2,
        column=1,
        value=f"Periodo: {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}",
    )

    celda.font = Font(italic=True, color="666666")
    celda.alignment = Alignment(horizontal="center")

    for columna, texto in enumerate(encabezados, start=1):
        celda = hoja.cell(row=4, column=columna, value=texto)

        celda.font = Font(bold=True, color=blanco)
        celda.fill = PatternFill("solid", fgColor=vino)

        celda.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )

        celda.border = Border(
            left=borde,
            right=borde,
            top=borde,
            bottom=borde,
        )

    hoja.freeze_panes = "A5"


def _llenar_hoja(
    hoja,
    filas,
    encabezados,
    formato_moneda,
    borde,
    gris,
):
    for numero_fila, fila in enumerate(filas, start=5):

        for numero_columna, valor in enumerate(fila, start=1):

            celda = hoja.cell(
                row=numero_fila,
                column=numero_columna,
                value=valor,
            )

            celda.border = Border(
                left=borde,
                right=borde,
                top=borde,
                bottom=borde,
            )

            celda.alignment = Alignment(vertical="center")

            if numero_fila % 2 == 1:
                celda.fill = PatternFill(
                    "solid",
                    fgColor=gris,
                )

            if isinstance(valor, Decimal):
                celda.number_format = formato_moneda

    ultima = max(4, 4 + len(filas))

    if filas:
        hoja.auto_filter.ref = (
            f"A4:{get_column_letter(len(encabezados))}{ultima}"
        )

    for columna in range(1, len(encabezados) + 1):

        valores = [
            len(
                str(
                    hoja.cell(row=f, column=columna).value or ""
                )
            )
            for f in range(4, ultima + 1)
        ]

        ancho = min(
            max(max(valores or [12]) + 3, 14),
            42,
        )

        hoja.column_dimensions[
            get_column_letter(columna)
        ].width = ancho


# =========================================================
# EXPORTAR EXCEL
# =========================================================

@login_required
@administrador_o_encargado
def exportar_excel(request):
    desde, hasta, fecha_inicio, fecha_fin = obtener_filtros(request)

    datos = obtener_datos_reportes(desde, hasta)

    libro = Workbook()
    libro.remove(libro.active)

    vino = "701E32"
    blanco = "FFFFFF"
    gris = "F8F5F6"

    borde = Side(
        style="thin",
        color="DDDDDD",
    )

    formato_moneda = '"Bs " #,##0.00'

    hojas = [

        (
            "Resumen",
            "RESUMEN GENERAL",
            ["Indicador", "Resultado"],
            [
                ["Ventas confirmadas", datos["cantidad_ventas"]],
                ["Total vendido", datos["total_ventas"]],
                ["Costos de productos", datos["total_costos"]],
                ["Utilidad estimada", datos["utilidad"]],
                ["Ingresos válidos de caja", datos["total_ingresos"]],
            ],
        ),

        (
            "Productos",
            "PRODUCTOS MÁS VENDIDOS",
            [
                "Código", "Producto", "Unidades",
                "Total vendido", "Costo", "Utilidad estimada",
            ],
            [
                [
                    p["producto__codigo"],
                    p["producto__nombre"],
                    p["cantidad"],
                    p["total"],
                    p["costo"],
                    p["utilidad"],
                ]
                for p in datos["productos_mas_vendidos"]
            ],
        ),

        (
            "Categorías",
            "VENTAS POR CATEGORÍA",
            [
                "Categoría", "Unidades", "Total vendido",
                "Costo", "Utilidad estimada",
            ],
            [
                [
                    p["categoria_nombre"],
                    p["cantidad"],
                    p["total"],
                    p["costo"],
                    p["utilidad"],
                ]
                for p in datos["ventas_por_categoria"]
            ],
        ),

        (
            "Marcas",
            "VENTAS POR MARCA",
            ["Marca", "Unidades", "Total vendido"],
            [
                [
                    p["marca_nombre"],
                    p["cantidad"],
                    p["total"],
                ]
                for p in datos["ventas_por_marca"]
            ],
        ),

        (
            "Métodos de pago",
            "INGRESOS POR MÉTODO DE PAGO",
            ["Método de pago", "Operaciones", "Total"],
            [
                [
                    p["metodo_pago_nombre"],
                    p["cantidad"],
                    p["total"] or CERO,
                ]
                for p in datos["metodos_pago"]
            ],
        ),

        (
            "Ventas por día",
            "VENTAS POR DÍA",
            ["Fecha", "Ventas", "Total vendido"],
            [
                [
                    p["fecha__date"],
                    p["cantidad"],
                    p["total"] or CERO,
                ]
                for p in datos["ventas_por_dia"]
            ],
        ),

        (
            "Usuarios ventas",
            "VENTAS POR USUARIO RESPONSABLE",
            ["Usuario", "Ventas registradas", "Total vendido"],
            [
                [
                    p["usuario_nombre"],
                    p["cantidad"],
                    p["total"] or CERO,
                ]
                for p in datos["ventas_por_usuario"]
            ],
        ),

        (
            "Usuarios caja",
            "INGRESOS DE CAJA POR USUARIO",
            ["Usuario", "Operaciones de caja", "Total recibido"],
            [
                [
                    p["usuario_nombre"],
                    p["operaciones"],
                    p["total"] or CERO,
                ]
                for p in datos["ingresos_por_usuario"]
            ],
        ),

        (
            "Clientes top",
            "CLIENTES CON MAYOR VOLUMEN DE COMPRAS",
            ["Cliente", "Teléfono", "Cantidad de compras", "Total comprado"],
            [
                [
                    p["cliente__nombre"],
                    p["cliente__telefono"] or "",
                    p["cantidad_compras"],
                    p["total_comprado"],
                ]
                for p in datos["clientes_top"]
            ],
        ),

        (
            "Stock bajo",
            "PRODUCTOS AGOTADOS Y CON STOCK BAJO",
            ["Código", "Producto", "Categoría", "Stock actual", "Stock mínimo", "Estado"],
            (
                [
                    [
                        p.codigo,
                        p.nombre,
                        p.categoria.nombre if p.categoria else "Sin categoría",
                        p.stock,
                        p.stock_minimo,
                        "AGOTADO",
                    ]
                    for p in datos["productos_agotados"]
                ]
                +
                [
                    [
                        p.codigo,
                        p.nombre,
                        p.categoria.nombre if p.categoria else "Sin categoría",
                        p.stock,
                        p.stock_minimo,
                        "STOCK BAJO",
                    ]
                    for p in datos["productos_stock_bajo"]
                ]
            ),
        ),
    ]

    for nombre, titulo, encabezados, filas in hojas:

        hoja = libro.create_sheet(nombre)

        _preparar_hoja(
            hoja,
            titulo,
            encabezados,
            desde,
            hasta,
            vino,
            blanco,
            borde,
        )

        if not filas:
            filas = [
                ["Sin registros"]
                + [0] * (len(encabezados) - 1)
            ]

        _llenar_hoja(
            hoja,
            filas,
            encabezados,
            formato_moneda,
            borde,
            gris,
        )

        if nombre == "Ventas por día":
            for fila in range(5, 5 + len(filas)):
                hoja.cell(
                    row=fila,
                    column=1,
                ).number_format = "dd/mm/yyyy"

    buffer = BytesIO()

    libro.save(buffer)
    buffer.seek(0)

    respuesta = HttpResponse(
        buffer.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )

    respuesta["Content-Disposition"] = (
        f'attachment; filename="reporte_licoreria_homero_'
        f'{fecha_inicio}_{fecha_fin}.xlsx"'
    )

    buffer.close()

    return respuesta