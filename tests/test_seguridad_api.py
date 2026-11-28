"""La clave compartida X-Argos-Key (plan seccion 7).

Se prueba la dependencia directamente porque los routers protegidos todavia no
tienen endpoints: pegarle a /v1/maestros daria 404 y el test pasaria sin haber
verificado nada.
"""

import asyncio

import pytest
from fastapi import HTTPException

from app.config import settings
from app.seguridad_api import verificar_api_key


def llamar(clave_del_header):
    return asyncio.run(verificar_api_key(x_argos_key=clave_del_header))


@pytest.fixture
def con_clave(monkeypatch):
    monkeypatch.setattr(settings, "argos_api_key", "clave-de-prueba")
    return "clave-de-prueba"


@pytest.fixture
def sin_clave(monkeypatch):
    monkeypatch.setattr(settings, "argos_api_key", "")


def test_sin_clave_configurada_no_bloquea(sin_clave):
    """Repo recien clonado y sin .env: nadie debe quedarse bloqueado."""
    assert llamar(None) is None


def test_clave_correcta_pasa(con_clave):
    assert llamar(con_clave) is None


def test_clave_incorrecta_da_401(con_clave):
    with pytest.raises(HTTPException) as e:
        llamar("otra")
    assert e.value.status_code == 401
    assert e.value.detail["error"]["codigo"] == "NO_AUTORIZADO"


def test_clave_ausente_da_401(con_clave):
    with pytest.raises(HTTPException) as e:
        llamar(None)
    assert e.value.status_code == 401
