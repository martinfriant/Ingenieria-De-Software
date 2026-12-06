from django.conf import settings
from django.db import models
from django.utils import timezone

from productos.models import Producto

from .franjas import DURACION_FRANJA


class Pedido(models.Model):
    """Pedido de una persona compradora; avanza por los estados de ESTADOS"""

    ESTADOS = [
        ("pendiente", "Pendiente"),
        ("en_preparacion", "En preparación"),
        ("listo", "Listo para retirar"),
        ("entregado", "Entregado"),
    ]
    
    TRANSICIONES_VENDEDOR = {
        "pendiente": "en_preparacion",
        "en_preparacion": "listo",
    }
    
    comprador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pedidos", null=True, blank=True)
    fecha_creacion = models.DateTimeField(default=timezone.now)
    estado = models.CharField(max_length=20, choices=ESTADOS, default="pendiente")
    retiro_inicio = models.DateTimeField("inicio de la franja de retiro", null=True, blank=True)
    comprador_recibido = models.BooleanField(default=False)

    @property
    def retiro_fin(self):
        """Fin de la franja de retiro (20 minutos después del inicio)"""
        if self.retiro_inicio is None:
            return None
        return self.retiro_inicio + DURACION_FRANJA

    def total(self):
        return sum(item.subtotal() for item in self.items.all())
    
    def es_de_vendedor(self, usuario):
        """True si todos los productos del pedido son de ese vendedor (un pedido = un vendedor)."""
        items = self.items.all()
        return items.exists() and not items.exclude(producto__vendedor__usuario=usuario).exists()

    def actualizar_estado_entrega(self):
        """Confirma el pedido cuando el comprador y todos los vendedores verifican la entrega."""
        if (
            self.comprador_recibido
            and self.items.exists()
            and not self.items.filter(vendedor_entregado=False).exists()
        ):
            if self.estado != "entregado":
                self.estado = "entregado"
                self.save(update_fields=["estado"])
            return True
        return False

    def __str__(self):
        return f"Pedido #{self.id}"


class DetallePedido(models.Model):
    """Línea de un pedido: un producto y la cantidad pedida"""

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(default=1)
    vendedor_entregado = models.BooleanField(default=False)

    def subtotal(self):
        return self.producto.precio * self.cantidad
