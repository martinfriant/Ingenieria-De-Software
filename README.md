# U-Pedidos

U-Pedidos es una aplicación web desarrollada para el curso **CC4401 – Ingeniería de Software** de la Universidad de Chile. Su objetivo es facilitar la coordinación entre personas que venden comida dentro de la comunidad universitaria y estudiantes que desean comprarla, centralizando la publicación de productos y la realización de pedidos anticipados.

**Equipo 2**

## Integrantes
- Ian Berdichewsky
- Benjamín Bolados
- Juan Pablo Carrasco
- Martín Friant
- Rodrigo Guerrero

## Problema que aborda
Actualmente, la información sobre los productos disponibles y los pedidos no se gestiona de forma centralizada, lo que dificulta que los estudiantes conozcan la oferta con anticipación y que los vendedores anticipen la demanda y organicen la preparación y entrega.

U-Pedidos busca centralizar este flujo en una aplicación web con dos roles principales: **comprador** y **vendedor**.

## Funcionalidades implementadas

### Comprador
- Registro e inicio de sesión con rol comprador.
- Acceso a un catálogo de productos disponibles.
- Visualización de nombre, precio, vendedor, categorías e imagen de los productos.
- Filtrado del catálogo por vendedor y categoría.
- Creación de pedidos indicando la cantidad solicitada y un horario de retiro (bloques de 20 minutos entre las 8:30 y las 19:30).
- Validación para impedir pedidos con cantidades inválidas o superiores al stock disponible.
- Descuento automático del stock después de confirmar un pedido.
- Confirmación del pedido con información del producto, cantidad, total, vendedor, punto y horario de retiro.

### Vendedor
- Registro e inicio de sesión con rol vendedor.
- Creación de un perfil de vendedor con nombre y ubicación del puesto.
- Publicación de nuevos productos.
- Asociación automática de cada producto con el vendedor autenticado.
- Vista `Mis productos` con acceso únicamente a los productos propios.
- Edición y eliminación de productos propios.
- Actualización de stock y disponibilidad.
- Tabla de pedidos entrantes en el panel de ventas, con ID del pedido, producto, comprador, cantidad, monto y fecha/hora.

### Control de acceso
- Las funcionalidades se restringen de acuerdo con el rol de la cuenta.
- Una cuenta compradora no puede acceder a las funcionalidades exclusivas del vendedor.
- Una cuenta vendedora no puede realizar pedidos como comprador.

## Estado del Sprint 2
El Sprint 2 cierra el flujo de pedido que había quedado iniciado en el Sprint 1. Se incorporan las franjas de retiro de 20 minutos, la consulta ordenada de los pedidos recibidos por el vendedor, la vista «Mis pedidos» del comprador con detalle y seguimiento del estado, y un mecanismo dual de confirmación entre vendedor y comprador para dar un pedido por entregado.

## Tecnologías utilizadas

- Python
- Django **6.1.1**
- SQLite
- HTML
- CSS

## Instrucciones de ejecución

1. Clonar el repositorio

```bash
git clone https://github.com/DCC-CC4401/2026-2-CC4401-grupo-2.git
cd 2026-2-CC4401-grupo-2
```
2. Para levantar el proyecto localmente, ejecuta los siguientes comandos:

```bash
cd u-pedidos
python -m venv .venv
```

 3. Activa el entorno virtual según tu sistema operativo:

- En **Windows PowerShell**:

```powershell
.\.venv\Scripts\Activate.ps1
```

- En **Linux/macOS**:

```bash
source .venv/bin/activate
```

4. Instala las dependencias, aplica las migraciones y levanta el servidor:

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py loaddata categorias
python manage.py runserver
```

El sitio quedará disponible en `http://127.0.0.1:8000/`.

## Estructura principal del proyecto

```text
2026-2-CC4401-grupo-2/
├── README.md
└── u-pedidos/
    ├── manage.py
    ├── requirements.txt
    ├── .gitignore
    ├── upedidos_project/   # Configuración principal del proyecto Django
    ├── usuarios/           # Registro, autenticación, perfiles y roles
    ├── productos/          # Productos, categorías, catálogo y gestión de oferta
    ├── pedidos/            # Pedidos, detalles y lógica de creación de pedidos
    ├── templates/          # Templates compartidos y autenticación
    └── static/             # Archivos estáticos del proyecto
```

Las aplicaciones principales son:

- `usuarios/`: registro, autenticación, perfiles y control de roles.
- `productos/`: productos, categorías, catálogo y administración de la oferta.
- `pedidos/`: creación de pedidos, detalles del pedido, control de stock y horarios de retiro.

---

## Rutas principales

| Funcionalidad | Ruta |
|---|---|
| Catálogo | `/` |
| Registro | `/auth/registro/` |
| Inicio de sesión | `/auth/login/` |
| Panel de comprador | `/auth/panel-comprador/` |
| Panel de vendedor | `/auth/panel-vendedor/` |
| Completar perfil de vendedor | `/auth/completar-perfil-vendedor/` |
| Mis productos | `/mis-productos/` |
| Nuevo producto | `/mis-productos/nuevo/` |
| Mis pedidos (comprador) | `/pedidos/mis-pedidos/` |
| Detalle de un pedido propio (comprador) | `/pedidos/<id>/` |
| Confirmar recepción (comprador) | `/pedidos/<id>/confirmar-recepcion/` |
| Confirmar entrega de un producto (vendedor) | `/pedidos/<id>/detalles/<detalle_id>/confirmar-entrega/` |

La creación de pedidos, con la selección del horario de retiro, forma parte del flujo de reserva disponible directamente desde el catálogo. Las acciones de confirmación de entrega y recepción se realizan mediante solicitudes POST desde el panel del vendedor y el detalle del pedido del comprador, respectivamente.

---

## Modelo de datos

El sistema se organiza principalmente en torno a las siguientes entidades:

- `Usuario`: representa una cuenta y su rol dentro de la plataforma.
- `Vendedor`: representa el perfil asociado a una cuenta vendedora.
- `Producto`: representa un producto publicado, junto con su precio, stock y disponibilidad.
- `Categoria`: permite clasificar los productos publicados.
- `Pedido`: representa un pedido realizado por una persona compradora e incluye su fecha de creación, horario de retiro, estado actual y la confirmación de recepción por parte del comprador.
- `DetallePedido`: relaciona un pedido con los productos solicitados, sus cantidades y la confirmación de entrega por parte del vendedor correspondiente.

El `estado` de un `Pedido` toma uno de los siguientes valores:

- `pendiente`: el pedido fue creado y está a la espera de ser preparado (espera el pago del usuario).
- `en_preparacion`: el vendedor comenzó a preparar los productos del pedido.
- `listo`: el pedido está disponible para ser retirado por el comprador.
- `entregado`: el pedido se marca automáticamente como entregado cuando todos los vendedores involucrados confirman la entrega de sus productos y el comprador confirma la recepción.

En esta entrega, las transiciones disponibles desde la interfaz corresponden al paso `pendiente → entregado` a través del mecanismo dual de confirmación. Los estados intermedios `en_preparacion` y `listo` están declarados en el modelo y reservados para una próxima iteración que incorporará las acciones del vendedor para marcar manualmente el avance de la preparación.

---

## Datos iniciales

El proyecto incluye categorías iniciales mediante una fixture ubicada en:

```text
productos/fixtures/categorias.json
```

Estas pueden cargarse mediante:

```bash
python manage.py loaddata categorias
```

---

## Pruebas

El proyecto incluye pruebas automatizadas sobre la aplicación `pedidos/`, ubicadas en `pedidos/tests.py`, `pedidos/test_consulta_comprador.py` y `pedidos/test_historial_comprador.py`. Las pruebas verifican la creación de reservas (cantidades inválidas, stock insuficiente, horarios fuera de rango), la lógica de franjas de retiro y, en particular, el aislamiento entre compradores: cada persona consulta únicamente sus propios pedidos, y los intentos de acceder al detalle de un pedido ajeno devuelven la misma respuesta que un pedido inexistente.

---

## Control de acceso
- Las funcionalidades se restringen de acuerdo con el rol de la cuenta.
- Una cuenta compradora no puede acceder a las funcionalidades exclusivas del vendedor.
- Una cuenta vendedora no puede realizar pedidos como comprador.
- Cada comprador consulta únicamente sus propios pedidos: los intentos de ver el detalle de un pedido ajeno devuelven la misma respuesta que para un pedido inexistente, lo que evita revelar qué identificadores corresponden a pedidos existentes.
- Cada vendedor confirma la entrega únicamente de los productos propios: dentro de un mismo pedido con productos de distintos puestos, un vendedor no puede marcar como entregado un producto ajeno.
