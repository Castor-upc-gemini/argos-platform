"""Router de diagnósticos multimodales (POST /v1/diagnosticos — plan.md §7 y §7.5)."""

from collections.abc import Callable
import hmac
import json
from pathlib import Path
import struct
import time

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.agents.diagnostico_agent import ejecutar_diagnostico_completo
from app.agents.reintentos import MAX_REINTENTOS, codigo_saturacion_gemini
from app.config import get_argos_api_key, is_argos_mock
from app.data.maestros import listar_maestros_demo
from app.safety.rules import aplicar_reglas_seguridad
from app.schemas.diagnostico import (
    AVISO_LEGAL_OFICIAL,
    CategoriaOficio,
    DiagnosticoResponse,
    ErrorDetalle,
    ErrorResponse,
    MaestroSugerido,
    PerfilUsuario,
    TipoMedia,
)

MAX_MEDIA_BYTES = 20 * 1024 * 1024  # 20 MB
MAX_VIDEO_SECONDS = 30.0
READ_CHUNK_BYTES = 1024 * 1024  # 1 MB

ALLOWED_CONTENT_TYPES: dict[str, set[str]] = {
    "foto": {"image/jpeg", "image/png"},
    "video": {"video/mp4"},
    "audio": {"audio/m4a", "audio/x-m4a", "audio/mp4"},
}

VALID_TIPOS_MEDIA: set[str] = {"foto", "video", "audio"}
VALID_PERFILES: set[str] = {"hogar", "maestro"}
VALID_CATEGORIAS: set[str] = {"electricidad", "gasfiteria", "albanileria"}

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures"


class ArgosAPIError(Exception):
    """Excepción serializada con el formato uniforme `{ error: { codigo, mensaje } }`."""

    def __init__(self, status_code: int, codigo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.status_code = status_code
        self.codigo = codigo
        self.mensaje = mensaje


def error_json_response(status_code: int, codigo: str, mensaje: str) -> JSONResponse:
    payload = ErrorResponse(error=ErrorDetalle(codigo=codigo, mensaje=mensaje))
    return JSONResponse(status_code=status_code, content=payload.model_dump())


def verify_argos_api_key(request: Request) -> None:
    provided = request.headers.get("x-argos-key", "")
    if not provided:
        raise ArgosAPIError(
            status_code=401,
            codigo="NO_AUTORIZADO",
            mensaje="Falta el encabezado obligatorio X-Argos-Key.",
        )
    expected = get_argos_api_key()
    if not expected or not hmac.compare_digest(provided, expected):
        raise ArgosAPIError(
            status_code=401,
            codigo="NO_AUTORIZADO",
            mensaje="Clave X-Argos-Key inválida.",
        )


class ArgosContractRoute(APIRoute):
    """Aplica validación de X-Argos-Key y formato de error estándar de la sección 7."""

    def get_route_handler(self) -> Callable[[Request], Response]:
        original_route_handler = super().get_route_handler()

        async def custom_route_handler(request: Request) -> Response:
            try:
                verify_argos_api_key(request)
                return await original_route_handler(request)
            except ArgosAPIError as exc:
                return error_json_response(exc.status_code, exc.codigo, exc.mensaje)
            except RequestValidationError as exc:
                first = exc.errors()[0] if exc.errors() else {}
                campo = ".".join(
                    str(loc) for loc in first.get("loc", []) if loc not in {"body", "query"}
                )
                detalle = first.get("msg", "Solicitud inválida.")
                mensaje = f"Parámetro inválido ({campo}): {detalle}" if campo else detalle
                return error_json_response(422, "PARAMETROS_INVALIDOS", mensaje)

        return custom_route_handler


router = APIRouter(
    prefix="/v1/diagnosticos",
    tags=["diagnosticos"],
    route_class=ArgosContractRoute,
)


async def _leer_archivo_acotado(upload: UploadFile, max_bytes: int = MAX_MEDIA_BYTES) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ArgosAPIError(
                status_code=413,
                codigo="MEDIA_INVALIDA",
                mensaje="El archivo supera el límite máximo de 20 MB.",
            )
        chunks.append(chunk)

    if total == 0:
        raise ArgosAPIError(
            status_code=400,
            codigo="MEDIA_INVALIDA",
            mensaje="El archivo multimedia está vacío.",
        )
    return b"".join(chunks)


def _iterar_cajas_mp4(buf: bytes, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        size = struct.unpack_from(">I", buf, pos)[0]
        box_type = buf[pos + 4 : pos + 8]
        header_len = 8
        if size == 1:
            if pos + 16 > end:
                return
            size = struct.unpack_from(">Q", buf, pos + 8)[0]
            header_len = 16
        elif size == 0:
            size = end - pos

        if size < header_len or pos + size > end:
            return

        yield box_type, pos + header_len, pos + size
        pos += size


def _parsear_duracion_fullbox(buf: bytes, payload_start: int, payload_end: int) -> float | None:
    payload_len = payload_end - payload_start
    if payload_len < 20:
        return None
    version = buf[payload_start]
    if version == 0:
        timescale, duration = struct.unpack_from(">II", buf, payload_start + 12)
    elif version == 1:
        if payload_len < 32:
            return None
        timescale, duration = struct.unpack_from(">IQ", buf, payload_start + 20)
    else:
        return None

    if timescale == 0:
        return None
    return duration / timescale


def extraer_duracion_mp4_segundos(data: bytes) -> float:
    """Extrae la duración de un contenedor MP4 desde moov/mvhd o trak/mdia/mdhd."""
    for box_type, moov_start, moov_end in _iterar_cajas_mp4(data, 0, len(data)):
        if box_type != b"moov":
            continue

        for child_type, child_start, child_end in _iterar_cajas_mp4(data, moov_start, moov_end):
            if child_type == b"mvhd":
                duracion = _parsear_duracion_fullbox(data, child_start, child_end)
                if duracion is not None and duracion > 0:
                    return duracion

        max_track: float | None = None
        for child_type, trak_start, trak_end in _iterar_cajas_mp4(data, moov_start, moov_end):
            if child_type != b"trak":
                continue
            for t_type, mdia_start, mdia_end in _iterar_cajas_mp4(data, trak_start, trak_end):
                if t_type != b"mdia":
                    continue
                for m_type, mdhd_start, mdhd_end in _iterar_cajas_mp4(data, mdia_start, mdia_end):
                    if m_type == b"mdhd":
                        d = _parsear_duracion_fullbox(data, mdhd_start, mdhd_end)
                        if d is not None:
                            max_track = max(max_track or 0.0, d)

        if max_track is not None:
            return max_track

        for child_type, child_start, child_end in _iterar_cajas_mp4(data, moov_start, moov_end):
            if child_type == b"mvhd":
                duracion = _parsear_duracion_fullbox(data, child_start, child_end)
                if duracion is not None:
                    return duracion

    raise ArgosAPIError(
        status_code=400,
        codigo="MEDIA_INVALIDA",
        mensaje="El archivo video/mp4 no es válido o no contiene metadatos de duración.",
    )


def _cargar_diagnostico_mock(descripcion: str | None, elapsed_ms: int) -> DiagnosticoResponse:
    texto = (descripcion or "").lower()
    es_rojo = any(
        kw in texto for kw in ("gas", "acometida", "barras", "tablero general", "altura")
    )
    fixture_name = "diagnostico_rojo.json" if es_rojo else "diagnostico_amarillo.json"
    raw = json.loads((FIXTURES_DIR / fixture_name).read_text(encoding="utf-8"))
    raw["aviso_legal"] = AVISO_LEGAL_OFICIAL
    raw.setdefault("latencia_ms", elapsed_ms)

    diagnostico = DiagnosticoResponse.model_validate(raw)
    diagnostico = aplicar_reglas_seguridad(diagnostico, texto_contexto=descripcion)
    if diagnostico.semaforo.nivel == "rojo":
        maestros_raw = listar_maestros_demo(categoria=diagnostico.problema.categoria)
        maestros = [MaestroSugerido.model_validate(m) for m in maestros_raw]
        diagnostico = diagnostico.model_copy(update={"maestros_sugeridos": maestros})
    return diagnostico


@router.post("", response_model=DiagnosticoResponse)
async def crear_diagnostico(
    media: UploadFile = File(...),
    tipo_media: TipoMedia = Form(...),
    perfil: PerfilUsuario = Form(...),
    categoria: str | None = Form(default=None),
    descripcion: str | None = Form(default=None),
) -> DiagnosticoResponse:
    t0 = time.perf_counter()

    if tipo_media not in VALID_TIPOS_MEDIA:
        raise ArgosAPIError(
            status_code=422,
            codigo="PARAMETROS_INVALIDOS",
            mensaje="tipo_media debe ser foto, video o audio.",
        )

    if perfil not in VALID_PERFILES:
        raise ArgosAPIError(
            status_code=422,
            codigo="PARAMETROS_INVALIDOS",
            mensaje="perfil debe ser hogar o maestro.",
        )

    categoria_limpia: CategoriaOficio | None = None
    if categoria is not None and categoria.strip() != "":
        if categoria not in VALID_CATEGORIAS:
            raise ArgosAPIError(
                status_code=422,
                codigo="PARAMETROS_INVALIDOS",
                mensaje="categoria debe ser electricidad, gasfiteria o albanileria.",
            )
        categoria_limpia = categoria  # type: ignore[assignment]

    content_type = (media.content_type or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_CONTENT_TYPES[tipo_media]:
        permitidos = ", ".join(sorted(ALLOWED_CONTENT_TYPES[tipo_media]))
        raise ArgosAPIError(
            status_code=400,
            codigo="MEDIA_INVALIDA",
            mensaje=(
                f"Tipo MIME '{content_type or 'desconocido'}' inválido para {tipo_media}. "
                f"Permitidos: {permitidos}."
            ),
        )

    media_bytes = await _leer_archivo_acotado(media)

    if tipo_media == "video":
        duracion_s = extraer_duracion_mp4_segundos(media_bytes)
        if duracion_s > MAX_VIDEO_SECONDS:
            raise ArgosAPIError(
                status_code=400,
                codigo="MEDIA_INVALIDA",
                mensaje="El video supera 30 segundos.",
            )

    if is_argos_mock():
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return _cargar_diagnostico_mock(descripcion=descripcion, elapsed_ms=elapsed_ms)

    try:
        return await ejecutar_diagnostico_completo(
            media_bytes=media_bytes,
            content_type=content_type,
            tipo_media=tipo_media,
            perfil=perfil,
            categoria=categoria_limpia,
            descripcion=descripcion,
        )
    except Exception as exc:
        codigo_http = codigo_saturacion_gemini(exc)
        if codigo_http is not None:
            # 429/503 de Gemini persistente tras MAX_REINTENTOS: error uniforme de la sección 7.
            raise ArgosAPIError(
                status_code=codigo_http,
                codigo="ERROR_DIAGNOSTICO",
                mensaje=(
                    "Gemini está saturado o alcanzó su límite de solicitudes "
                    f"(HTTP {codigo_http}) tras {MAX_REINTENTOS} reintentos. "
                    "Intenta nuevamente en unos segundos."
                ),
            ) from exc
        raise ArgosAPIError(
            status_code=503,
            codigo="ERROR_DIAGNOSTICO",
            mensaje=f"No se pudo completar el diagnóstico con Gemini: {exc}",
        ) from exc
