"""Patrones de puntos: vecino más cercano, clusters DBSCAN y test de Knox.

Las distancias se miden sobre la esfera (haversine con el radio medio de la
Tierra), sin proyectar: el error frente al elipsoide WGS84 es menor del 0,5 %.
Cada brote es un punto: sus filas de especies e informes se agrupan antes.
"""

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.cluster import DBSCAN
from sklearn.metrics.pairwise import haversine_distances
from sklearn.neighbors import BallTree

from epitools.espacial.comun import RADIO_TIERRA_KM, fechas_en_dias, puntos_brote, radianes
from epitools.filtros.basicos import CampoFecha
from epitools.io.wahis import a_geodataframe
from epitools.limpieza import COLUMNAS_ESPECIE
from epitools.metricas.descriptivas import peso_brotes


def _vecino_anterior(arbol: BallTree, coords: np.ndarray, dias: np.ndarray, k: int = 50):
    """Distancia (km) de cada brote al brote más cercano que empezó antes (NaN si no hay).

    Busca primero entre los `k` vecinos más cercanos. Para los brotes sin
    ningún vecino anterior entre ellos, mide la distancia a todos los anteriores.
    """
    distancias, indices = arbol.query(coords, k=min(k, len(coords)))  # de menor a mayor
    anteriores = dias[indices] < dias[:, None]
    encontrado = anteriores.any(axis=1)
    primero = anteriores.argmax(axis=1)  # posición del vecino anterior más cercano
    km = np.where(encontrado, distancias[np.arange(len(coords)), primero], np.nan)
    for i in np.flatnonzero(~encontrado):
        previos = np.flatnonzero(dias < dias[i])
        if len(previos):
            km[i] = haversine_distances(coords[[i]], coords[previos]).min()
    return km * RADIO_TIERRA_KM


def vecino_mas_cercano(
    df: pd.DataFrame,
    solo_anteriores: bool = False,
    campo_fecha: CampoFecha = "outbreak_start_date",
    excluir_aproximadas: bool = True,
) -> pd.Series:
    """Distancia en km de cada brote al brote más cercano.

    Cuándo usarla: para describir lo agrupados que están los brotes o, con
    `solo_anteriores=True`, la distancia a la posible fuente más cercana (el
    brote más próximo que empezó antes), útil para estudiar la difusión.

    Args:
        df: Datos de brotes.
        solo_anteriores: Buscar solo entre los brotes con fecha anterior
            (estrictamente: los del mismo día no cuentan). El primer brote queda vacío.
        campo_fecha: Fecha para `solo_anteriores`.
        excluir_aproximadas: Quitar los brotes con `location_approx` (avisa de cuántos).

    Returns:
        Serie `distancia_km` indexada por `outbreak_id`. Dos brotes en las
        mismas coordenadas están a 0 km.

    No hace: no pondera los clusters (un cluster es un solo punto) ni compara
    con un patrón aleatorio (índice de Clark-Evans).
    """
    puntos = puntos_brote(df, excluir_aproximadas)
    if solo_anteriores:
        puntos = puntos.dropna(subset=[campo_fecha]).reset_index(drop=True)
    indice = pd.Index(puntos["outbreak_id"], name="outbreak_id")
    if len(puntos) < 2:  # no hay otro brote con el que medir
        return pd.Series(np.nan, index=indice, name="distancia_km", dtype="float64")
    coords = radianes(puntos)
    arbol = BallTree(coords, metric="haversine")
    if solo_anteriores:
        km = _vecino_anterior(arbol, coords, fechas_en_dias(puntos[campo_fecha]))
    else:
        distancias, _ = arbol.query(coords, k=2)  # el primero es el propio punto
        km = distancias[:, 1] * RADIO_TIERRA_KM
    return pd.Series(km, index=indice, name="distancia_km")


def _pares_cercanos(coords: np.ndarray, distancia_km: float) -> tuple[np.ndarray, np.ndarray]:
    """Índices (i, j) de los pares a `distancia_km` o menos (incluye cada punto consigo mismo)."""
    vecinos = BallTree(coords, metric="haversine").query_radius(
        coords, r=distancia_km / RADIO_TIERRA_KM
    )
    filas = np.repeat(np.arange(len(coords)), [len(v) for v in vecinos])
    return filas, np.concatenate(vecinos)


def clusters_dbscan(
    df: pd.DataFrame,
    distancia_km: float,
    min_brotes: int,
    dias: int | None = None,
    ponderar_cluster: bool = True,
    campo_fecha: CampoFecha = "outbreak_start_date",
    excluir_aproximadas: bool = True,
) -> gpd.GeoDataFrame:
    """Agrupa brotes cercanos en el espacio (y, si se pide, en el tiempo) con DBSCAN.

    Cuándo usarla: para identificar focos (grupos de brotes próximos) sin fijar
    antes su número. DBSCAN (Ester et al. 1996) forma un cluster con los brotes
    que tienen al menos `min_brotes` brotes a `distancia_km` o menos (contando
    el propio) y con los alcanzables desde ellos. Los brotes aislados son ruido (-1).

    Con `dias`, dos brotes solo son vecinos si además empezaron con `dias` días
    de diferencia o menos (versión espacio-temporal, como ST-DBSCAN; Birant y
    Kut 2007).

    Args:
        df: Datos de brotes.
        distancia_km: Radio de vecindad en km (el `eps` de DBSCAN).
        min_brotes: Brotes necesarios en la vecindad para formar un cluster.
        dias: Ventana temporal en días (None: solo espacio).
        ponderar_cluster: Una fila cluster cuenta como `n_outbreaks_cluster`
            brotes para alcanzar `min_brotes`.
        campo_fecha: Fecha para la ventana temporal.
        excluir_aproximadas: Quitar los brotes con `location_approx` (avisa de cuántos).

    Returns:
        GeoDataFrame con un brote por fila (sin las columnas de especie) y la
        columna `cluster`: -1 es ruido; 0, 1, 2... de más a menos brotes.

    No hace: no elige `distancia_km` ni `min_brotes` (pruébalos con varios
    valores) ni evalúa la significación de los clusters (usa `test_knox`).
    """
    puntos = puntos_brote(df, excluir_aproximadas)
    if dias is not None:
        puntos = puntos.dropna(subset=[campo_fecha]).reset_index(drop=True)
    filas, columnas = _pares_cercanos(radianes(puntos), distancia_km)
    if dias is not None:
        t = fechas_en_dias(puntos[campo_fecha])
        cerca = np.abs(t[filas] - t[columnas]) <= dias
        filas, columnas = filas[cerca], columnas[cerca]

    # Matriz de vecindad precalculada: un 1 en cada par de vecinos. Con eps=1,
    # DBSCAN trata como vecinos solo los pares guardados en la matriz.
    n = len(puntos)
    grafo = sparse.csr_matrix((np.ones(len(filas)), (filas, columnas)), shape=(n, n))
    pesos = peso_brotes(puntos, ponderar_cluster).to_numpy(dtype=float)
    etiquetas = DBSCAN(eps=1, min_samples=min_brotes, metric="precomputed").fit_predict(
        grafo, sample_weight=pesos
    )

    # Renumerar: 0 es el cluster con más brotes
    tamanos = pd.Series(pesos).groupby(etiquetas).sum().drop(-1, errors="ignore")
    orden = tamanos.sort_values(ascending=False, kind="stable").index
    nuevo = {viejo: i for i, viejo in enumerate(orden)}
    resultado = puntos.drop(columns=COLUMNAS_ESPECIE, errors="ignore")
    resultado["cluster"] = [nuevo.get(e, -1) for e in etiquetas]
    resultado.attrs = {
        **df.attrs,
        "dbscan": {"distancia_km": distancia_km, "min_brotes": min_brotes, "dias": dias},
    }
    return a_geodataframe(resultado)


def test_knox(
    df: pd.DataFrame,
    distancia_km: float,
    dias: float,
    permutaciones: int = 999,
    semilla: int = 12345,
    campo_fecha: CampoFecha = "outbreak_start_date",
    excluir_aproximadas: bool = True,
) -> dict:
    """Test de Knox de interacción espacio-tiempo, con permutaciones de Monte Carlo.

    Cuándo usarla: para saber si los brotes cercanos en el espacio tienden a
    ocurrir también cerca en el tiempo (por ejemplo, por transmisión local),
    más allá de que estén concentrados en el espacio o en ciertas épocas por separado.

    Cuenta los pares de brotes cercanos a la vez en el espacio
    (≤ `distancia_km`) y en el tiempo (≤ `dias`) (Knox 1964) y lo compara con
    lo que se obtiene al repartir las fechas al azar entre los brotes.

    Args:
        df: Datos de brotes.
        distancia_km: Umbral de cercanía espacial en km.
        dias: Umbral de cercanía temporal en días.
        permutaciones: Número de permutaciones de las fechas.
        semilla: Semilla del generador aleatorio (resultado reproducible).
        campo_fecha: Fecha de cada brote.
        excluir_aproximadas: Quitar los brotes con `location_approx` (avisa de cuántos).

    Returns:
        Diccionario con `estadistico` (pares cercanos en espacio y tiempo),
        `esperado` (pares esperados sin interacción), `razon` (observado /
        esperado), `p` (unilateral: (1 + permutaciones ≥ observado) /
        (1 + permutaciones)), `pares_espacio`, `pares_tiempo`, `n_brotes` y
        `permutaciones`.

    No hace: no corrige el sesgo por cambios en la población en riesgo
    (Kulldorff y Hjalmars 1999) ni pondera los clusters: cada brote es un punto.
    """
    puntos = puntos_brote(df, excluir_aproximadas).dropna(subset=[campo_fecha])
    t = fechas_en_dias(puntos[campo_fecha])
    n = len(t)
    if n < 2:
        raise ValueError("El test de Knox necesita al menos 2 brotes con fecha y coordenadas.")
    filas, columnas = _pares_cercanos(radianes(puntos), distancia_km)
    unicos = filas < columnas  # cada par una vez y sin el propio punto
    i, j = filas[unicos], columnas[unicos]

    def cercanos_en_tiempo(fechas: np.ndarray) -> int:
        return int((np.abs(fechas[i] - fechas[j]) <= dias).sum())

    observado = cercanos_en_tiempo(t)
    generador = np.random.default_rng(semilla)
    simulados = np.array(
        [cercanos_en_tiempo(generador.permutation(t)) for _ in range(permutaciones)]
    )

    # Pares cercanos en el tiempo entre todos los brotes (con las fechas ordenadas)
    ordenadas = np.sort(t)
    pares_tiempo = int(
        (np.searchsorted(ordenadas, ordenadas + dias, side="right") - np.arange(n) - 1).sum()
    )
    esperado = len(i) * pares_tiempo / (n * (n - 1) / 2)
    return {
        "estadistico": observado,
        "esperado": esperado,
        "razon": observado / esperado if esperado else float("nan"),
        "p": (1 + int((simulados >= observado).sum())) / (1 + permutaciones),
        "pares_espacio": int(len(i)),
        "pares_tiempo": pares_tiempo,
        "n_brotes": n,
        "permutaciones": permutaciones,
    }


test_knox.__test__ = False  # para que pytest no la confunda con un test
