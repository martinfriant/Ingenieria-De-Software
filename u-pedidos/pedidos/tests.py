from datetime import date, datetime, time, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from pedidos.franjas import franjas_del_dia, franjas_disponibles
from pedidos.models import DetallePedido, Pedido
from productos.models import Producto, Vendedor
from usuarios.models import Usuario
from django.utils import timezone

AHORA = datetime(2026, 10, 9, 12, 0, tzinfo=ZoneInfo("America/Santiago"))
RETIRO = "13:30"


class CrearPedidoViewTests(TestCase):
    def setUp(self):
        reloj = mock.patch("django.utils.timezone.now", return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)

        # Crear vendedor y producto
        self.vendedor_user = Usuario.objects.create_user(
            username="vendedor_test",
            password="password123",
            rol="vendedor",
        )
        self.vendedor = Vendedor.objects.create(
            usuario=self.vendedor_user,
            nombre="Puesto Test",
            ubicacion="Patio Central",
        )
        self.producto = Producto.objects.create(
            vendedor=self.vendedor,
            nombre="Sandwich Ave Palta",
            descripcion="Sandwich fresco",
            precio=3000,
            stock=10,
            disponible=True,
        )

        # Crear comprador
        self.comprador = Usuario.objects.create_user(
            username="comprador_test",
            password="password123",
            rol="comprador",
        )
        self.crear_url = reverse("pedidos:crear_pedido")

    def test_comprador_puede_crear_pedido_exitosamente(self):
        self.client.login(username="comprador_test", password="password123")
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "3", "retiro": RETIRO},
        )

        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 1)
        pedido = Pedido.objects.first()
        self.assertEqual(pedido.comprador, self.comprador)
        self.assertEqual(pedido.estado, "pendiente")

        self.assertEqual(DetallePedido.objects.count(), 1)
        detalle = DetallePedido.objects.first()
        self.assertEqual(detalle.pedido, pedido)
        self.assertEqual(detalle.producto, self.producto)
        self.assertEqual(detalle.cantidad, 3)
        self.assertEqual(pedido.total(), 9000)

        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 7)
        self.assertTrue(self.producto.disponible)

    def test_crear_pedido_muestra_resumen_y_punto_de_retiro(self):
        self.client.login(username="comprador_test", password="password123")
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "2", "retiro": RETIRO},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "confirmada con éxito")
        self.assertContains(response, "Punto de retiro:")
        self.assertContains(response, "Patio Central")
        self.assertContains(response, "Puesto Test")
        self.assertContains(response, "2x Sandwich Ave Palta")
        self.assertContains(response, "$6.000")

    def test_crear_pedido_agota_stock_marca_no_disponible(self):
        self.client.login(username="comprador_test", password="password123")
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "10", "retiro": RETIRO},
        )

        self.assertRedirects(response, reverse("productos:catalogo"))
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 0)
        self.assertFalse(self.producto.disponible)

    def test_no_permite_pedir_mas_que_el_stock_disponible(self):
        self.client.login(username="comprador_test", password="password123")
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "11", "retiro": RETIRO},
        )

        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 0)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)

        mensajes = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("No hay suficiente stock" in m for m in mensajes))

    def test_no_permite_pedir_producto_no_disponible(self):
        self.producto.disponible = False
        self.producto.save()

        self.client.login(username="comprador_test", password="password123")
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": RETIRO},
        )

        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 0)

        mensajes = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("no se encuentra disponible" in m for m in mensajes))

    def test_cantidad_invalida_no_crea_pedido(self):
        self.client.login(username="comprador_test", password="password123")
        for cantidad_invalida in ["0", "-2", "abc", ""]:
            response = self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": cantidad_invalida, "retiro": RETIRO},
            )
            self.assertRedirects(response, reverse("productos:catalogo"))
            self.assertEqual(Pedido.objects.count(), 0)

    def test_vendedor_no_puede_crear_pedido(self):
        self.client.login(username="vendedor_test", password="password123")
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": RETIRO},
        )

        self.assertRedirects(response, reverse("usuarios:dashboard"), target_status_code=302)
        self.assertEqual(Pedido.objects.count(), 0)

    def test_usuario_anonimo_es_redirigido_a_login(self):
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": RETIRO},
        )

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("usuarios:login"), response.url)
        self.assertEqual(Pedido.objects.count(), 0)

    def test_guarda_el_horario_de_retiro(self):
        self.client.login(username="comprador_test", password="password123")
        self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": "13:30"},
        )

        pedido = Pedido.objects.get()
        self.assertEqual(pedido.retiro_inicio, AHORA.replace(hour=13, minute=30))

    def test_rechaza_horario_pasado_o_inexistente(self):
        self.client.login(username="comprador_test", password="password123")
        for retiro in ["11:50", "13:35", ""]:
            self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": "1", "retiro": retiro},
            )

        self.assertEqual(Pedido.objects.count(), 0)

    def test_catalogo_ofrece_solo_franjas_que_no_han_comenzado(self):
        self.client.login(username="comprador_test", password="password123")
        response = self.client.get(reverse("productos:catalogo"))

        self.assertContains(response, '<option value="12:10">12:10–12:30</option>', html=True)
        self.assertNotContains(response, 'value="11:50"')


class FranjasTests(TestCase):
    def test_dia_habil_tiene_33_franjas_de_8_30_a_19_30(self):
        franjas = franjas_del_dia(date(2026, 10, 9))  # viernes

        self.assertEqual(len(franjas), 33)
        self.assertEqual(franjas[0][0].time(), time(8, 30))
        self.assertEqual(franjas[-1][1].time(), time(19, 30))

    def test_fin_de_semana_no_tiene_franjas(self):
        self.assertEqual(franjas_del_dia(date(2026, 10, 10)), [])  # sábado

    def test_a_mediodia_la_primera_disponible_es_12_10(self):
        franjas = franjas_disponibles(AHORA)

        self.assertEqual(franjas[0][0].time(), time(12, 10))
        
        
class EstadosYDetalleVendedorTests(TestCase):
    def setUp(self):
        self.vendedor_user = Usuario.objects.create_user(
            username="vendedor_a", password="password123", rol="vendedor"
        )
        self.vendedor = Vendedor.objects.create(
            usuario=self.vendedor_user, nombre="Puesto A", ubicacion="Patio Central"
        )
        self.otro_user = Usuario.objects.create_user(
            username="vendedor_b", password="password123", rol="vendedor"
        )
        Vendedor.objects.create(usuario=self.otro_user, nombre="Puesto B")
        self.comprador = Usuario.objects.create_user(
            username="comprador_x", password="password123", rol="comprador"
        )
        producto = Producto.objects.create(
            vendedor=self.vendedor, nombre="Empanada", precio=2500, stock=5
        )
        self.pedido = Pedido.objects.create(comprador=self.comprador)
        self.detalle = DetallePedido.objects.create(
            pedido=self.pedido, producto=producto, cantidad=2
        )
        self.url_avanzar = reverse("pedidos:avanzar_estado", args=[self.pedido.pk])

    def avanzar(self, estado):
        return self.client.post(self.url_avanzar, {"estado": estado})

    def test_vendedor_pasa_el_pedido_a_preparacion_y_luego_a_listo(self):
        self.client.login(username="vendedor_a", password="password123")
        self.avanzar("en_preparacion")
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, "en_preparacion")
        self.avanzar("listo")
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, "listo")

    def test_no_permite_saltarse_estados(self):
        self.client.login(username="vendedor_a", password="password123")
        self.avanzar("listo")
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, "pendiente")

    def test_otro_vendedor_no_puede_cambiar_el_estado(self):
        self.client.login(username="vendedor_b", password="password123")
        response = self.avanzar("en_preparacion")
        self.assertEqual(response.status_code, 404)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, "pendiente")

    def test_comprador_no_puede_cambiar_el_estado(self):
        self.client.login(username="comprador_x", password="password123")
        response = self.avanzar("en_preparacion")
        self.assertRedirects(response, reverse("usuarios:dashboard"), target_status_code=302)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, "pendiente")

    def test_confirmar_entrega_exige_pedido_listo(self):
        self.client.login(username="vendedor_a", password="password123")
        url = reverse("pedidos:confirmar_entrega_vendedor", args=[self.pedido.pk, self.detalle.pk])
        self.client.post(url)
        self.detalle.refresh_from_db()
        self.assertFalse(self.detalle.vendedor_entregado)

        self.pedido.estado = "listo"
        self.pedido.save()
        self.client.post(url)
        response = self.client.post(url)
        print("STATUS:", response.status_code)
        print("MENSAJES:", [m.message for m in get_messages(response.wsgi_request)])
        self.detalle.refresh_from_db()
        self.assertTrue(self.detalle.vendedor_entregado)

    def test_comprador_confirma_recepcion_solo_si_esta_listo(self):
        self.client.login(username="comprador_x", password="password123")
        url = reverse("pedidos:confirmar_recepcion_comprador", args=[self.pedido.pk])
        self.client.post(url)
        self.pedido.refresh_from_db()
        self.assertFalse(self.pedido.comprador_recibido)

        self.pedido.estado = "listo"
        self.pedido.save()
        self.client.post(url)
        response = self.client.post(url)
        print("STATUS:", response.status_code)
        print("MENSAJES:", [m.message for m in get_messages(response.wsgi_request)])
        self.pedido.refresh_from_db()
        self.assertTrue(self.pedido.comprador_recibido)

    def test_detalle_del_vendedor_muestra_productos_total_y_punto_de_retiro(self):
        self.client.login(username="vendedor_a", password="password123")
        response = self.client.get(reverse("pedidos:detalle_vendedor", args=[self.pedido.pk]))
        self.assertContains(response, "Empanada")
        self.assertContains(response, "Patio Central")
        self.assertContains(response, "$5.000")

    def test_otro_vendedor_no_ve_el_detalle(self):
        self.client.login(username="vendedor_b", password="password123")
        response = self.client.get(reverse("pedidos:detalle_vendedor", args=[self.pedido.pk]))
        self.assertEqual(response.status_code, 404)


class FiltrosPedidosEntrantesTests(TestCase):
    def setUp(self):
        vendedor_user = Usuario.objects.create_user(
            username="vendedor_f", password="password123", rol="vendedor"
        )
        vendedor = Vendedor.objects.create(usuario=vendedor_user, nombre="Puesto F")
        comprador = Usuario.objects.create_user(
            username="comprador_f", password="password123", rol="comprador"
        )
        producto = Producto.objects.create(
            vendedor=vendedor, nombre="Tarta", precio=2000, stock=50
        )

        def pedido(dia, hora, minuto, estado="pendiente"):
            retiro = timezone.make_aware(datetime(2026, 10, dia, hora, minuto))
            nuevo = Pedido.objects.create(comprador=comprador, retiro_inicio=retiro, estado=estado)
            DetallePedido.objects.create(pedido=nuevo, producto=producto, cantidad=1)
            return nuevo

        self.p1 = pedido(9, 13, 30)
        self.p2 = pedido(9, 14, 10, estado="listo")
        self.p3 = pedido(12, 13, 30)
        self.url = reverse("usuarios:panel_vendedor")
        self.client.login(username="vendedor_f", password="password123")

    def ids(self, **filtros):
        response = self.client.get(self.url, filtros)
        return [d.pedido_id for d in response.context["pedidos_entrantes"]]

    def test_sin_filtros_ordena_por_horario_de_retiro(self):
        self.assertEqual(self.ids(), [self.p1.pk, self.p2.pk, self.p3.pk])

    def test_filtra_por_fecha(self):
        self.assertEqual(self.ids(fecha="2026-10-09"), [self.p1.pk, self.p2.pk])

    def test_filtra_por_franja(self):
        self.assertEqual(self.ids(franja="13:30"), [self.p1.pk, self.p3.pk])

    def test_combina_fecha_y_franja(self):
        self.assertEqual(self.ids(fecha="2026-10-12", franja="13:30"), [self.p3.pk])

    def test_filtra_por_estado(self):
        self.assertEqual(self.ids(estado="listo"), [self.p2.pk])

    def test_ignora_filtros_invalidos(self):
        self.assertEqual(
            self.ids(fecha="hola", franja="99:99", estado="x"),
            [self.p1.pk, self.p2.pk, self.p3.pk],
        )
        
        
class OrdenamientoPanelVendedorTests(TestCase):
    def setUp(self):
        vendedor_user = Usuario.objects.create_user(
            username="vendedor_o", password="password123", rol="vendedor"
        )
        vendedor = Vendedor.objects.create(usuario=vendedor_user, nombre="Puesto O")
        comprador = Usuario.objects.create_user(
            username="comprador_o", password="password123", rol="comprador"
        )
        barato = Producto.objects.create(vendedor=vendedor, nombre="Té", precio=1000, stock=50)
        caro = Producto.objects.create(vendedor=vendedor, nombre="Asado", precio=5000, stock=50)

        # monto: d1 = 3000, d2 = 5000, d3 = 2000 | cantidad: d1 = 3, d2 = 1, d3 = 2
        self.d1 = self.crear_detalle(comprador, barato, 3)
        self.d2 = self.crear_detalle(comprador, caro, 1)
        self.d3 = self.crear_detalle(comprador, barato, 2)
        self.client.login(username="vendedor_o", password="password123")
        self.url = reverse("usuarios:panel_vendedor")

    def crear_detalle(self, comprador, producto, cantidad):
        pedido = Pedido.objects.create(comprador=comprador)
        return DetallePedido.objects.create(pedido=pedido, producto=producto, cantidad=cantidad)

    def pks(self, **params):
        response = self.client.get(self.url, params)
        return [d.pk for d in response.context["pedidos_entrantes"]]

    def test_ordena_por_monto_ascendente(self):
        self.assertEqual(
            self.pks(orden="monto", direccion="asc"),
            [self.d3.pk, self.d1.pk, self.d2.pk],
        )

    def test_ordena_por_monto_descendente(self):
        self.assertEqual(
            self.pks(orden="monto", direccion="desc"),
            [self.d2.pk, self.d1.pk, self.d3.pk],
        )

    def test_ordena_por_cantidad_ascendente(self):
        self.assertEqual(
            self.pks(orden="cantidad", direccion="asc"),
            [self.d2.pk, self.d3.pk, self.d1.pk],
        )

    def test_columna_invalida_usa_horario_de_retiro(self):
        self.assertEqual(
            self.pks(orden="inventada"),
            [self.d1.pk, self.d2.pk, self.d3.pk],
        )

    def test_direccion_invalida_usa_ascendente(self):
        self.assertEqual(
            self.pks(orden="monto", direccion="raro"),
            [self.d3.pk, self.d1.pk, self.d2.pk],
        )


class PruebasValidacionesReserva(TestCase):
    """
    Pruebas exhaustivas para la tarea:
    'Probar reservas con horarios inválidos, cantidades incorrectas y stock insuficiente.'
    """

    def setUp(self):
        self.reloj = mock.patch("django.utils.timezone.now", return_value=AHORA)
        self.reloj.start()
        self.addCleanup(self.reloj.stop)

        self.vendedor_user = Usuario.objects.create_user(
            username="vendedor_validacion",
            password="password123",
            rol="vendedor",
        )
        self.vendedor = Vendedor.objects.create(
            usuario=self.vendedor_user,
            nombre="Puesto Validacion",
            ubicacion="Patio Central",
        )
        self.producto = Producto.objects.create(
            vendedor=self.vendedor,
            nombre="Sandwich Ave Palta",
            descripcion="Sandwich fresco",
            precio=3000,
            stock=5,
            disponible=True,
        )
        self.comprador = Usuario.objects.create_user(
            username="comprador_validacion",
            password="password123",
            rol="comprador",
        )
        self.client.login(username="comprador_validacion", password="password123")
        self.crear_url = reverse("pedidos:crear_pedido")

    # --- Pruebas de Horarios Inválidos ---

    def test_rechaza_horario_en_el_pasado(self):
        """Un horario antes de la hora actual (12:00) debe ser rechazado."""
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": "11:50"},
        )
        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 0)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 5)

        mensajes = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("Ese horario de retiro ya no está disponible." in m for m in mensajes))

    def test_rechaza_horario_antes_de_apertura(self):
        """Un horario antes de las 08:30 debe ser rechazado."""
        for horario in ["08:00", "07:30", "00:00"]:
            response = self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": "1", "retiro": horario},
            )
            self.assertRedirects(response, reverse("productos:catalogo"))
            self.assertEqual(Pedido.objects.count(), 0)
            mensajes = [m.message for m in get_messages(response.wsgi_request)]
            self.assertTrue(any("Ese horario de retiro ya no está disponible." in m for m in mensajes))

    def test_rechaza_horario_despues_de_cierre(self):
        """Un horario posterior al fin de la jornada (19:30) debe ser rechazado."""
        for horario in ["19:40", "20:00", "23:00"]:
            response = self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": "1", "retiro": horario},
            )
            self.assertRedirects(response, reverse("productos:catalogo"))
            self.assertEqual(Pedido.objects.count(), 0)
            mensajes = [m.message for m in get_messages(response.wsgi_request)]
            self.assertTrue(any("Ese horario de retiro ya no está disponible." in m for m in mensajes))

    def test_rechaza_horario_que_no_coincide_con_inicio_de_franja(self):
        """Horarios que no inician en múltiplos de 20 min desde 08:30 deben rechazarse."""
        for horario in ["13:15", "13:35", "14:05"]:
            response = self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": "1", "retiro": horario},
            )
            self.assertRedirects(response, reverse("productos:catalogo"))
            self.assertEqual(Pedido.objects.count(), 0)
            mensajes = [m.message for m in get_messages(response.wsgi_request)]
            self.assertTrue(any("Ese horario de retiro ya no está disponible." in m for m in mensajes))

    def test_rechaza_horario_con_formato_invalido(self):
        """Formatos que no correspondan a %H:%M deben rechazarse con error de selección."""
        for formato in ["mediodia", "25:00", "13-30", "13:30:00"]:
            response = self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": "1", "retiro": formato},
            )
            self.assertRedirects(response, reverse("productos:catalogo"))
            self.assertEqual(Pedido.objects.count(), 0)
            mensajes = [m.message for m in get_messages(response.wsgi_request)]
            self.assertTrue(any("Elige un horario de retiro." in m for m in mensajes))

    def test_rechaza_horario_vacio_o_no_enviado(self):
        """Si no se envía horario o es vacío, la reserva no procede."""
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": ""},
        )
        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 0)
        mensajes = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("Elige un horario de retiro." in m for m in mensajes))

    def test_rechaza_reserva_en_fin_de_semana(self):
        """En fines de semana no hay franjas de retiro disponibles."""
        sabado = datetime(2026, 10, 10, 12, 0, tzinfo=ZoneInfo("America/Santiago"))
        with mock.patch("django.utils.timezone.now", return_value=sabado):
            response = self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": "1", "retiro": "13:30"},
            )
            self.assertRedirects(response, reverse("productos:catalogo"))
            self.assertEqual(Pedido.objects.count(), 0)
            mensajes = [m.message for m in get_messages(response.wsgi_request)]
            self.assertTrue(any("Ese horario de retiro ya no está disponible." in m for m in mensajes))

    # --- Pruebas de Cantidades Incorrectas ---

    def test_rechaza_cantidad_cero(self):
        """Una cantidad de 0 debe rechazarse y no descontar stock."""
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "0", "retiro": RETIRO},
        )
        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 0)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 5)
        mensajes = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("La cantidad solicitada debe ser un número entero mayor a 0." in m for m in mensajes))

    def test_rechaza_cantidad_negativa(self):
        """Cantidades negativas deben rechazarse."""
        for cant in ["-1", "-5"]:
            response = self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": cant, "retiro": RETIRO},
            )
            self.assertRedirects(response, reverse("productos:catalogo"))
            self.assertEqual(Pedido.objects.count(), 0)
            self.producto.refresh_from_db()
            self.assertEqual(self.producto.stock, 5)
            mensajes = [m.message for m in get_messages(response.wsgi_request)]
            self.assertTrue(any("La cantidad solicitada debe ser un número entero mayor a 0." in m for m in mensajes))

    def test_rechaza_cantidad_decimal(self):
        """Cantidades decimales/no enteras deben rechazarse."""
        for cant in ["1.5", "2,5"]:
            response = self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": cant, "retiro": RETIRO},
            )
            self.assertRedirects(response, reverse("productos:catalogo"))
            self.assertEqual(Pedido.objects.count(), 0)
            mensajes = [m.message for m in get_messages(response.wsgi_request)]
            self.assertTrue(any("La cantidad solicitada debe ser un número entero mayor a 0." in m for m in mensajes))

    def test_rechaza_cantidad_no_numerica(self):
        """Cantidades con texto o símbolos deben rechazarse."""
        for cant in ["dos", "abc", "@#$"]:
            response = self.client.post(
                self.crear_url,
                {"producto_id": self.producto.id, "cantidad": cant, "retiro": RETIRO},
            )
            self.assertRedirects(response, reverse("productos:catalogo"))
            self.assertEqual(Pedido.objects.count(), 0)
            mensajes = [m.message for m in get_messages(response.wsgi_request)]
            self.assertTrue(any("La cantidad solicitada debe ser un número entero mayor a 0." in m for m in mensajes))

    def test_rechaza_cantidad_vacia(self):
        """Si la cantidad se envía vacía explícitamente, debe rechazarse."""
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "", "retiro": RETIRO},
        )
        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 0)
        mensajes = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("La cantidad solicitada debe ser un número entero mayor a 0." in m for m in mensajes))

    # --- Pruebas de Stock Insuficiente y Disponibilidad ---

    def test_rechaza_reserva_cuando_cantidad_supera_stock(self):
        """Pedir más cantidad de la disponible debe rechazarse informando el stock actual."""
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "6", "retiro": RETIRO},
        )
        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 0)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 5)

        mensajes = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("No hay suficiente stock disponible de 'Sandwich Ave Palta' (Stock actual: 5)." in m for m in mensajes))

    def test_rechaza_reserva_cuando_producto_tiene_stock_cero(self):
        """Si el producto tiene stock 0, debe rechazarse como no disponible."""
        self.producto.stock = 0
        self.producto.save()

        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": RETIRO},
        )
        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 0)

        mensajes = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("'Sandwich Ave Palta' no se encuentra disponible actualmente." in m for m in mensajes))

    def test_rechaza_reserva_cuando_producto_no_esta_disponible(self):
        """Si disponible=False (aunque stock > 0), no permite hacer el pedido."""
        self.producto.disponible = False
        self.producto.save()

        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": RETIRO},
        )
        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 0)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 5)

        mensajes = [m.message for m in get_messages(response.wsgi_request)]
        self.assertTrue(any("'Sandwich Ave Palta' no se encuentra disponible actualmente." in m for m in mensajes))

    def test_reserva_exitosa_descuenta_stock_y_guarda_retiro(self):
        """Una reserva válida descuenta el stock exacto y guarda el inicio de retiro."""
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "2", "retiro": RETIRO},
        )
        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 1)
        pedido = Pedido.objects.first()
        self.assertEqual(pedido.retiro_inicio, AHORA.replace(hour=13, minute=30))
        self.assertEqual(pedido.retiro_fin, AHORA.replace(hour=13, minute=50))

        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 3)
        self.assertTrue(self.producto.disponible)

    def test_reserva_que_agota_stock_marca_no_disponible(self):
        """Si la reserva consume todo el stock restante, disponible pasa a False."""
        response = self.client.post(
            self.crear_url,
            {"producto_id": self.producto.id, "cantidad": "5", "retiro": RETIRO},
        )
        self.assertRedirects(response, reverse("productos:catalogo"))
        self.assertEqual(Pedido.objects.count(), 1)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 0)
        self.assertFalse(self.producto.disponible)


class FlujoCompletoPedidoTests(TestCase):
    """
    Pruebas para la tarea:
    'Probar el flujo completo: reservar, consultar, preparar, marcar listo y entregar.'
    """

    def setUp(self):
        self.reloj = mock.patch("django.utils.timezone.now", return_value=AHORA)
        self.reloj.start()
        self.addCleanup(self.reloj.stop)

        # Crear vendedor y puesto
        self.vendedor_user = Usuario.objects.create_user(
            username="vendedor_flujo",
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
            nombre="Sandwich Mechada",
            descripcion="Sandwich mechada en marraqueta",
            precio=4500,
            stock=10,
            disponible=True,
        )

        # Crear comprador
        self.comprador_user = Usuario.objects.create_user(
            username="comprador_flujo",
            password="password123",
            rol="comprador",
        )

    def test_flujo_completo_pedido_desde_reserva_hasta_entrega(self):
        """
        Cubre el ciclo de vida completo:
        1. Reservar (comprador elige producto, cantidad y franja de retiro).
        2. Consultar (comprador y vendedor verifican estado, montos y horarios).
        3. Preparar (vendedor avanza a 'en_preparacion', entrega bloqueada).
        4. Marcar listo (vendedor avanza a 'listo', habilita confirmación).
        5. Entregar (vendedor y comprador confirman; pedido pasa a 'entregado').
        """
        # =====================================================================
        # PASO 1: Reservar (Comprador)
        # =====================================================================
        self.client.login(username="comprador_flujo", password="password123")
        res_reserva = self.client.post(
            reverse("pedidos:crear_pedido"),
            {"producto_id": self.producto.id, "cantidad": "2", "retiro": "13:30"},
            follow=True,
        )
        self.assertEqual(res_reserva.status_code, 200)
        self.assertContains(res_reserva, "confirmada con éxito")
        self.assertContains(res_reserva, "Patio Central")

        # Verificar BD
        self.assertEqual(Pedido.objects.count(), 1)
        pedido = Pedido.objects.first()
        self.assertEqual(pedido.comprador, self.comprador_user)
        self.assertEqual(pedido.estado, "pendiente")
        self.assertEqual(pedido.retiro_inicio, AHORA.replace(hour=13, minute=30))
        self.assertEqual(pedido.retiro_fin, AHORA.replace(hour=13, minute=50))
        self.assertFalse(pedido.comprador_recibido)

        detalle = pedido.items.first()
        self.assertIsNotNone(detalle)
        self.assertEqual(detalle.producto, self.producto)
        self.assertEqual(detalle.cantidad, 2)
        self.assertEqual(detalle.subtotal(), 9000)
        self.assertFalse(detalle.vendedor_entregado)

        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 8)
        self.assertTrue(self.producto.disponible)

        # =====================================================================
        # PASO 2: Consultar (Comprador y Vendedor)
        # =====================================================================
        # Consulta del comprador: Mis Pedidos
        res_mis_pedidos = self.client.get(reverse("pedidos:mis_pedidos"))
        self.assertEqual(res_mis_pedidos.status_code, 200)
        self.assertContains(res_mis_pedidos, f"Pedido #{pedido.pk}")
        self.assertContains(res_mis_pedidos, "Pendiente")
        self.assertContains(res_mis_pedidos, "Sandwich Mechada")
        self.assertContains(res_mis_pedidos, "13:30–13:50")

        # Consulta del comprador: Detalle del pedido
        res_detalle_comprador = self.client.get(
            reverse("pedidos:detalle", kwargs={"pk": pedido.pk})
        )
        self.assertEqual(res_detalle_comprador.status_code, 200)
        self.assertContains(res_detalle_comprador, f"Detalles del pedido #{pedido.pk}")
        self.assertContains(res_detalle_comprador, "Total del pedido: $9.000")
        self.assertContains(res_detalle_comprador, "Puesto Central")

        # Consulta del vendedor: Panel de ventas y Detalle Vendedor
        self.client.logout()
        self.client.login(username="vendedor_flujo", password="password123")

        res_panel_vendedor = self.client.get(reverse("usuarios:panel_vendedor"))
        self.assertEqual(res_panel_vendedor.status_code, 200)
        self.assertContains(res_panel_vendedor, f"#{pedido.pk}")
        self.assertContains(res_panel_vendedor, "comprador_flujo")
        self.assertContains(res_panel_vendedor, "Sandwich Mechada")
        self.assertContains(res_panel_vendedor, "$9.000")
        self.assertContains(res_panel_vendedor, "Pendiente")

        res_detalle_vendedor = self.client.get(
            reverse("pedidos:detalle_vendedor", kwargs={"pk": pedido.pk})
        )
        self.assertEqual(res_detalle_vendedor.status_code, 200)
        self.assertContains(res_detalle_vendedor, f"Pedido #{pedido.pk}")
        self.assertContains(res_detalle_vendedor, "$9.000")
        self.assertContains(res_detalle_vendedor, "Patio Central")

        # =====================================================================
        # PASO 3: Preparar (Vendedor pasa a 'en_preparacion')
        # =====================================================================
        res_preparar = self.client.post(
            reverse("pedidos:avanzar_estado", kwargs={"pk": pedido.pk}),
            {"estado": "en_preparacion"},
            follow=True,
        )
        self.assertEqual(res_preparar.status_code, 200)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, "en_preparacion")
        self.assertContains(res_preparar, "ahora está «En preparación»")

        # En estado en_preparacion, verificar que la entrega NO se puede confirmar aún
        res_confirmar_temprano = self.client.post(
            reverse(
                "pedidos:confirmar_entrega_vendedor",
                kwargs={"pk": pedido.pk, "detalle_pk": detalle.pk},
            ),
            follow=True,
        )
        self.assertContains(
            res_confirmar_temprano,
            "Solo puedes confirmar la entrega cuando el pedido está listo para retirar.",
        )
        detalle.refresh_from_db()
        self.assertFalse(detalle.vendedor_entregado)

        # =====================================================================
        # PASO 4: Marcar listo (Vendedor pasa a 'listo')
        # =====================================================================
        res_listo = self.client.post(
            reverse("pedidos:avanzar_estado", kwargs={"pk": pedido.pk}),
            {"estado": "listo"},
            follow=True,
        )
        self.assertEqual(res_listo.status_code, 200)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, "listo")
        self.assertContains(res_listo, "ahora está «Listo para retirar»")

        # =====================================================================
        # PASO 5: Entregar (Vendedor confirma entrega, Comprador confirma recepción)
        # =====================================================================
        # 5.1 Vendedor confirma entrega
        res_entrega_vendedor = self.client.post(
            reverse(
                "pedidos:confirmar_entrega_vendedor",
                kwargs={"pk": pedido.pk, "detalle_pk": detalle.pk},
            ),
            follow=True,
        )
        detalle.refresh_from_db()
        pedido.refresh_from_db()
        self.assertTrue(detalle.vendedor_entregado)
        self.assertFalse(pedido.comprador_recibido)
        self.assertEqual(pedido.estado, "listo")
        self.assertContains(
            res_entrega_vendedor,
            "Entrega registrada. El pedido se confirmará cuando el comprador confirme la recepción.",
        )

        # 5.2 Comprador confirma recepción
        self.client.logout()
        self.client.login(username="comprador_flujo", password="password123")

        res_recepcion_comprador = self.client.post(
            reverse("pedidos:confirmar_recepcion_comprador", kwargs={"pk": pedido.pk}),
            follow=True,
        )
        pedido.refresh_from_db()
        self.assertTrue(pedido.comprador_recibido)
        self.assertEqual(pedido.estado, "entregado")
        self.assertContains(
            res_recepcion_comprador,
            "Entrega confirmada por ambas partes. El pedido quedó entregado.",
        )

        # Verificación final: Historial del comprador y panel del vendedor
        res_final_comprador = self.client.get(reverse("pedidos:mis_pedidos"))
        self.assertContains(res_final_comprador, "Entregado")
        self.assertContains(res_final_comprador, "Entrega confirmada por el vendedor y por ti.")

        self.client.logout()
        self.client.login(username="vendedor_flujo", password="password123")
        res_final_vendedor = self.client.get(reverse("usuarios:panel_vendedor"))
        self.assertContains(res_final_vendedor, "Entregado")

    def test_flujo_comprador_confirma_recepcion_antes_que_vendedor(self):
        """
        Valida que el flujo también se complete correctamente cuando el comprador
        confirma la recepción antes que el vendedor registre la entrega.
        """
        # Reservar
        self.client.login(username="comprador_flujo", password="password123")
        self.client.post(
            reverse("pedidos:crear_pedido"),
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": "13:30"},
        )
        pedido = Pedido.objects.first()
        detalle = pedido.items.first()

        # Vendedor prepara y marca listo
        self.client.logout()
        self.client.login(username="vendedor_flujo", password="password123")
        self.client.post(
            reverse("pedidos:avanzar_estado", kwargs={"pk": pedido.pk}),
            {"estado": "en_preparacion"},
        )
        self.client.post(
            reverse("pedidos:avanzar_estado", kwargs={"pk": pedido.pk}),
            {"estado": "listo"},
        )
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, "listo")

        # Comprador confirma recepción primero
        self.client.logout()
        self.client.login(username="comprador_flujo", password="password123")
        res_comp = self.client.post(
            reverse("pedidos:confirmar_recepcion_comprador", kwargs={"pk": pedido.pk}),
            follow=True,
        )
        pedido.refresh_from_db()
        self.assertTrue(pedido.comprador_recibido)
        self.assertEqual(pedido.estado, "listo")
        self.assertContains(
            res_comp,
            "Recepción registrada. El pedido se confirmará cuando el vendedor confirme la entrega.",
        )

        # Vendedor confirma entrega después
        self.client.logout()
        self.client.login(username="vendedor_flujo", password="password123")
        res_vend = self.client.post(
            reverse(
                "pedidos:confirmar_entrega_vendedor",
                kwargs={"pk": pedido.pk, "detalle_pk": detalle.pk},
            ),
            follow=True,
        )
        pedido.refresh_from_db()
        self.assertTrue(pedido.items.first().vendedor_entregado)
        self.assertEqual(pedido.estado, "entregado")
        self.assertContains(
            res_vend,
            "Entrega confirmada por ambas partes. El pedido quedó entregado.",
        )

    def test_no_permite_saltar_estados_invalidos_en_el_flujo(self):
        """
        Verifica que no se puedan saltar etapas del flujo (ej. pendiente a listo directamente).
        """
        self.client.login(username="comprador_flujo", password="password123")
        self.client.post(
            reverse("pedidos:crear_pedido"),
            {"producto_id": self.producto.id, "cantidad": "1", "retiro": "13:30"},
        )
        pedido = Pedido.objects.first()

        self.client.logout()
        self.client.login(username="vendedor_flujo", password="password123")

        # Intento de saltar de 'pendiente' directamente a 'listo'
        res_salto = self.client.post(
            reverse("pedidos:avanzar_estado", kwargs={"pk": pedido.pk}),
            {"estado": "listo"},
            follow=True,
        )
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, "pendiente")
        self.assertContains(res_salto, "no se puede pasar a ese estado")

