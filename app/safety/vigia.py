"""Regla en codigo del vigia de peligro — plan seccion 7.4.

Decide el ALTO a partir de la deteccion que devuelve Gemini Flash. La alerta no
depende de que el modelo Live decida hablar.

  ALTO si (llave_estado == "arriba" y mano_cerca_cables) o objeto_metalico_cerca
  Solo si confianza >= 0.6   [SUPUESTO] el umbral se ajusta con el set de evaluacion
  Enfriamiento de 5 s por sesion, para no repetir la alarma
"""

# TODO T09 (Esteban): evaluar(deteccion, sesion_id) -> ALTO | OK, con enfriamiento.
