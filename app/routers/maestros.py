"""Router de maestros cercanos con datos ficticios de demostración (plan.md §7.6, T24)."""

from fastapi import APIRouter, Query

from app.data.maestros import listar_maestros_demo
from app.routers.diagnosticos import ArgosAPIError, ArgosContractRoute, VALID_CATEGORIAS
from app.schemas.diagnostico import MaestroSugerido
from app.schemas.maestros import MaestrosDemoResponse

router = APIRouter(
    prefix="/v1/maestros",
    tags=["maestros"],
    route_class=ArgosContractRoute,
)


@router.get("", response_model=MaestrosDemoResponse)
def obtener_maestros(
    categoria: str | None = Query(default=None),
) -> MaestrosDemoResponse:
    categoria_filtro: str | None = None
    if categoria is not None and categoria.strip() != "":
        if categoria not in VALID_CATEGORIAS:
            raise ArgosAPIError(
                status_code=422,
                codigo="PARAMETROS_INVALIDOS",
                mensaje="categoria debe ser electricidad, gasfiteria o albanileria.",
            )
        categoria_filtro = categoria

    registros = listar_maestros_demo(categoria=categoria_filtro)
    return MaestrosDemoResponse(
        datos_de_demostracion=True,
        maestros=[MaestroSugerido.model_validate(r) for r in registros],
    )
