"""Tool: registrar un paso completado durante la sesión guiada en vivo."""


def registrar_paso(sesion_id: str, descripcion: str) -> dict:
    """Registra que el usuario completó un paso de la reparación durante la sesión en vivo.

    Args:
        sesion_id: Identificador de la sesión en vivo.
        descripcion: Descripción breve del paso completado.

    Returns:
        Confirmación del registro (por definir).
    """
    # TODO: guardar el paso en SQLite (app/db)
    raise NotImplementedError
