import pandas as pd
import pytest

from epitools.io import a_geodataframe, cachear_parquet, hash_archivo, leer_wahis


def test_leer_muestra_filas_columnas_y_tipos(df_muestra):
    assert df_muestra.shape == (3062, 63)
    assert all(c == c.lower() for c in df_muestra.columns)
    assert pd.api.types.is_datetime64_any_dtype(df_muestra["outbreak_start_date"])
    assert df_muestra["epi_event_id"].dtype == "int64"
    assert df_muestra["is_cluster"].dtype == bool
    assert df_muestra["cases"].dtype == "float64"
    assert df_muestra["level2_area_id"].dtype == "Int64"
    # Los identificadores son códigos: "1000010258" (antiguos) u "ob_86971" (nuevos)
    assert pd.api.types.is_string_dtype(df_muestra["outbreak_id"])
    assert df_muestra["outbreak_id"].notna().all()


def test_leer_valida_el_esquema(ruta_muestra, tmp_path):
    crudo = pd.read_csv(ruta_muestra, dtype=str)
    columna = next(c for c in crudo.columns if c.lower() == "latitude")
    crudo.loc[3, columna] = "95"  # latitud imposible
    ruta = tmp_path / "invalido.csv"
    crudo.to_csv(ruta, index=False)
    with pytest.raises(ValueError, match="columna 'latitude'.*fila 3"):
        leer_wahis(ruta)


def test_hash_estable_y_guardado_en_attrs(ruta_muestra, df_muestra):
    assert hash_archivo(ruta_muestra) == hash_archivo(ruta_muestra)
    assert df_muestra.attrs["fuente"]["sha256"] == hash_archivo(ruta_muestra)


def test_xlsx_y_csv_dan_el_mismo_resultado(tmp_path, ruta_muestra):
    crudo = pd.read_csv(ruta_muestra, dtype=str).head(25)
    ruta_csv = tmp_path / "parte.csv"
    crudo.to_csv(ruta_csv, index=False)
    ruta_xlsx = tmp_path / "infur_20990101.xlsx"
    with pd.ExcelWriter(ruta_xlsx) as escritor:
        aviso = pd.DataFrame({"aviso": ["Copyright"]})
        aviso.to_excel(escritor, sheet_name="Copyright", index=False)
        leer_wahis(ruta_csv).to_excel(escritor, sheet_name="infur_20990101", index=False)
    pd.testing.assert_frame_equal(leer_wahis(ruta_xlsx), leer_wahis(ruta_csv), check_dtype=False)


def test_cachear_parquet_conserva_datos_y_origen(tmp_path, ruta_muestra, df_muestra):
    copia = tmp_path / "muestra.csv"
    copia.write_bytes(ruta_muestra.read_bytes())
    ruta_parquet = cachear_parquet(copia)
    assert ruta_parquet.suffix == ".parquet"
    desde_parquet = leer_wahis(ruta_parquet)
    pd.testing.assert_frame_equal(desde_parquet, df_muestra)
    assert desde_parquet.attrs["fuente"]["origen"]["sha256"] == hash_archivo(copia)


def test_a_geodataframe(df_muestra):
    gdf = a_geodataframe(df_muestra)
    assert len(gdf) == len(df_muestra)
    assert gdf.crs.to_epsg() == 4326
    assert (gdf.geometry.x == df_muestra["longitude"]).all()
    assert gdf.attrs["fuente"] == df_muestra.attrs["fuente"]
