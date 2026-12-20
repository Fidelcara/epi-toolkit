"""Gráficos y análisis exploratorio (EDA): figuras con estilo común, cita de WOAH e informe HTML.

Cada función de gráfico devuelve `(fig, ax)` y no muestra la figura. Para
guardarla con la cita obligatoria de WOAH y sus metadatos, usa `guardar_figura`.
"""

from epitools.graficos.bivariantes import dispersion, mapa_calor_cruzado
from epitools.graficos.estilo import (
    OKABE_ITO,
    aplicar_estilo,
    guardar_figura,
    texto_cita,
)
from epitools.graficos.informe import informe_eda
from epitools.graficos.temporales import estacionalidad, retrasos, serie_temporal
from epitools.graficos.univariantes import (
    barras_categoria,
    completitud_campos,
    frecuencias_categoria,
    histograma,
)

__all__ = [
    "OKABE_ITO",
    "aplicar_estilo",
    "barras_categoria",
    "completitud_campos",
    "dispersion",
    "estacionalidad",
    "frecuencias_categoria",
    "guardar_figura",
    "histograma",
    "informe_eda",
    "mapa_calor_cruzado",
    "retrasos",
    "serie_temporal",
    "texto_cita",
]
