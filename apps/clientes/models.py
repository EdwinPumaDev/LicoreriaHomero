
from django.db import models
from django.core.validators import RegexValidator


class Cliente(models.Model):

    nombre = models.CharField(
        max_length=150,
        verbose_name="Nombre completo",
    )

    telefono = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="Teléfono",
    )

    ci_nit = models.CharField(
        max_length=30,
        blank=True,
        unique=True,
        null=True,
        verbose_name="CI / NIT",
    )

    direccion = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Dirección",
    )

    activo = models.BooleanField(
        default=True,
        verbose_name="Cliente activo",
    )

    creado_en = models.DateTimeField(
        auto_now_add=True,
    )

    actualizado_en = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        db_table = "clientes"
        ordering = ["nombre"]
        verbose_name = "Cliente"
        verbose_name_plural = "Clientes"

    def __str__(self):
        return self.nombre
