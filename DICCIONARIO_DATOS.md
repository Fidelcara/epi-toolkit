# Diccionario de datos: extracción WAHIS de brotes (infur)

Archivo de referencia: `infur_20261012.xlsx`, hoja `infur_20261012`. 234.960 filas y 63 columnas. Brotes con inicio entre el 1 de enero de 2005 y el 8 de octubre de 2026 (2026 incompleto). 6.818 eventos, 194.536 brotes, 190 países, 148 enfermedades.

La primera hoja (`Copyright and disclaimer`) obliga a citar los datos así en cualquier salida publicada:

> World Organisation for Animal Health (WOAH) (AÑO) – WAHIS periodical extraction of early warning outbreak data. Retrieved on [FECHA]. Data extracted by [NOMBRE/ORGANIZACIÓN]. WOAH bears no responsibility for the integrity or accuracy of the data contained herein, not limited to: any deletion, manipulation, or reformatting of data that may have occurred beyond its control.

## Unidad de cada fila

Una fila es **un brote × una especie × un informe**. No es un brote.

- El mismo `Outbreak_id` aparece en varias filas si afecta a varias especies (hasta más de 6 filas).
- El mismo par brote-especie aparece en varios informes de seguimiento: 28.122 filas repetidas en 21.238 pares. Los recuentos de los informes posteriores parecen **actualizaciones incrementales** (por ejemplo, un primer informe con 67 casos y uno posterior con 933 sacrificados y el resto vacío). Hay que confirmarlo con el usuario antes de fijar la regla de consolidación.
- Una fila con `Is_cluster = True` representa `N_outbreaks_cluster` brotes (1.689 filas, mediana 34 brotes, máximo 829). Contar filas infraestima el número de brotes.

## Columnas

| Columna | Tipo | % vacío | Valores distintos | Significado y notas |
| --- | --- | --- | --- | --- |
| `epi_event_id` | entero | 0,0 | 6.818 | Identificador del evento epidemiológico (agrupa todos los informes y brotes de una notificación) |
| `disease_id` | entero | 0,0 | 250 | Identificador numérico de la enfermedad en WAHIS |
| `reporting_level` | texto | 0,0 | 3 | Nivel al que se notifica: disease, serotype/subtype/genotype o strain |
| `strain_eng` | texto | 99,6 | 5 | Cepa (inglés). Casi vacío; solo IAAP clado 2.3.4.4b y pocos más |
| `strain_fr` | texto | 99,6 | 5 | Cepa (francés) |
| `strain_esp` | texto | 99,6 | 5 | Cepa (español) |
| `sero_sub_genotype_eng` | texto | 53,3 | 61 | Serotipo, subtipo o genotipo (inglés): H5N1, O, SAT 2, 4, 8... |
| `sero_sub_genotype_fr` | texto | 53,3 | 61 | Serotipo (francés) |
| `sero_sub_genotype_esp` | texto | 53,3 | 61 | Serotipo (español) |
| `disease_eng` | texto | 0,0 | 148 | Nombre de la enfermedad (inglés). 148 valores para 250 disease_id |
| `disease_fr` | texto | 0,0 | 148 | Enfermedad (francés) |
| `disease_esp` | texto | 0,0 | 148 | Enfermedad (español) |
| `iso_code` | texto | 0,0 | 190 | Código ISO3 del país que notifica |
| `country` | texto | 0,0 | 190 | País que notifica |
| `region` | texto | 0,0 | 6 | Región WOAH: Europe, Asia and the Pacific, Americas, Africa, Middle East, Other |
| `reason_for_notification` | texto | 0,0 | 12 | Motivo de la notificación (12 valores; contiene erratas como "reccurence") |
| `event_start_date` | fecha | 0,0 | 4.035 | Fecha de inicio del evento |
| `event_confirmation_date` | fecha | 0,0 | 3.863 | Fecha de confirmación del evento |
| `event_closing_date` | fecha | 22,5 | 3.651 | Fecha de cierre del evento (vacía si sigue abierto) |
| `date_last_occurrence` | fecha | 34,9 | 2.503 | Fecha de la última aparición previa de la enfermedad |
| `Terra_Aqua` | texto | 0,0 | 2 | Terrestrial o Aquatic |
| `Report_id` | entero | 0,0 | 32.463 | Identificador del informe |
| `IN_FUR` | texto | 0,0 | 2 | IN = notificación inmediata; FUR = informe de seguimiento |
| `Report_number` | entero | 0,0 | 277 | Número de orden del informe dentro del evento (0 = inmediato) |
| `Report_Nat_Ref` | texto | 75,2 | 5.629 | Referencia nacional del informe (texto libre) |
| `Reporting_date` | fecha | 0,0 | 5.838 | Fecha de envío del informe |
| `Outbreak_id` | texto | 0,0 | 194.536 | Identificador del brote (se repite por especie y por informe) |
| `Outbreak_Nat_Ref` | texto | 47,9 | 87.102 | Referencia nacional del brote (texto libre) |
| `Outbreak_start_date` | fecha | 0,0 | 7.602 | Fecha de inicio del brote |
| `Outbreak_end_date` | fecha | 5,2 | 6.762 | Fecha de fin del brote |
| `Is_cluster` | lógico | 0,0 | 2 | True si la fila agrupa varios brotes (cluster) |
| `N_outbreaks_cluster` | entero | 0,0 | 182 | Número de brotes que representa la fila (1 si no es cluster; hasta 829) |
| `Epi_unit` | texto | 0,0 | 20 | Unidad epidemiológica: Farm, Backyard, Forest, Village, Not applicable... |
| `Longitude` | decimal | 0,0 | 146.798 | Longitud WGS84 (grados decimales) |
| `Latitude` | decimal | 0,0 | 142.820 | Latitud WGS84 (grados decimales) |
| `Location_approx` | lógico | 0,0 | 2 | True si la localización es aproximada (centroide administrativo) |
| `Location_name` | texto | 0,0 | 92.752 | Nombre del lugar (texto libre) |
| `Ob_area_id` | entero | 0,0 | 26.211 | Área administrativa más fina asignada al brote |
| `level3_area_id` | decimal | 62,9 | 15.536 | Id de nivel administrativo 3 |
| `level3_unique_code` | texto | 62,9 | 15.536 | Código WAHIS de nivel 3 |
| `level3_name` | texto | 62,9 | 14.125 | Nombre de nivel 3 |
| `level2_area_id` | decimal | 38,8 | 13.270 | Id de nivel administrativo 2 |
| `level2_unique_code` | texto | 38,8 | 13.270 | Código WAHIS de nivel 2 |
| `level2_name` | texto | 38,8 | 12.159 | Nombre de nivel 2 |
| `level1_area_id` | entero | 0,0 | 4.745 | Id de nivel administrativo 1 |
| `level1_unique_code` | texto | 0,0 | 4.745 | Código WAHIS de nivel 1 (p. ej. IRL_Pro_9); no coincide con GADM ni geoBoundaries |
| `level1_name` | texto | 0,0 | 3.691 | Nombre de nivel 1 |
| `country_area_id` | entero | 0,0 | 190 | Id del país como área |
| `country_unique_code` | texto | 0,0 | 190 | Código del país como área |
| `country_name` | texto | 0,0 | 190 | Nombre del país como área |
| `is_wild` | lógico | 0,0 | 2 | True si la especie afectada es silvestre |
| `wild_type` | texto | 70,7 | 4 | Tipo de silvestre: wild, captive, feral (mayúsculas inconsistentes: "Wild" y "wild") |
| `water_type` | texto | 99,7 | 3 | Tipo de agua en acuicultura: Fresh water, Marine, Brackish water |
| `Species` | texto | 0,0 | 977 | Especie afectada (977 valores; mezcla nombres comunes y científicos: "Swine" doméstico frente a "Sus scrofa" jabalí) |
| `quantitative_unit` | texto | 0,0 | 4 | Unidad de los recuentos: Animal, Hives, Kilograms, Tons |
| `susceptible` | decimal | 51,2 | 11.271 | Animales susceptibles en el brote |
| `cases` | decimal | 14,8 | 4.845 | Casos |
| `dead` | decimal | 22,5 | 3.262 | Muertos |
| `killed_disposed` | decimal | 31,7 | 11.035 | Sacrificados y eliminados |
| `slaughtered` | decimal | 42,2 | 610 | Sacrificados para consumo |
| `vaccinated` | decimal | 76,0 | 1.069 | Vacunados |
| `morbidity` | decimal | 98,3 | 195 | Morbilidad notificada (casi vacía; calcular a partir de recuentos) |
| `mortality` | decimal | 98,6 | 159 | Mortalidad notificada (casi vacía) |

## Problemas de calidad detectados

| Problema | Filas afectadas | Regla propuesta |
| --- | --- | --- |
| Brote-especie repetido en varios informes | 28.122 | Consolidar con una política explícita (`suma` o `ultimo_informe`), nunca en silencio |
| Filas cluster que representan varios brotes | 1.689 | Ponderar los recuentos de brotes por `N_outbreaks_cluster` |
| Localización aproximada | 55.448 (23,6 %) | Excluir o marcar en análisis espaciales finos (distancias, densidad de núcleo) |
| Casos mayores que susceptibles | 345 | Marcar con una bandera; no corregir |
| Recuentos en unidades distintas de "Animal" | 1.582 (colmenas, kg, toneladas) | No sumar con animales; separar por `quantitative_unit` |
| `wild_type` con mayúsculas inconsistentes | 195 ("Wild") | Pasar a minúsculas |
| `reason_for_notification` con erratas ("reccurence", "New strain in countr") | varias categorías | Mapear a etiquetas normalizadas, conservando la original |
| `Species` mezcla nombres comunes y científicos | 977 valores | Tabla de correspondencia especie → grupo (porcino doméstico, jabalí, aves domésticas, aves silvestres, bovino...) |
| `morbidity` y `mortality` casi vacías | 98 % vacío | No usarlas; calcular tasas a partir de los recuentos |
| `susceptible` vacío | 51,2 % | Las tasas solo se calculan donde hay denominador, e indicando cuántas filas entran |
| Códigos administrativos propios de WAHIS | todos los niveles | Crear una tabla de cruce con los límites que se usen (geoBoundaries o GADM) |

No se encontraron filas duplicadas completas, coordenadas fuera de rango, coordenadas (0, 0), recuentos negativos ni brotes que terminen antes de empezar.
