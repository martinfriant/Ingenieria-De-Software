from django.test import TestCase
from django.urls import reverse

from productos.models import Categoria, Producto, Vendedor
from usuarios.models import Usuario


class FiltrosCatalogoTests(TestCase):
    def setUp(self):
        self.puesto_a = Vendedor.objects.create(nombre="Puesto A")
        self.puesto_b = Vendedor.objects.create(nombre="Puesto B")
        self.vegano = Categoria.objects.create(nombre="Vegano")
        self.carne = Categoria.objects.create(nombre="Con carne")

        self.ensalada = Producto.objects.create(vendedor=self.puesto_a, nombre="Ensalada", precio=2000, stock=5)
        self.ensalada.categorias.add(self.vegano)
        self.pollo = Producto.objects.create(vendedor=self.puesto_a, nombre="Pollo", precio=4000, stock=5)
        self.pollo.categorias.add(self.carne)
        self.tarta = Producto.objects.create(vendedor=self.puesto_b, nombre="Tarta", precio=1500, stock=5)
        self.tarta.categorias.add(self.vegano)
        Producto.objects.create(vendedor=self.puesto_b, nombre="Agotado", precio=1000, stock=0)

        Usuario.objects.create_user(username="comprador_cat", password="password123", rol="comprador")
        self.client.login(username="comprador_cat", password="password123")
        self.url = reverse("productos:catalogo")

    def nombres(self, **filtros):
        response = self.client.get(self.url, filtros)
        return sorted(p.nombre for p in response.context["productos"])

    def test_no_muestra_productos_sin_stock(self):
        self.assertNotIn("Agotado", self.nombres())

    def test_sin_filtros_muestra_todos_los_disponibles(self):
        self.assertEqual(self.nombres(), ["Ensalada", "Pollo", "Tarta"])

    def test_filtra_por_categoria(self):
        self.assertEqual(self.nombres(categoria=self.vegano.pk), ["Ensalada", "Tarta"])

    def test_filtra_por_vendedor(self):
        self.assertEqual(self.nombres(vendedor=self.puesto_b.pk), ["Tarta"])

    def test_combina_categoria_y_vendedor(self):
        self.assertEqual(
            self.nombres(categoria=self.vegano.pk, vendedor=self.puesto_a.pk),
            ["Ensalada"],
        )

    def test_categoria_sin_productos_no_muestra_nada(self):
        bebidas = Categoria.objects.create(nombre="Bebidas")
        self.assertEqual(self.nombres(categoria=bebidas.pk), [])

    def test_ignora_filtros_invalidos(self):
        self.assertEqual(
            self.nombres(categoria="abc", vendedor="xyz"),
            ["Ensalada", "Pollo", "Tarta"],
        )
        
        
        
