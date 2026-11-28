"""Clave compartida simple entre la app y el backend — plan seccion 7.

Todas las rutas /v1 exigen el header X-Argos-Key. Si ARGOS_API_KEY esta vacio
(entorno de desarrollo recien clonado) la verificacion se omite, para que nadie
se quede bloqueado antes de tener el .env.
"""

from fastapi import Header, HTTPException, status

from app.config import settings


async def verificar_api_key(x_argos_key: str | None = Header(default=None)) -> None:
    if not settings.argos_api_key:
        return
    if x_argos_key != settings.argos_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"codigo": "NO_AUTORIZADO", "mensaje": "Falta o no coincide X-Argos-Key."}},
        )
