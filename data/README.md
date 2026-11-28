# data/

Datos locales que usa el backend. **Los archivos grandes no se suben al repo.**

- **CSV del MTPE**: datos abiertos de accidentes de trabajo del Ministerio de Trabajo y
  Promoción del Empleo. Los consulta la tool `riesgo_actividad` con DuckDB/pandas.
  Están excluidos por `.gitignore` (`data/*.csv`): cada dev los descarga y los coloca aquí.
- **PDFs del Reglamento Nacional de Edificaciones (RNE)**: normas que se cargan al
  File Search store de Gemini para el RAG de la tool `consultar_norma`.

TODO: anotar aquí las URLs de descarga y los nombres de archivo exactos que espera el código.
