import pandas as pd
import pytest

from epitools.esquema import validar


def test_la_muestra_cumple_el_esquema(df_muestra):
    assert validar(df_muestra) is df_muestra


def test_latitud_fuera_de_rango_nombra_columna_y_fila(df_muestra):
    df = df_muestra.copy()
    df.loc[5, "latitude"] = 95.0
    with pytest.raises(ValueError, match=r"columna 'latitude'.*fila 5"):
        validar(df)


def test_fin_anterior_al_inicio(df_muestra):
    df = df_muestra.copy()
    df.loc[0, "outbreak_end_date"] = df.loc[0, "outbreak_start_date"] - pd.Timedelta(days=1)
    with pytest.raises(ValueError, match="fin_del_brote_no_anterior_al_inicio"):
        validar(df)


def test_region_desconocida(df_muestra):
    df = df_muestra.copy()
    df.loc[3, "region"] = "Atlantis"
    with pytest.raises(ValueError, match="region"):
        validar(df)
