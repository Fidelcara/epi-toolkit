# Lecciones aprendidas

Registro de errores y trampas encontrados. Cada entrada: fecha, qué pasó y la regla para evitarlo. El agente que programa lo lee antes de empezar.

## 2026-12-19. Exploración inicial del archivo infur_20261012.xlsx
- **Leer el xlsx completo tarda minutos** (50 MB, 234.960 filas). Convertir a parquet una vez y trabajar con el parquet.
- **Una fila no es un brote.** Es brote × especie × informe. 28.122 filas repiten el par brote-especie en informes de seguimiento.
- **Las filas cluster representan varios brotes** (hasta 829). Contar filas infraestima.
- **El 23,6 % de las localizaciones son aproximadas** (centroides administrativos). Afecta a distancias y densidades.
- **`Swine` y `Sus scrofa` son poblaciones distintas** (cerdo doméstico frente a jabalí). No agrupar por nombre sin la tabla de especies.
- **Hay recuentos en colmenas, kilos y toneladas** además de animales.
- **`morbidity` y `mortality` están vacías en un 98 %.** Calcular las tasas desde los recuentos.
- **Los códigos administrativos de WAHIS (`IRL_Pro_9`) son propios** y no casan con GADM ni geoBoundaries.
