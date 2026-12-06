"""Franjas de retiro: bloques continuos de 20 minutos entre las 8:30 y las 19:30."""

from datetime import date, datetime, time, timedelta

from django.utils import timezone

INICIO_JORNADA = time(8, 30)
FIN_JORNADA = time(19, 30)
DURACION_FRANJA = timedelta(minutes=20)


def franjas_del_dia(fecha: date) -> list[tuple[datetime, datetime]]:
    """Lista de (inicio, fin) de las franjas de `fecha`; vacía el fin de semana."""
    if fecha.weekday() >= 5:  # sábado o domingo
        return []
    inicio = timezone.make_aware(datetime.combine(fecha, INICIO_JORNADA))
    fin_jornada = timezone.make_aware(datetime.combine(fecha, FIN_JORNADA))
    franjas = []
    while inicio + DURACION_FRANJA <= fin_jornada:
        franjas.append((inicio, inicio + DURACION_FRANJA))
        inicio += DURACION_FRANJA
    return franjas



def franjas_disponibles(ahora: datetime | None = None) -> list[tuple[datetime, datetime]]:
    """Franjas de hoy que todavía no comienzan."""
    ahora = ahora or timezone.now()
    hoy = timezone.localdate(ahora)
    return [(inicio, fin) for inicio, fin in franjas_del_dia(hoy) if inicio > ahora]


def es_franja_disponible(inicio: datetime) -> bool:
    """True si `inicio` es el comienzo de una franja de hoy que aún no comienza."""
    return any(inicio == inicio_franja for inicio_franja, _ in franjas_disponibles())

def horarios_de_franja() -> list[tuple[time, time]]:
    """(inicio, fin) de las franjas de una jornada, sin importar el día."""
    horarios = []
    inicio = datetime.combine(date.min, INICIO_JORNADA)
    fin_jornada = datetime.combine(date.min, FIN_JORNADA)
    while inicio + DURACION_FRANJA <= fin_jornada:
        horarios.append((inicio.time(), (inicio + DURACION_FRANJA).time()))
        inicio += DURACION_FRANJA
    return horarios

