from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import TestCase, override_settings
from django.urls import reverse

from pedidos.models import DetallePedido, Pedido
from productos.models import Producto, Vendedor
from usuarios.models import Usuario

AHORA = datetime(2026, 10, 9, 12, 0, tzinfo=ZoneInfo("America/Santiago"))


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PedidosCompradorBase(TestCase):
    """Datos comunes para probar el historial y las confirmaciones del comprador."""

    def setUp(self):
        reloj = mock.patch("django.utils.timezone.now", return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)

        self.comprador = Usuario.objects.create_user(
            username="comprador_rodrigo",
            password="password123",
            rol="comprador",
        )
        self.otro_comprador = Usuario.objects.create_user(
            username="otro_comprador",
            password="password123",
            rol="comprador",
        )
        self.comprador_sin_pedidos = Usuario.objects.create_user(
            username="comprador_sin_pedidos",
            password="password123",
            rol="comprador",
        )
        self.vendedor_user = Usuario.objects.create_user(
            username="vendedor_rodrigo_test",
            password="password123",
            rol="vendedor",
        )
        self.vendedor = Vendedor.objects.create(
            usuario=self.vendedor_user,
            nombre="Puesto Central",
            ubicacion="Patio Central",
        )
        self.producto = Producto.objects.create(
            vendedor=self.vendedor,
            nombre="Sandwich de prueba",
            descripcion="Producto para las pruebas del comprador",
            precio=3000,
            stock=8,
            disponible=True,
        )

        self.pedido_reciente = Pedido.objects.create(
            comprador=self.comprador,
            fecha_creacion=AHORA,
            estado="pendiente",
            retiro_inicio=AHORA.replace(hour=13, minute=30),
        )
        self.detalle_reciente = DetallePedido.objects.create(
            pedido=self.pedido_reciente,
            producto=self.producto,
            cantidad=2,
        )
        self.pedido_antiguo = Pedido.objects.create(
            comprador=self.comprador,
            fecha_creacion=AHORA - timedelta(hours=1),
            estado="en_preparacion",
            retiro_inicio=AHORA.replace(hour=12, minute=30),
        )
        DetallePedido.objects.create(
            pedido=self.pedido_antiguo,
            producto=self.producto,
            cantidad=1,
        )
        self.pedido_ajeno = Pedido.objects.create(
            comprador=self.otro_comprador,
            fecha_creacion=AHORA + timedelta(minutes=1),
            estado="pendiente",
            retiro_inicio=AHORA.replace(hour=14, minute=30),
        )
        DetallePedido.objects.create(
            pedido=self.pedido_ajeno,
            producto=self.producto,
            cantidad=1,
        )


class MisPedidosCompradorTests(PedidosCompradorBase):
    def setUp(self):
        super().setUp()
        self.client.login(username="comprador_rodrigo", password="password123")

    def test_historial_muestra_pedidos_propios_recientes(self):
        response = self.client.get(reverse("pedidos:mis_pedidos"))

        self.assertEqual(response.status_code, 200)
        pedidos = list(response.context["pedidos"])
        self.assertEqual(
            [pedido.pk for pedido in pedidos],
            [self.pedido_reciente.pk, self.pedido_antiguo.pk],
        )
        self.assertNotContains(response, f"Pedido #{self.pedido_ajeno.pk}")
        self.assertContains(response, "Sandwich de prueba")
        self.assertContains(response, "13:30–13:50")
        self.assertContains(response, "Pendiente")
        self.assertContains(response, "Antes de confirmar:")

    def test_historial_vacio(self):
        self.client.logout()
        self.client.login(username="comprador_sin_pedidos", password="password123")

        response = self.client.get(reverse("pedidos:mis_pedidos"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Aún no tienes pedidos.")

    def test_detalle_muestra_resumen_del_pedido(self):
        response = self.client.get(
            reverse("pedidos:detalle", kwargs={"pk": self.pedido_reciente.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"Detalles del pedido #{self.pedido_reciente.pk}")
        self.assertContains(response, "Sandwich de prueba")
        self.assertContains(response, "Vendedor: Puesto Central")
        self.assertContains(response, "Cantidad: 2")
        self.assertContains(response, "Total del pedido: $6.000")
        self.assertContains(response, "13:30–13:50")
        self.assertContains(
            response,
            "Podrás confirmar la recepción cuando el pedido esté listo para retirar.",
        )

    def test_detalle_de_otro_comprador_denegado(self):
        response = self.client.get(
            reverse("pedidos:detalle", kwargs={"pk": self.pedido_ajeno.pk})
        )

        self.assertEqual(response.status_code, 404)

class ConfirmarRecepcionCompradorTests(PedidosCompradorBase):
    def setUp(self):
        super().setUp()
        self.client.login(username="comprador_rodrigo", password="password123")
        self.confirmar_url = reverse(
            "pedidos:confirmar_recepcion_comprador",
            kwargs={"pk": self.pedido_reciente.pk},
        )
        self.confirmar_entrega_vendedor_url = reverse(
            "pedidos:confirmar_entrega_vendedor",
            kwargs={"pk": self.pedido_reciente.pk, "detalle_pk": self.detalle_reciente.pk},
        )

    def preparar_pedido(self):
        """Avanza el pedido por los estados requeridos antes de confirmar la entrega."""
        self.client.logout()
        self.client.login(username="vendedor_rodrigo_test", password="password123")
        url_estado = reverse("pedidos:avanzar_estado", kwargs={"pk": self.pedido_reciente.pk})
        self.client.post(url_estado, {"estado": "en_preparacion"})
        self.client.post(url_estado, {"estado": "listo"})
        self.pedido_reciente.refresh_from_db()
        self.assertEqual(self.pedido_reciente.estado, "listo")

    def iniciar_como_comprador(self):
        self.client.logout()
        self.client.login(username="comprador_rodrigo", password="password123")

    def test_comprador_confirma_primero(self):
        self.preparar_pedido()
        self.iniciar_como_comprador()

        response = self.client.post(self.confirmar_url, follow=True)

        self.pedido_reciente.refresh_from_db()
        self.assertTrue(self.pedido_reciente.comprador_recibido)
        self.assertEqual(self.pedido_reciente.estado, "listo")
        self.assertContains(
            response,
            "Recepción registrada. El pedido se confirmará cuando el vendedor confirme la entrega.",
        )

    def test_comprador_confirma_despues_del_vendedor(self):
        self.preparar_pedido()
        self.client.logout()
        self.client.login(username="vendedor_rodrigo_test", password="password123")

        respuesta_vendedor = self.client.post(self.confirmar_entrega_vendedor_url, follow=True)

        self.detalle_reciente.refresh_from_db()
        self.pedido_reciente.refresh_from_db()
        self.assertTrue(self.detalle_reciente.vendedor_entregado)
        self.assertFalse(self.pedido_reciente.comprador_recibido)
        self.assertEqual(self.pedido_reciente.estado, "listo")
        self.assertContains(
            respuesta_vendedor,
            "Entrega registrada. El pedido se confirmará cuando el comprador confirme la recepción.",
        )

        self.iniciar_como_comprador()
        response = self.client.post(self.confirmar_url, follow=True)

        self.detalle_reciente.refresh_from_db()
        self.pedido_reciente.refresh_from_db()
        self.assertTrue(self.detalle_reciente.vendedor_entregado)
        self.assertTrue(self.pedido_reciente.comprador_recibido)
        self.assertEqual(self.pedido_reciente.estado, "entregado")
        self.assertContains(
            response,
            "Entrega confirmada por ambas partes. El pedido quedó entregado.",
        )

    def test_comprador_confirma_antes_del_vendedor(self):
        self.preparar_pedido()
        self.iniciar_como_comprador()

        response_comprador = self.client.post(self.confirmar_url, follow=True)

        self.pedido_reciente.refresh_from_db()
        self.assertTrue(self.pedido_reciente.comprador_recibido)
        self.assertEqual(self.pedido_reciente.estado, "listo")
        self.assertContains(
            response_comprador,
            "Recepción registrada. El pedido se confirmará cuando el vendedor confirme la entrega.",
        )

        self.client.logout()
        self.client.login(username="vendedor_rodrigo_test", password="password123")
        response_vendedor = self.client.post(self.confirmar_entrega_vendedor_url, follow=True)

        self.detalle_reciente.refresh_from_db()
        self.pedido_reciente.refresh_from_db()
        self.assertTrue(self.detalle_reciente.vendedor_entregado)
        self.assertTrue(self.pedido_reciente.comprador_recibido)
        self.assertEqual(self.pedido_reciente.estado, "entregado")
        self.assertContains(
            response_vendedor,
            "Entrega confirmada por ambas partes. El pedido quedó entregado.",
        )

    def test_otro_comprador_no_confirma(self):
        self.client.logout()
        self.client.login(username="otro_comprador", password="password123")
        url_ajena = reverse(
            "pedidos:confirmar_recepcion_comprador",
            kwargs={"pk": self.pedido_reciente.pk},
        )

        response = self.client.post(url_ajena)

        self.assertEqual(response.status_code, 404)
        self.pedido_reciente.refresh_from_db()
        self.assertFalse(self.pedido_reciente.comprador_recibido)

    def test_confirmacion_repetida_no_cambia_el_pedido(self):
        self.preparar_pedido()
        self.iniciar_como_comprador()
        self.client.post(self.confirmar_url)

        response = self.client.post(self.confirmar_url, follow=True)

        self.pedido_reciente.refresh_from_db()
        self.assertTrue(self.pedido_reciente.comprador_recibido)
        self.assertEqual(self.pedido_reciente.estado, "listo")
        self.assertContains(response, "Ya habías confirmado la recepción de este pedido.")
