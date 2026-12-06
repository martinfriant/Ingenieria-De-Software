from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, ListView

from django.http import Http404
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from productos.models import Producto
from usuarios.mixins import CompradorRequiredMixin, VendedorRequiredMixin
from .forms import CrearPedidoForm
from .models import DetallePedido, Pedido


class MisPedidosView(LoginRequiredMixin, CompradorRequiredMixin, ListView):
    """Muestra a cada comprador sus pedidos recientes y el estado actual"""

    model = Pedido
    template_name = "pedidos/mis_pedidos.html"
    context_object_name = "pedidos"

    def get_queryset(self):
        return (
            Pedido.objects.filter(comprador=self.request.user)
            .prefetch_related("items__producto")
            .order_by("-fecha_creacion", "-pk")
        )


class DetallePedidoView(LoginRequiredMixin, CompradorRequiredMixin, DetailView):
    """Muestra a cada comprador el detalle de uno de sus propios pedidos."""

    model = Pedido
    template_name = "pedidos/detalle_pedido.html"
    context_object_name = "pedido"

    def get_queryset(self):
        return (
            Pedido.objects.filter(comprador=self.request.user)
            .prefetch_related("items__producto__vendedor")
        )

class ConfirmarEntregaVendedorView(LoginRequiredMixin, VendedorRequiredMixin, View):
    """Permite que cada vendedor confirme la entrega de sus productos del pedido."""

    def post(self, request, pk, detalle_pk):
        with transaction.atomic():
            pedido = get_object_or_404(Pedido.objects.select_for_update(), pk=pk)
            detalle = get_object_or_404(
                DetallePedido.objects.filter(
                    pedido=pedido,
                    producto__vendedor__usuario=request.user,
                ),
                pk=detalle_pk,
            )

            if detalle.vendedor_entregado:
                messages.info(request, "Ya habías confirmado la entrega de este producto.")
            elif pedido.estado != "listo":
                messages.error(
                    request,
                    "Solo puedes confirmar la entrega cuando el pedido está listo para retirar.",
                )
            else:
                detalle.vendedor_entregado = True
                detalle.save(update_fields=["vendedor_entregado"])
                if pedido.actualizar_estado_entrega():
                    messages.success(
                        request,
                        "Entrega confirmada por ambas partes. El pedido quedó entregado.",
                    )
                else:
                    messages.success(
                        request,
                        "Entrega registrada. El pedido se confirmará cuando el comprador confirme la recepción.",
                    )

        return redirect("usuarios:panel_vendedor")
    

class ConfirmarRecepcionCompradorView(LoginRequiredMixin, CompradorRequiredMixin, View):
    """Permite que la persona compradora confirme que recibió su pedido."""

    def post(self, request, pk):
        with transaction.atomic():
            pedido = get_object_or_404(
                Pedido.objects.select_for_update(),
                pk=pk,
                comprador=request.user,
            )

            if pedido.comprador_recibido:
                messages.info(request, "Ya habías confirmado la recepción de este pedido.")
            elif pedido.estado != "listo":
                messages.error(
                    request,
                    "Podrás confirmar la recepción cuando el pedido esté listo para retirar.",
                )
            else:
                pedido.comprador_recibido = True
                pedido.save(update_fields=["comprador_recibido"])
                if pedido.actualizar_estado_entrega():
                    messages.success(
                        request,
                        "Entrega confirmada por ambas partes. El pedido quedó entregado.",
                    )
                else:
                    messages.success(
                        request,
                        "Recepción registrada. El pedido se confirmará cuando el vendedor confirme la entrega.",
                    )

        return redirect("pedidos:mis_pedidos")


class CrearPedidoView(LoginRequiredMixin, CompradorRequiredMixin, View):
    """Crea un pedido para un producto seleccionado por un comprador desde el catálogo"""

    def post(self, request, *args, **kwargs):
        producto_id = request.POST.get("producto_id")
        producto = get_object_or_404(Producto, pk=producto_id)
        datos_formulario = request.POST.copy()
        datos_formulario.setdefault("cantidad", "1")
        formulario = CrearPedidoForm(datos_formulario, producto=producto)
        if not formulario.is_valid():
            for errores in formulario.errors.values():
                for error in errores:
                    messages.error(request, error)
            return redirect("productos:catalogo")

        cantidad = formulario.cleaned_data["cantidad"]
        with transaction.atomic():
            pedido = Pedido.objects.create(
                comprador=request.user,
                estado="pendiente",
                retiro_inicio=formulario.cleaned_data["retiro_inicio"],
            )
            DetallePedido.objects.create(
                pedido=pedido,
                producto=producto,
                cantidad=cantidad,
            )
            producto.stock -= cantidad
            if producto.stock == 0:
                producto.disponible = False
            producto.save()

        ubicacion_retiro = (
            producto.vendedor.ubicacion.strip()
            if producto.vendedor.ubicacion
            else "Puesto del vendedor"
        )
        total_pedido = int(pedido.total())
        horario_retiro = f"{pedido.retiro_inicio:%H:%M}–{pedido.retiro_fin:%H:%M}"

        request.session["reserva_confirmada"] = {
            "pedido_id": pedido.id,
            "producto": producto.nombre,
            "cantidad": cantidad,
            "total": total_pedido,
            "vendedor": producto.vendedor.nombre,
            "ubicacion": ubicacion_retiro,
            "horario": horario_retiro,
        }

        messages.success(
            request,
            f"¡Reserva #{pedido.id} confirmada con éxito! Punto de retiro: {ubicacion_retiro}."
            f" Horario de retiro: {horario_retiro}.",
        )
        return redirect("productos:catalogo")
    
class AvanzarEstadoPedidoView(LoginRequiredMixin, VendedorRequiredMixin, View):
    """Permite que el vendedor pase su pedido a preparación y luego a listo para retirar."""

    def post(self, request, pk):
        with transaction.atomic():
            pedido = get_object_or_404(Pedido.objects.select_for_update(), pk=pk)
            if not pedido.es_de_vendedor(request.user):
                raise Http404("Pedido no encontrado")

            nuevo_estado = request.POST.get("estado", "")
            if Pedido.TRANSICIONES_VENDEDOR.get(pedido.estado) != nuevo_estado:
                messages.error(
                    request,
                    f"El pedido #{pedido.pk} está «{pedido.get_estado_display()}» "
                    "y no se puede pasar a ese estado.",
                )
            else:
                pedido.estado = nuevo_estado
                pedido.save(update_fields=["estado"])
                messages.success(
                    request,
                    f"El pedido #{pedido.pk} ahora está «{pedido.get_estado_display()}».",
                )

        destino = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(
            destino, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            destino = reverse("usuarios:panel_vendedor")
        return redirect(destino)
    
class DetallePedidoVendedorView(LoginRequiredMixin, VendedorRequiredMixin, DetailView):
    """Detalle de un pedido para quien vende: sus productos, total y punto de retiro."""

    model = Pedido
    template_name = "pedidos/detalle_pedido_vendedor.html"
    context_object_name = "pedido"

    def get_queryset(self):
        return (
            Pedido.objects.filter(items__producto__vendedor__usuario=self.request.user)
            .distinct()
            .select_related("comprador")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        items = list(
            self.object.items.filter(
                producto__vendedor__usuario=self.request.user
            ).select_related("producto")
        )
        context["items"] = items
        context["total_vendedor"] = sum(item.subtotal() for item in items)
        context["vendedor"] = self.request.user.vendedor
        return context
    
    
