"""Tool: riesgo de una actividad según los datos abiertos de accidentes del MTPE."""


def riesgo_actividad(actividad: str) -> dict:
    """Devuelve el nivel de riesgo de una actividad según los accidentes registrados por el MTPE.

    Args:
        actividad: Actividad u oficio a evaluar, por ejemplo "trabajo en altura" o
            "instalación eléctrica".

    Returns:
        Estadísticas de accidentes relacionadas con la actividad (por definir).
    """
    # TODO: consultar con DuckDB/pandas los CSV del MTPE en data/
    raise NotImplementedError
