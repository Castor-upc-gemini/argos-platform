"""Clave compartida simple entre la app y el backend — plan seccion 7.

Todas las rutas /v1 exigen el header X-Argos-Key. Si ARGOS_API_KEY esta vacio
(entorno de desarrollo recien clonado) la verificacion se omite, para que nadie
se quede bloqueado antes de tener el .env.
"""

from fastapi import Header, HTTPException, status

from app.config import get_argos_api_key


async def verificar_api_key(x_argos_key: str | None = Header(default=None)) -> None:
    # Se lee con get_argos_api_key() y no con settings.argos_api_key directo: pydantic
    # cachea settings al importar el modulo, asi que una variable de entorno puesta
    # despues (los tests, el paquete de despliegue, el arranque con ngrok) quedaba
    # ignorada aqui y el router respondia 401 aunque la clave fuera la correcta.
    clave_esperada = get_argos_api_key()
    if not clave_esperada:
        return
    if x_argos_key != clave_esperada:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"codigo": "NO_AUTORIZADO", "mensaje": "Falta o no coincide X-Argos-Key."}},
        )
