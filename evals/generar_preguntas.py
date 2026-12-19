"""Genera `evals/preguntas.yaml`: 30 preguntas sobre la muestra con su respuesta.

Las respuestas se calculan aquí directamente con pandas, sin epitools, para que
sean una referencia independiente de la librería que usa el agente. Si cambia
la muestra, vuelve a generarlas:

    python evals/generar_preguntas.py

Definiciones (las mismas que documenta epitools):
- Brotes: cada `outbreak_id` cuenta una vez y una fila cluster vale
  `n_outbreaks_cluster` brotes.
- Sumas de casos, muertos o sacrificados: todas las filas con unidad "Animal".
- Tasas: filas en animales, sumando antes los informes de cada brote y especie;
  solo filas con denominador > 0, numerador presente y numerador ≤ denominador.
- Retraso de notificación: primer informe − inicio del brote, por brote, sin
  vacíos ni negativos.
"""

from pathlib import Path

import pandas as pd
import yaml
from pyproj import Geod

RAIZ = Path(__file__).resolve().parent.parent
MUESTRA = RAIZ / "tests" / "fixtures" / "infur_muestra.csv"
SALIDA = RAIZ / "evals" / "preguntas.yaml"

PPA = "African swine fever"
IAAP_CORRAL = "High pathogenicity avian influenza viruses (Inf. with) (poultry)"
IAAP_SILVESTRES = "non-poultry including wild birds"
FA = "Foot and mouth disease"
DNC = "Lumpy skin disease"


def cargar(ruta: Path = MUESTRA) -> pd.DataFrame:
    """Lee la muestra con pandas y convierte los tipos necesarios."""
    d = pd.read_csv(ruta, dtype=str)
    d.columns = [c.lower() for c in d.columns]
    for c in ["outbreak_start_date", "outbreak_end_date", "reporting_date"]:
        d[c] = pd.to_datetime(d[c], format="ISO8601")
    for c in ["susceptible", "cases", "dead", "killed_disposed", "longitude", "latitude"]:
        d[c] = pd.to_numeric(d[c])
    d["n_outbreaks_cluster"] = d["n_outbreaks_cluster"].astype(int)
    d["is_wild"] = d["is_wild"] == "True"
    return d


def enfermedad(d: pd.DataFrame, texto: str) -> pd.DataFrame:
    return d[d["disease_eng"].str.contains(texto, regex=False)]


def brotes(d: pd.DataFrame, ponderar: bool = True) -> int:
    unicos = d.drop_duplicates("outbreak_id")
    return int(unicos["n_outbreaks_cluster"].sum() if ponderar else len(unicos))


def brotes_por(d: pd.DataFrame, clave: pd.Series) -> pd.Series:
    """Brotes por grupo (cada brote tiene una sola fecha de inicio y una sola ubicación)."""
    unicos = d.assign(clave=clave).drop_duplicates(["outbreak_id", "clave"])
    return unicos.groupby("clave")["n_outbreaks_cluster"].sum()


def tasa(d: pd.DataFrame, numerador: str, denominador: str) -> float:
    animales = d[d["quantitative_unit"] == "Animal"]
    pares = animales.groupby(["outbreak_id", "species"])[[numerador, denominador]].sum(min_count=1)
    validas = pares[
        (pares[denominador] > 0)
        & pares[numerador].notna()
        & (pares[numerador] <= pares[denominador])
    ]
    return float(validas[numerador].sum() / validas[denominador].sum())


def dias_validos(dias: pd.Series) -> pd.Series:
    return dias[dias >= 0]  # fuera vacíos (NaN >= 0 es falso) y negativos


def retraso_notificacion(d: pd.DataFrame) -> pd.Series:
    g = d.groupby("outbreak_id")
    return dias_validos((g["reporting_date"].min() - g["outbreak_start_date"].min()).dt.days)


def duracion(d: pd.DataFrame) -> pd.Series:
    g = d.groupby("outbreak_id")
    return dias_validos((g["outbreak_end_date"].max() - g["outbreak_start_date"].min()).dt.days)


def preguntas(d: pd.DataFrame) -> list[dict]:
    """Las 30 preguntas con su respuesta, tipo y tolerancia."""
    anio = d["outbreak_start_date"].dt.year
    animales = d[d["quantitative_unit"] == "Animal"]
    ppa = enfermedad(d, PPA)
    ppa_jabali_pol = ppa[(ppa["species"] == "Sus scrofa") & (ppa["iso_code"] == "POL")]
    fa = enfermedad(d, FA)
    _, _, metros = Geod(ellps="WGS84").inv(
        [21.01] * len(d), [52.23] * len(d), d["longitude"], d["latitude"]
    )
    fecha = pd.Timestamp("2025-06-30")
    activos = d[
        (d["outbreak_start_date"] <= fecha)
        & ((d["outbreak_end_date"] >= fecha) | d["outbreak_end_date"].isna())
    ]
    meses_2024 = brotes_por(d[anio == 2024], d["outbreak_start_date"].dt.month)
    anios_fa = brotes_por(fa, fa["outbreak_start_date"].dt.year)

    p = [
        ("¿Cuántos brotes hay en total en los datos?", brotes(d)),
        (
            "¿Cuántos brotes de peste porcina africana (African swine fever) hay en total?",
            brotes(ppa),
        ),
        (
            "¿Cuántos brotes de peste porcina africana en jabalíes (especie Sus scrofa) "
            "notificó Polonia (POL)?",
            brotes(ppa_jabali_pol),
        ),
        (
            "¿Cuántos brotes de peste porcina africana en jabalíes (especie Sus scrofa) "
            "notificó Polonia (POL) con inicio en 2025?",
            brotes(ppa_jabali_pol[ppa_jabali_pol["outbreak_start_date"].dt.year == 2025]),
        ),
        (
            f"¿Cuántos brotes de '{IAAP_CORRAL}' empezaron en Europa en 2025?",
            brotes(
                enfermedad(d, IAAP_CORRAL).loc[
                    lambda x: (x["region"] == "Europe") & (x["outbreak_start_date"].dt.year == 2025)
                ]
            ),
        ),
        (
            "¿Cuántos brotes de fiebre aftosa (Foot and mouth disease) notificó Sudáfrica (ZAF)?",
            brotes(fa[fa["iso_code"] == "ZAF"]),
        ),
        (
            "¿Cuántos países notificaron brotes de dermatosis nodular contagiosa "
            "(Lumpy skin disease)?",
            enfermedad(d, DNC)["iso_code"].nunique(),
        ),
        (
            "¿Cuántos eventos distintos (epi_event_id) de influenza A de alta patogenicidad en "
            "aves no de corral (non-poultry including wild birds) hay?",
            enfermedad(d, IAAP_SILVESTRES)["epi_event_id"].nunique(),
        ),
        (
            "¿Cuántos brotes del serotipo H5N1 hay en total?",
            brotes(d[d["sero_sub_genotype_eng"] == "H5N1"]),
        ),
        (
            "¿Cuántos brotes en animales silvestres hubo en la región Americas?",
            brotes(d[d["is_wild"] & (d["region"] == "Americas")]),
        ),
        (
            "¿Cuántos brotes con unidad epidemiológica Backyard (traspatio) hubo en la región "
            "Asia and the Pacific?",
            brotes(d[(d["epi_unit"] == "Backyard") & (d["region"] == "Asia and the Pacific")]),
        ),
        (
            "¿Qué país notificó más brotes de fiebre aftosa (Foot and mouth disease)? "
            "Responde con su código ISO3.",
            brotes_por(fa, fa["iso_code"]).idxmax(),
        ),
        (
            "¿Cuántos brotes de rabia (Rabies) hubo en la región Americas?",
            brotes(enfermedad(d, "Rabies").loc[lambda x: x["region"] == "Americas"]),
        ),
        (
            "¿Cuántos brotes de gusano barrenador del ganado (Cochliomyia hominivorax) "
            "empezaron en 2025?",
            brotes(
                enfermedad(d, "Cochliomyia").loc[lambda x: x["outbreak_start_date"].dt.year == 2025]
            ),
        ),
        (
            "¿Cuántos casos de peste porcina africana en cerdos domésticos (especie Swine) se "
            "notificaron en total? Suma todas las filas en animales.",
            float(enfermedad(animales, PPA).query("species == 'Swine'")["cases"].sum()),
        ),
        (
            f"¿Cuántos animales muertos (dead) se notificaron por '{IAAP_CORRAL}' en Europa? "
            "Suma todas las filas en animales.",
            float(enfermedad(animales, IAAP_CORRAL).query("region == 'Europe'")["dead"].sum()),
        ),
        (
            "¿Cuántos animales se sacrificaron y eliminaron (killed_disposed) por fiebre aftosa "
            "en total? Suma todas las filas en animales.",
            float(enfermedad(animales, FA)["killed_disposed"].sum()),
        ),
        (
            "¿Cuál es la letalidad (muertos / casos) de la peste porcina africana en jabalíes "
            "(especie Sus scrofa), como proporción entre 0 y 1?",
            tasa(ppa[ppa["species"] == "Sus scrofa"], "dead", "cases"),
        ),
        (
            "¿Cuál es la morbilidad (casos / susceptibles) de la fiebre aftosa en bovinos "
            "(especie Cattle), como proporción entre 0 y 1?",
            tasa(fa[fa["species"] == "Cattle"], "cases", "susceptible"),
        ),
        (
            f"¿Cuál es la mediana del retraso de notificación, en días, de '{IAAP_CORRAL}' "
            "en Europa?",
            float(
                retraso_notificacion(
                    enfermedad(d, IAAP_CORRAL).loc[lambda x: x["region"] == "Europe"]
                ).median()
            ),
        ),
        (
            "¿Cuál es la mediana de la duración de los brotes, en días, de dermatosis nodular "
            "contagiosa (Lumpy skin disease)?",
            float(duracion(enfermedad(d, DNC)).median()),
        ),
        (
            "¿En qué mes de 2024 (número del 1 al 12) empezaron más brotes, contando todas "
            "las enfermedades?",
            int(meses_2024.idxmax()),
        ),
        (
            "¿Cuántos brotes empezaron en marzo de 2025, contando todas las enfermedades?",
            brotes(d[d["outbreak_start_date"].dt.to_period("M") == pd.Period("2025-03", "M")]),
        ),
        (
            "¿En qué año empezaron más brotes de fiebre aftosa (Foot and mouth disease)?",
            int(anios_fa.idxmax()),
        ),
        (
            "¿Cuántos brotes hubo a 100 km o menos de Varsovia (longitud 21.01, latitud 52.23)?",
            brotes(d[metros <= 100_000]),
        ),
        (
            "¿Cuántos brotes estaban activos el 30 de junio de 2025 (iniciados ese día o antes "
            "y sin terminar)?",
            brotes(activos),
        ),
        (
            "¿Cuántos brotes se notificaron como primera aparición de la enfermedad en el país?",
            brotes(d[d["reason_for_notification"] == "First occ in country"]),
        ),
        (
            "¿Qué porcentaje de las filas no tiene número de susceptibles (campo susceptible "
            "vacío)?",
            float(d["susceptible"].isna().mean() * 100),
        ),
        (
            "¿Cuántas especies distintas aparecen en los brotes de influenza A de alta "
            "patogenicidad en aves no de corral (non-poultry including wild birds)?",
            enfermedad(d, IAAP_SILVESTRES)["species"].nunique(),
        ),
        (
            "¿Cuántos brotes de peste porcina africana hubo en Europa contando cada fila "
            "cluster como un solo brote (sin ponderar por n_outbreaks_cluster)?",
            brotes(ppa[ppa["region"] == "Europe"], ponderar=False),
        ),
    ]

    resultado = []
    for i, (pregunta, respuesta) in enumerate(p, start=1):
        entrada = {"id": f"P{i:02d}", "pregunta": pregunta}
        if isinstance(respuesta, str):
            entrada |= {"tipo": "texto", "respuesta": respuesta}
        else:
            # Tolerancias: recuentos exactos, tasas y medianas con margen de redondeo
            es_tasa = "proporción" in pregunta
            es_decimal = "mediana" in pregunta or "porcentaje" in pregunta
            tolerancia = 0.005 if es_tasa else 0.5 if es_decimal else 0
            valor = float(respuesta)
            entrada |= {
                "tipo": "numero",
                "respuesta": int(valor) if valor.is_integer() else round(valor, 6),
                "tolerancia_abs": tolerancia,
            }
        resultado.append(entrada)
    return resultado


def texto_yaml(lista: list[dict]) -> str:
    """Contenido de `preguntas.yaml` (los tests comprueban que coincide con el archivo)."""
    return "# Generado por evals/generar_preguntas.py: no editar a mano.\n" + yaml.safe_dump(
        lista, allow_unicode=True, sort_keys=False, width=100
    )


def main() -> None:
    lista = preguntas(cargar())
    SALIDA.write_text(texto_yaml(lista), encoding="utf-8")
    print(f"{len(lista)} preguntas escritas en {SALIDA}")


if __name__ == "__main__":
    main()
