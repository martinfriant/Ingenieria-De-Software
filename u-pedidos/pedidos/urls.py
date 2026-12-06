from django.urls import path

from . import views

app_name = "pedidos"

urlpatterns = [
    path("mis-pedidos/", views.MisPedidosView.as_view(), name="mis_pedidos"),
    path("crear/", views.CrearPedidoView.as_view(), name="crear_pedido"),
    path("<int:pk>/", views.DetallePedidoView.as_view(), name="detalle"),
    path(
        "<int:pk>/detalles/<int:detalle_pk>/confirmar-entrega/",
        views.ConfirmarEntregaVendedorView.as_view(),
        name="confirmar_entrega_vendedor",
    ),
    path(
        "<int:pk>/confirmar-recepcion/",
        views.ConfirmarRecepcionCompradorView.as_view(),
        name="confirmar_recepcion_comprador",
    ),
    path("<int:pk>/avanzar-estado/", views.AvanzarEstadoPedidoView.as_view(), name="avanzar_estado"),
    path("<int:pk>/vendedor/", views.DetallePedidoVendedorView.as_view(), name="detalle_vendedor"),
]
