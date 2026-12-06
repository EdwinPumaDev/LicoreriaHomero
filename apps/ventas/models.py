
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.core.validators import MinValueValidator


class Venta(models.Model):

    class Estado(models.TextChoices):
        BORRADOR = "BORRADOR", "Borrador"
        CONFIRMADA = "CONFIRMADA", "Confirmada"
        ANULADA = "ANULADA", "Anulada"

    class MetodoPago(models.TextChoices):
        EFECTIVO = "EFECTIVO", "Efectivo"
        QR = "QR", "QR"
        TARJETA = "TARJETA", "Tarjeta"
        TRANSFERENCIA = "TRANSFERENCIA", "Transferencia"
        OTRO = "OTRO", "Otro"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ventas_registradas",
        verbose_name="Usuario responsable",
    )

    cliente = models.ForeignKey(
        "clientes.Cliente",
        on_delete=models.PROTECT,
        related_name="ventas",
        null=True,
        blank=True,
        verbose_name="Cliente",
    )

    numero = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="Número de venta",
    )

    fecha = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Fecha de venta",
    )

    metodo_pago = models.CharField(
        max_length=20,
        choices=MetodoPago.choices,
        default=MetodoPago.EFECTIVO,
        verbose_name="Método de pago",
    )

    estado = models.CharField(
        max_length=15,
        choices=Estado.choices,
        default=Estado.BORRADOR,
        verbose_name="Estado",
    )

    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name="Subtotal",
    )

    descuento = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name="Descuento",
    )

    total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name="Total",
    )

    observaciones = models.TextField(
        blank=True,
        verbose_name="Observaciones",
    )

    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ventas"
        ordering = ["-fecha"]
        verbose_name = "Venta"
        verbose_name_plural = "Ventas"

        constraints = [
            models.CheckConstraint(
                condition=Q(subtotal__gte=0),
                name="venta_subtotal_no_neg",
            ),
            models.CheckConstraint(
                condition=Q(descuento__gte=0),
                name="venta_descuento_no_neg",
            ),
            models.CheckConstraint(
                condition=Q(total__gte=0),
                name="venta_total_no_neg",
            ),
        ]

    def __str__(self):
        return f"Venta {self.numero}"


class DetalleVenta(models.Model):

    venta = models.ForeignKey(
        Venta,
        on_delete=models.PROTECT,
        related_name="detalles",
        verbose_name="Venta",
    )

    producto = models.ForeignKey(
        "productos.Producto",
        on_delete=models.PROTECT,
        related_name="detalles_venta",
        verbose_name="Producto",
    )

    cantidad = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name="Cantidad",
    )

    precio_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name="Precio unitario",
    )

    costo_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        default=0,
        verbose_name="Costo unitario al vender",
    )

    descuento = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name="Descuento",
    )

    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name="Subtotal",
    )

    class Meta:
        db_table = "detalles_venta"
        verbose_name = "Detalle de venta"
        verbose_name_plural = "Detalles de venta"

        constraints = [
            models.CheckConstraint(
                condition=Q(precio_unitario__gte=0),
                name="detventa_precio_no_neg",
            ),
            models.CheckConstraint(
                condition=Q(costo_unitario__gte=0),
                name="detventa_costo_no_neg",
            ),
            models.CheckConstraint(
                condition=Q(descuento__gte=0),
                name="detventa_desc_no_neg",
            ),
            models.CheckConstraint(
                condition=Q(subtotal__gte=0),
                name="detventa_subtotal_no_neg",
            ),
        ]

    def __str__(self):
        return f"{self.producto.nombre} - {self.cantidad} unidades"
