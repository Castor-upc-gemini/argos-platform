"""Piezas compartidas por los tests.

La base de datos va a un archivo temporal por test: si apuntara a la real,
los tests ensuciarian las sesiones de la demo.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.data.db import init_db
from app.safety.vigia import reiniciar_enfriamiento


@pytest.fixture
def db_temporal(tmp_path, monkeypatch):
    """Apunta settings.database_path a un SQLite recien creado y vacio."""
    ruta = tmp_path / "argos_test.db"
    monkeypatch.setattr(settings, "database_path", str(ruta))
    init_db(str(ruta))
    return ruta


@pytest.fixture
def cliente(db_temporal, monkeypatch):
    """TestClient con la base temporal y sin clave de API, para no repetirlo."""
    monkeypatch.setattr(settings, "argos_api_key", "")
    # El enfriamiento del vigia es estado de modulo: sin esto, un test que
    # alerta deja callado al siguiente.
    reiniciar_enfriamiento()
    with TestClient(app_fastapi()) as c:
        yield c
    reiniciar_enfriamiento()


def app_fastapi():
    from app.main import app

    return app
