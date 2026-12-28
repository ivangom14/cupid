"""Local quips used when there is no generated one (provider disabled, slow or failing).

Original, gender-neutral sentences (no names, no promises). Deterministic per pair, so every
Cupid sees the same one while the shared interests do not change.
"""

import hashlib
import uuid
from collections.abc import Collection

from cupid_api.modules.profiles.domain.catalog import INTEREST_LABELS

GENERIC_QUIPS: tuple[str, ...] = (
    "Aquí puede haber una sobremesa de las que empiezan con el café y acaban pidiendo la cena.",
    "Esta pareja tiene pinta de decir «una ronda rápida» y apagar las luces del bar.",
    "Podría surgir un debate muy serio sobre quién elige el sitio y quién finge que le da igual.",
    "Primer reto de esta cita: conseguir que alguien confiese que no ha visto esa serie.",
    "Se intuye un grupo de dos en el móvil, con más fotos de comida que mensajes con sentido.",
    "Entre estas dos agendas, encontrar un hueco libre ya sería la primera aventura a dúo.",
    "Alguien va a llegar antes de tiempo y alguien va a decir «estoy a cinco minutos».",
    "Puede que la primera discusión sea por la última croqueta, y eso une muchísimo.",
    (
        "Aquí huele a plan improvisado que alguien jurará después que tenía pensado "
        "desde hace semanas."
    ),
    "Con un poco de suerte, el silencio incómodo lo rompe una anécdota que nadie se esperaba.",
    "La cuenta llega, se hace el silencio y empieza el clásico duelo por ver quién invita.",
    "Si esto avanza, el mando a distancia va a necesitar un calendario de turnos muy detallado.",
)

SHARED_QUIPS: dict[str, tuple[str, ...]] = {
    "sport": (
        (
            "Aquí el paseo tranquilo corre el riesgo de acabar en una carrera que nadie "
            "quería empezar."
        ),
        "Mucho decir que se hace deporte por salud, pero el marcador se va a apuntar.",
    ),
    "music": (
        "El primer gran pacto de esta pareja será decidir quién pone la música en el coche.",
        "Se avecina un karaoke a dúo que el vecindario recordará durante bastante tiempo.",
    ),
    "travel": (
        (
            "Una persona dirá «escapada tranquila» y la otra ya tendrá tres rutas y una hoja "
            "de cálculo."
        ),
        "Aquí se factura poca maleta y muchas ganas de discutir qué rincón visitar primero.",
    ),
    "food": (
        (
            "Esta cita empieza preguntando dónde se come bien y puede terminar haciendo "
            "ronda de postres."
        ),
        "Con tanta afición a la mesa, compartir plato va a requerir una negociación internacional.",
    ),
    "film_series": (
        "Avanzar un capítulo sin avisar podría convertirse en el gran drama de esta historia.",
        "Entre elegir película y verla puede pasar más tiempo que entre los créditos y la cena.",
    ),
    "nature": (
        "El plan es una ruta suave; las agujetas del día siguiente opinarán otra cosa.",
        (
            "Hay madera para perderse por el monte y encontrar, sobre todo, un buen sitio "
            "para merendar."
        ),
    ),
    "technology": (
        (
            "La primera crisis llegará cuando alguien proponga organizar las citas con una "
            "aplicación compartida."
        ),
        "Aquí el wifi de casa de cada cual va a ser sometido a una auditoría muy rigurosa.",
    ),
    "art_culture": (
        "Visitar una exposición a dúo puede acabar en un debate apasionado frente a un extintor.",
        (
            "Se presiente una tarde de museo y una discusión encantadora sobre qué quería "
            "decir la obra."
        ),
    ),
    "reading": (
        (
            "Prestar un libro aquí será un gesto enorme; devolverlo con las esquinas "
            "dobladas, imperdonable."
        ),
        "Dos pilas de lecturas pendientes que, si se juntan, necesitarán su propia habitación.",
    ),
    "plans": (
        (
            "Entre tanto plan, lo más difícil será reservar una tarde para no hacer "
            "absolutamente nada."
        ),
        "Aquí el «hoy me quedo en casa» tiene muy pocas posibilidades de sobrevivir al viernes.",
    ),
}


def _pick(pair_id: uuid.UUID, pool: tuple[str, ...]) -> str:
    digest = hashlib.sha256(b"quip-fallback|" + pair_id.bytes).digest()
    return pool[int.from_bytes(digest[:8], "big") % len(pool)]


def fallback_quip(pair_id: uuid.UUID, shared_interests: Collection[str] = ()) -> str:
    """A sentence about a shared interest when there is one, a generic one otherwise."""
    pool = tuple(
        quip
        for interest in INTEREST_LABELS  # catalog order: independent of the input order
        if interest in shared_interests
        for quip in SHARED_QUIPS.get(interest.value, ())
    )
    return _pick(pair_id, pool or GENERIC_QUIPS)
