"""Reglas de seguridad del diagnostico — plan seccion 4. NO NEGOCIABLES.

Se aplican DESPUES de la respuesta del modelo. El modelo no puede saltarselas:
por eso viven en codigo y no en un prompt ni en un agente.

Semaforo rojo forzado cuando el diagnostico marca cualquiera de estas banderas:
  - involucra_gas
  - involucra_tablero_general  (barras, acometida o interruptor general del predio)
  - trabajo_en_altura_sin_proteccion

OJO con la demo: bajar la llave de UN CIRCUITO (el tablero de practica) NO es
intervenir el tablero general. El escenario es "cambiar un tomacorriente".
"""

# TODO T19 (Edu): aplicar_reglas(diagnostico) -> diagnostico, con forzado_por_regla
#                 en "gas" | "tablero_general" | "altura" | None, mas tests de pytest.
