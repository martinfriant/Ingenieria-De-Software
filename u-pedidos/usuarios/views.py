from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.db.models import DecimalField, ExpressionWrapper, F
from django.db.models.functions import Lower
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView
from datetime import datetime

from django.utils import timezone
from django.utils.http import urlencode

from pedidos.franjas import horarios_de_franja
from pedidos.models import DetallePedido, Pedido

from .forms import PerfilVendedorForm, RegistroForm
from .mixins import CompradorRequiredMixin, VendedorRequiredMixin


class RegistroView(CreateView):
    """Crea la cuenta e inicia sesión en la página inicial correspondiente al rol."""

    form_class = RegistroForm
    template_name = "usuarios/registro.html"
    success_url = reverse_lazy("usuarios:dashboard")

    def get_success_url(self):
        """Lleva a vendedores a crear su puesto y a compradores al catálogo."""
        if self.object.rol == "vendedor":
            return reverse_lazy("usuarios:completar_perfil_vendedor")
        if self.object.rol == "comprador":
            return reverse_lazy("productos:catalogo")
        return super().get_success_url()

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "Cuenta creada. Te damos la bienvenida a U-Pedidos.")
        return response


class InicioSesionView(LoginView):
    """Envía a cada rol a su página inicial después de iniciar sesión."""

    def get_success_url(self):
        if not self.request.user.is_authenticated:
            return super().get_success_url()

        if self.request.user.rol == "comprador":
            return reverse_lazy("productos:catalogo")

        if self.request.user.rol == "vendedor":
            return reverse_lazy("usuarios:dashboard")

        return super().get_success_url()


@login_required
def dashboard_dispatch(request):
    """Redirige a cada persona a su panel según el rol."""
    user = request.user
    if user.rol == "vendedor":
        if hasattr(user, "vendedor"):
            return redirect("usuarios:panel_vendedor")
        return redirect("usuarios:completar_perfil_vendedor")
    if user.rol == "comprador":
        return redirect("usuarios:panel_comprador")
    logout(request)
    messages.error(
        request,
        "Tu cuenta no tiene rol asignado. Contacta al administrador.",
    )
    return redirect("usuarios:login")


class PanelVendedorView(LoginRequiredMixin, VendedorRequiredMixin, TemplateView):
    """Página de inicio de quien vende, con la tabla de pedidos entrantes."""

    template_name = "usuarios/panel_vendedor.html"
    columnas_ordenables = {
        "id": F("pedido__id"),
        "producto": Lower("producto__nombre"),
        "comprador": Lower("pedido__comprador__username"),
        "cantidad": F("cantidad"),
        "monto": F("monto_orden"),
        "fecha": F("pedido__fecha_creacion"),
        "retiro": F("pedido__retiro_inicio"),
        "estado": Lower("pedido__estado"),
        "confirmacion_vendedor": F("vendedor_entregado"),
        "confirmacion_comprador": F("pedido__comprador_recibido"),
    }
    columnas_tabla = [
        {"clave": "id", "etiqueta": "ID", "aria": ""},
        {"clave": "producto", "etiqueta": "Producto", "aria": ""},
        {"clave": "comprador", "etiqueta": "Compr.", "aria": "Ordenar por comprador"},
        {"clave": "cantidad", "etiqueta": "Cant.", "aria": "Ordenar por cantidad"},
        {"clave": "monto", "etiqueta": "Monto", "aria": ""},
        {"clave": "fecha", "etiqueta": "Fecha/Hora", "aria": ""},
        {"clave": "retiro", "etiqueta": "Retiro", "aria": ""},
        {"clave": "estado", "etiqueta": "Estado", "aria": ""},
        {"clave": "confirmacion_vendedor", "etiqueta": "Entrega", "aria": "Ordenar por confirmación de entrega"},
        {"clave": "confirmacion_comprador", "etiqueta": "Recibió", "aria": "Ordenar por recepción del comprador"},
    ]

    def leer_filtros(self):
        """Lee los filtros de la URL; ignora los valores que no sean válidos."""
        filtros = {}
        try:
            filtros["fecha"] = datetime.strptime(self.request.GET.get("fecha", ""), "%Y-%m-%d").date()
        except ValueError:
            pass
        franjas = {inicio.strftime("%H:%M") for inicio, _ in horarios_de_franja()}
        franja = self.request.GET.get("franja", "")
        if franja in franjas:
            filtros["franja"] = franja
        estado = self.request.GET.get("estado", "")
        if estado in dict(Pedido.ESTADOS):
            filtros["estado"] = estado
        return filtros

    def get_context_data(self, **kwargs):
        """Agrega los pedidos del puesto, filtrados y ordenados según la URL."""
        context = super().get_context_data(**kwargs)
        columna = self.request.GET.get("orden", "retiro")
        if columna not in self.columnas_ordenables:
            columna = "retiro"
        direccion = self.request.GET.get("direccion", "asc")
        if direccion not in {"asc", "desc"}:
            direccion = "asc"

        expresion_orden = self.columnas_ordenables[columna]
        orden_primario = (
            expresion_orden.asc(nulls_last=True)
            if direccion == "asc"
            else expresion_orden.desc(nulls_last=True)
        )

        filtros = self.leer_filtros()
        detalles = DetallePedido.objects.filter(producto__vendedor__usuario=self.request.user)
        if "fecha" in filtros:
            detalles = detalles.filter(pedido__retiro_inicio__date=filtros["fecha"])
        if "franja" in filtros:
            hora = datetime.strptime(filtros["franja"], "%H:%M").time()
            detalles = detalles.filter(pedido__retiro_inicio__time=hora)
        if "estado" in filtros:
            detalles = detalles.filter(pedido__estado=filtros["estado"])

        context["pedidos_entrantes"] = (
            detalles.select_related("pedido__comprador", "producto")
            .annotate(
                monto_orden=ExpressionWrapper(
                    F("producto__precio") * F("cantidad"),
                    output_field=DecimalField(max_digits=20, decimal_places=2),
                )
            )
            .order_by(orden_primario, "pedido__id", "pk")
        )
        filtros_url = {
            clave: (valor.isoformat() if clave == "fecha" else valor)
            for clave, valor in filtros.items()
        }
        context["orden_actual"] = columna
        context["direccion_orden"] = direccion
        context["columnas"] = self.columnas_tabla
        context["fecha_actual"] = filtros_url.get("fecha", "")
        context["franja_actual"] = filtros_url.get("franja", "")
        context["estado_actual"] = filtros_url.get("estado", "")
        context["filtros_query"] = urlencode(filtros_url)
        context["hay_filtros"] = bool(filtros)
        context["hoy"] = timezone.localdate().isoformat()
        context["franjas_filtro"] = [
            (inicio.strftime("%H:%M"), f"{inicio:%H:%M}–{fin:%H:%M}")
            for inicio, fin in horarios_de_franja()
        ]
        context["estados_filtro"] = Pedido.ESTADOS
        return context


class PanelCompradorView(LoginRequiredMixin, CompradorRequiredMixin, TemplateView):
    """Página de inicio de quien compra."""

    template_name = "usuarios/panel_comprador.html"


class CompletarPerfilVendedorView(LoginRequiredMixin, VendedorRequiredMixin, CreateView):
    """Pide nombre y ubicación del puesto a quien vende y aún no tiene perfil."""

    form_class = PerfilVendedorForm
    template_name = "usuarios/completar_perfil_vendedor.html"
    success_url = reverse_lazy("usuarios:panel_vendedor")

    def dispatch(self, request, *args, **kwargs):
        # Si el perfil ya existe, no se vuelve a pedir.
        if request.user.is_authenticated and hasattr(request.user, "vendedor"):
            return redirect("usuarios:panel_vendedor")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.usuario = self.request.user
        return super().form_valid(form)
