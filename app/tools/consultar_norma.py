"""Tool: consultar el Reglamento Nacional de Edificaciones (RAG con File Search)."""


def consultar_norma(pregunta: str) -> dict:
    """Busca en el Reglamento Nacional de Edificaciones la norma que responde a la pregunta.

    Args:
        pregunta: Pregunta en lenguaje natural sobre una instalación o trabajo de obra,
            por ejemplo "altura mínima de un tomacorriente en baño".

    Returns:
        La respuesta y las citas de la norma usada (por definir).
    """
    # TODO: consultar el File Search store (settings.file_search_store_id) con google-genai
    raise NotImplementedError
