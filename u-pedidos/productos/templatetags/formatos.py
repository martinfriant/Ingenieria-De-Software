from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django import template

register = template.Library()


@register.filter
def precio_chileno(valor):
    """Redondea a pesos enteros y separa los miles con punto."""
    try:
        pesos = Decimal(str(valor)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        return ""

    return f"{int(pesos):,}".replace(",", ".")
