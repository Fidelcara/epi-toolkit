"""Evalúa el agente de epitools con el banco de preguntas de `evals/preguntas.yaml`.

Para cada modelo y pregunta crea un agente nuevo (sin memoria de las preguntas
anteriores), le pasa la pregunta y compara su respuesta final con la esperada.
Guarda una fila por modelo y pregunta (acierto, respuesta, pasos, tokens y
tiempo) y muestra el resumen por modelo.

Uso, con los modelos servidos por Ollama en el propio equipo:

    python evals/ejecutar.py --modelos ollama_chat/qwen2.5-coder:7b ollama_chat/qwen2.5-coder:14b

Las respuestas esperadas se calcularon sobre la muestra de los tests, así que el
agente trabaja siempre con esa muestra. Requiere el extra `agentes`.
"""

import argparse
import os
import re
import time
from collections.abc import Callable
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

RAIZ = Path(__file__).resolve().parent.parent
PREGUNTAS = RAIZ / "evals" / "preguntas.yaml"
MUESTRA = RAIZ / "tests" / "fixtures" / "infur_muestra.csv"
RESULTADOS = RAIZ / "evals" / "resultados"

# Se añade a cada pregunta para que la respuesta final se pueda comparar sin ambigüedad
SUFIJO = (
    "\n\nTermina llamando a final_answer solo con el resultado: un número sin separador "
    "de miles y con punto decimal, o el código que se pide."
)


def cargar_preguntas(ruta: Path = PREGUNTAS) -> list[dict]:
    """Lista de preguntas: id, pregunta, tipo, respuesta y tolerancia_abs."""
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))


def extraer_numero(respuesta: Any) -> float | None:
    """Número de la respuesta final: el propio valor o el último número del texto.

    Acepta separadores de miles con coma ("8,994") y la coma decimal ("8,5").

    No hace: distinguir "38,994" (¿miles o decimales?), que se lee como 38994.
    Por eso `SUFIJO` pide punto decimal y ningún separador de miles.
    """
    if isinstance(respuesta, int | float) and not isinstance(respuesta, bool):
        return float(respuesta)
    # Quita las comas de miles (1-3 cifras seguidas de grupos de 3; "0,5" no es miles)
    texto = re.sub(
        r"\b[1-9]\d{0,2}(?:,\d{3})+\b", lambda m: m.group().replace(",", ""), str(respuesta)
    )
    numeros = re.findall(r"\d+(?:[.,]\d+)?", texto)
    return float(numeros[-1].replace(",", ".")) if numeros else None


def es_correcta(pregunta: dict, respuesta: Any, tolerancia_rel: float = 0.0) -> bool:
    """¿La respuesta coincide con la esperada?

    - Números: |respuesta − esperada| ≤ máx(tolerancia_abs de la pregunta,
      tolerancia_rel × |esperada|).
    - Textos (códigos): el código esperado aparece como palabra en la respuesta.
    """
    esperada = pregunta["respuesta"]
    if pregunta["tipo"] == "texto":
        patron = rf"\b{re.escape(str(esperada))}\b"
        return re.search(patron, str(respuesta), re.IGNORECASE) is not None
    numero = extraer_numero(respuesta)
    margen = max(pregunta["tolerancia_abs"], tolerancia_rel * abs(esperada))
    return numero is not None and abs(numero - esperada) <= margen + 1e-9  # 1e-9: redondeo


def contar_pasos(agente: Any) -> int:
    """Pasos de acción del agente: cada uno es una respuesta del modelo con código o llamadas."""
    from smolagents.memory import ActionStep

    return sum(isinstance(paso, ActionStep) for paso in agente.memory.steps)


def evaluar(
    crear_agente: Callable[[str], Any],
    modelo: str,
    preguntas: list[dict],
    tolerancia_rel: float = 0.0,
) -> pd.DataFrame:
    """Lanza un agente nuevo por pregunta y devuelve una fila por pregunta.

    Args:
        crear_agente: Función que recibe el modelo y devuelve un agente de smolagents.
        modelo: Identificador del modelo (se guarda en los resultados).
        preguntas: Preguntas de `cargar_preguntas()`.
        tolerancia_rel: Margen relativo que se añade a la tolerancia de cada pregunta.

    Returns:
        DataFrame con modelo, id, esperada, respuesta, acierto, estado
        ("success", "max_steps_error" o el error), pasos, tokens y tiempo_s.
    """
    filas = []
    for p in preguntas:
        agente = crear_agente(modelo)
        inicio = time.perf_counter()
        try:
            r = agente.run(p["pregunta"] + SUFIJO, return_full_result=True)
            salida, estado, tokens = r.output, r.state, r.token_usage
        except Exception as error:  # un fallo del modelo o del servidor no para la evaluación
            salida, estado, tokens = None, f"error: {error}", None
        fila = {
            "modelo": modelo,
            "id": p["id"],
            "esperada": p["respuesta"],
            "respuesta": str(salida)[:500],
            "acierto": salida is not None and es_correcta(p, salida, tolerancia_rel),
            "estado": estado,
            "pasos": contar_pasos(agente),
            "tokens": tokens.total_tokens if tokens else None,
            "tiempo_s": round(time.perf_counter() - inicio, 2),
        }
        print(f"{modelo} {p['id']}: {'acierto' if fila['acierto'] else 'fallo'}", flush=True)
        filas.append(fila)
    return pd.DataFrame(filas)


def resumen(resultados: pd.DataFrame) -> pd.DataFrame:
    """Tasa de acierto y pasos, tokens y tiempo medios de cada modelo."""
    return (
        resultados.groupby("modelo")
        .agg(
            preguntas=("id", "size"),
            aciertos=("acierto", "sum"),
            tasa_acierto=("acierto", "mean"),
            pasos_medios=("pasos", "mean"),
            tokens_medios=("tokens", "mean"),
            tiempo_medio_s=("tiempo_s", "mean"),
            no_completadas=("estado", lambda estados: int((estados != "success").sum())),
        )
        .round(3)
    )


def main(argumentos: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--modelos", nargs="+", required=True, help="Modelos de LiteLLM (ollama_chat/...)"
    )
    parser.add_argument("--api-base", default="http://localhost:11434", help="Servidor (Ollama)")
    parser.add_argument("--tipo", choices=["codigo", "herramientas"], default="codigo")
    parser.add_argument("--max-pasos", type=int, default=10)
    parser.add_argument(
        "--tolerancia-rel", type=float, default=0.0, help="Margen relativo extra (0.01 = 1 %%)"
    )
    parser.add_argument("--ids", nargs="*", help="Solo estas preguntas, por ejemplo P01 P18")
    args = parser.parse_args(argumentos)

    from epitools.agentes.herramientas import crear_agente

    # Datos de la muestra y salidas de las herramientas junto a los resultados
    sello = f"{datetime.now():%Y%m%d-%H%M%S}"
    os.environ["EPITOOLS_DATOS"] = str(MUESTRA)
    os.environ["EPITOOLS_SALIDAS"] = str(RESULTADOS / f"{sello}_salidas")

    preguntas = cargar_preguntas()
    if args.ids:
        preguntas = [p for p in preguntas if p["id"] in args.ids]
    crear = partial(
        crear_agente, api_base=args.api_base, tipo=args.tipo, max_pasos=args.max_pasos, verbosidad=0
    )
    resultados = pd.concat(
        [evaluar(crear, modelo, preguntas, args.tolerancia_rel) for modelo in args.modelos]
    )

    RESULTADOS.mkdir(parents=True, exist_ok=True)
    ruta = RESULTADOS / f"{sello}.csv"
    resultados.to_csv(ruta, index=False)
    print(resumen(resultados).to_string())
    print(f"\nResultados por pregunta: {ruta}")


if __name__ == "__main__":
    main()
