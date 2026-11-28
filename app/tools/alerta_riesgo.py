"""Tool: emitir una alerta de riesgo al usuario durante la sesión en vivo."""


def alerta_riesgo(sesion_id: str, nivel: str, mensaje: str) -> dict:
    """Emite una alerta de riesgo cuando el modelo detecta una situación peligrosa en la cámara.

    Args:
        sesion_id: Identificador de la sesión en vivo.
        nivel: Severidad de la alerta (por definir, por ejemplo "bajo", "medio", "alto").
        mensaje: Mensaje corto para mostrar o leer al usuario.

    Returns:
        Confirmación de la alerta (por definir).
    """
    # TODO: definir cómo llega la alerta a la app móvil y si se persiste
    raise NotImplementedError
