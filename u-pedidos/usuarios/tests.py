from django.test import TestCase
from django.urls import reverse

from pedidos.models import DetallePedido, Pedido
from productos.models import Producto, Vendedor
from usuarios.models import Usuario


class PedidosEntrantesTests(TestCase):
    def setUp(self):
        vendedor_user = Usuario.objects.create_user(
            username="vendedor_test",
            password="password123",
            rol="vendedor",
        )
        vendedor = Vendedor.objects.create(usuario=vendedor_user, nombre="Puesto Test")
        self.producto = Producto.objects.create(
            vendedor=vendedor,
            nombre="Sandwich Ave Palta",
            precio=3000,
            stock=10,
        )
        self.comprador = Usuario.objects.create_user(
            username="comprador_test",
            password="password123",
            rol="comprador",
        )
        self.client.login(username="vendedor_test", password="password123")

    def test_sin_pedidos_muestra_mensaje(self):
        response = self.client.get(reverse("usuarios:panel_vendedor"))

        self.assertContains(response, "Aún no tienes pedidos.")

    def test_muestra_solo_los_pedidos_de_sus_productos(self):
        pedido = Pedido.objects.create(comprador=self.comprador)
        DetallePedido.objects.create(pedido=pedido, producto=self.producto, cantidad=2)

        otro_puesto = Vendedor.objects.create(nombre="Otro Puesto")
        empanada = Producto.objects.create(vendedor=otro_puesto, nombre="Empanada", precio=2000)
        otro_pedido = Pedido.objects.create(comprador=self.comprador)
        DetallePedido.objects.create(pedido=otro_pedido, producto=empanada, cantidad=1)

        response = self.client.get(reverse("usuarios:panel_vendedor"))

        self.assertContains(response, f'<td data-label="ID del pedido">#{pedido.id}</td>', html=True)
        self.assertContains(response, '<td data-label="Producto">Sandwich Ave Palta</td>', html=True)
        self.assertContains(response, '<td data-label="Comprador">comprador_test</td>', html=True)
        self.assertContains(response, '<td data-label="Monto">$6.000</td>', html=True)
        self.assertNotContains(response, "Empanada")
