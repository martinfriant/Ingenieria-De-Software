"""
Tests de la consulta de pedidos propios del comprador.
el comprador puede consultar sus propios pedidos (listado y detalle);
el comprador NO puede acceder a pedidos de otros compradores.
"""

from django.test import TestCase
from django.urls import reverse

from pedidos.models import DetallePedido, Pedido
from productos.models import Producto, Vendedor
from usuarios.models import Usuario


class ConsultaPedidosCompradorTests(TestCase):
    def setUp(self):
        vendedor_user = Usuario.objects.create_user(
            username="vendedor_consulta", password="password123", rol="vendedor",
        )
        vendedor = Vendedor.objects.create(
            usuario=vendedor_user, nombre="Puesto", ubicacion="Patio",
        )
        producto = Producto.objects.create(
            vendedor=vendedor, nombre="Empanada", precio=2500, stock=10, disponible=True,
        )

        self.c1 = Usuario.objects.create_user(
            username="c1_consulta", password="password123", rol="comprador",
        )
        self.c2 = Usuario.objects.create_user(
            username="c2_consulta", password="password123", rol="comprador",
        )

        self.pedido_c1 = Pedido.objects.create(comprador=self.c1, estado="pendiente")
        DetallePedido.objects.create(pedido=self.pedido_c1, producto=producto, cantidad=1)

        self.pedido_c2 = Pedido.objects.create(comprador=self.c2, estado="pendiente")
        DetallePedido.objects.create(pedido=self.pedido_c2, producto=producto, cantidad=2)

    def test_listado_muestra_solo_pedidos_del_usuario_autenticado(self):
        """Núcleo de la consulta: el listado está scopeado por `comprador=user`."""
        self.client.login(username="c1_consulta", password="password123")

        response = self.client.get(reverse("pedidos:mis_pedidos"))

        pedidos = list(response.context["pedidos"])
        self.assertIn(self.pedido_c1, pedidos)
        self.assertNotIn(self.pedido_c2, pedidos)

    def test_detalle_de_pedido_propio_responde_200(self):
        """Happy path: el comprador puede ver el detalle de su pedido."""
        self.client.login(username="c1_consulta", password="password123")

        response = self.client.get(
            reverse("pedidos:detalle", kwargs={"pk": self.pedido_c1.pk}),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["pedido"], self.pedido_c1)

    def test_detalle_de_pedido_ajeno_devuelve_404(self):
        """Núcleo de la restricción: aunque C1 conozca el pk de un pedido de C2,
        no puede abrirlo."""
        self.client.login(username="c1_consulta", password="password123")

        response = self.client.get(
            reverse("pedidos:detalle", kwargs={"pk": self.pedido_c2.pk}),
        )

        self.assertEqual(response.status_code, 404)

    def test_misma_respuesta_404_para_pedido_ajeno_y_pk_inexistente(self):
        """Refuerza la restricción: el 404 por pedido ajeno es indistinguible
        del 404 por pk inexistente, cerrando la posibilidad de enumeración."""
        self.client.login(username="c1_consulta", password="password123")

        r_ajeno = self.client.get(
            reverse("pedidos:detalle", kwargs={"pk": self.pedido_c2.pk}),
        )
        r_inexistente = self.client.get(
            reverse("pedidos:detalle", kwargs={"pk": 999999}),
        )

        self.assertEqual(r_ajeno.status_code, r_inexistente.status_code)
