from datetime import datetime

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .franjas import es_franja_disponible


class CrearPedidoForm(forms.Form):
    """Valida los datos de una reserva que no pertenecen a un único modelo."""

    cantidad = forms.IntegerField(
        min_value=1,
        error_messages={
            "invalid": "La cantidad solicitada debe ser un número entero mayor a 0.",
            "min_value": "La cantidad solicitada debe ser un número entero mayor a 0.",
            "required": "La cantidad solicitada debe ser un número entero mayor a 0.",
        },
    )
    retiro = forms.TimeField(
        input_formats=["%H:%M"],
        error_messages={
            "invalid": "Elige un horario de retiro.",
            "required": "Elige un horario de retiro.",
        },
    )

    def __init__(self, *args, producto, **kwargs):
        self.producto = producto
        super().__init__(*args, **kwargs)

    def clean(self):
        datos = super().clean()
        cantidad = datos.get("cantidad")
        hora_retiro = datos.get("retiro")

        if not self.producto.disponible or self.producto.stock <= 0:
            self.add_error(
                None,
                ValidationError(
                    f"'{self.producto.nombre}' no se encuentra disponible actualmente."
                ),
            )
        elif cantidad is not None and cantidad > self.producto.stock:
            self.add_error(
                "cantidad",
                ValidationError(
                    f"No hay suficiente stock disponible de '{self.producto.nombre}' "
                    f"(Stock actual: {self.producto.stock})."
                ),
            )

        if hora_retiro is not None:
            retiro_inicio = timezone.make_aware(
                datetime.combine(timezone.localdate(), hora_retiro)
            )
            if not es_franja_disponible(retiro_inicio):
                self.add_error(
                    "retiro",
                    ValidationError("Ese horario de retiro ya no está disponible."),
                )
            else:
                datos["retiro_inicio"] = retiro_inicio

        return datos
