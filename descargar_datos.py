"""
Descarga un RESUMEN DIARIO de temperatura por estación del IDEAM
desde el portal de Datos Abiertos Colombia (datos.gov.co).

Dataset: "Temperatura Ambiente del Aire" - Red de estaciones IDEAM
Página:  https://www.datos.gov.co/d/sbwg-7ju4

¿Por qué un resumen y no las lecturas sueltas?
  Cada estación envía una lectura cada pocos minutos: son ~18.000 filas por DÍA
  y millones por año. En lugar de bajar todo eso, le pedimos a la API que
  calcule por nosotros, para cada estación y cada día:
  temperatura promedio, mínima, máxima y cuántas lecturas hubo.

¿Por qué semana por semana?
  Si pedimos 4 años de una vez, el servidor tarda demasiado y corta la conexión.
  Pedir una semana tarda ~2 segundos. Cada semana se guarda en su propio archivo
  dentro de data/descargas/, así que si el script se interrumpe, al volver a
  ejecutarlo se salta las semanas que ya tiene y continúa donde iba.

Ejecútalo con:  python descargar_datos.py     (tarda ~10 minutos la primera vez)
"""

import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

# --- Configuración -----------------------------------------------------------
URL_API = "https://www.datos.gov.co/resource/sbwg-7ju4.json"
FECHA_INICIO = date(2023, 1, 1)                 # desde aquí descargamos
FECHA_FIN = date.today() - timedelta(days=1)    # hasta ayer (hoy está incompleto)

CARPETA_DATOS = Path("data")
CARPETA_SEMANAS = CARPETA_DATOS / "descargas"   # un CSV pequeño por semana
ARCHIVO_SALIDA = CARPETA_DATOS / "datos_crudos.csv"

# Temperaturas fuera de este rango son errores de sensor (ej. 0.0 = sin dato).
# Las descartamos en el servidor, antes de que calcule los promedios.
FILTRO_VALORES = "valorobservado between -10 and 50 and valorobservado != 0"

# SoQL es el "SQL" de datos.gov.co. Esta consulta agrupa por estación y día.
COLUMNAS_GRUPO = "codigoestacion, nombreestacion, departamento, municipio, latitud, longitud, fecha"
CONSULTA_SELECT = (
    "codigoestacion, nombreestacion, departamento, municipio, latitud, longitud, "
    "date_trunc_ymd(fechaobservacion) as fecha, "
    "avg(valorobservado) as temp_promedio, "
    "min(valorobservado) as temp_min, "
    "max(valorobservado) as temp_max, "
    "count(*) as num_lecturas"
)


def descargar_semana(inicio: date, fin: date, intentos: int = 4) -> pd.DataFrame:
    """Pide a la API el resumen diario por estación entre dos fechas."""
    parametros = {
        "$select": CONSULTA_SELECT,
        "$where": (
            f"fechaobservacion between '{inicio}T00:00:00' and '{fin}T23:59:59' "
            f"and {FILTRO_VALORES}"
        ),
        "$group": COLUMNAS_GRUPO,
        "$limit": 50000,  # una semana tiene ~2.000 filas; esto sobra
    }
    for intento in range(1, intentos + 1):
        try:
            respuesta = requests.get(URL_API, params=parametros, timeout=180)
            respuesta.raise_for_status()
            return pd.DataFrame(respuesta.json())
        except requests.RequestException as error:
            # Si falla (internet, servidor ocupado), esperamos y reintentamos.
            espera = 10 * intento
            print(f"   ⚠️  Error ({error.__class__.__name__}). Reintento {intento}/{intentos} en {espera}s...")
            time.sleep(espera)
    raise RuntimeError(f"No se pudo descargar la semana {inicio} a {fin}")


def main():
    CARPETA_SEMANAS.mkdir(parents=True, exist_ok=True)

    # Armamos la lista de semanas: (lunes, domingo), (lunes, domingo), ...
    semanas = []
    inicio = FECHA_INICIO
    while inicio <= FECHA_FIN:
        fin = min(inicio + timedelta(days=6), FECHA_FIN)
        semanas.append((inicio, fin))
        inicio = fin + timedelta(days=1)

    print(f"Descargando {len(semanas)} semanas: {FECHA_INICIO} a {FECHA_FIN}\n")

    for numero, (inicio, fin) in enumerate(semanas, start=1):
        archivo_semana = CARPETA_SEMANAS / f"{inicio}_{fin}.csv"

        # Si ya la descargamos antes, no la volvemos a pedir.
        # (La última semana sí se vuelve a pedir, por si llegaron datos nuevos.)
        es_ultima = numero == len(semanas)
        if archivo_semana.exists() and not es_ultima:
            continue

        df_semana = descargar_semana(inicio, fin)
        df_semana.to_csv(archivo_semana, index=False, encoding="utf-8")
        print(f"[{numero:>3}/{len(semanas)}] {inicio} a {fin}: {len(df_semana):>5} filas")

    # Unimos todas las semanas en una sola tabla.
    print("\nUniendo todas las semanas...")
    archivos = sorted(CARPETA_SEMANAS.glob("*.csv"))
    df = pd.concat(
        (pd.read_csv(a, dtype=str) for a in archivos if a.stat().st_size > 1),
        ignore_index=True,
    )
    df.to_csv(ARCHIVO_SALIDA, index=False, encoding="utf-8")

    print(f"\n✅ Se guardaron {len(df):,} filas en {ARCHIVO_SALIDA}")
    print(f"   Estaciones distintas: {df['codigoestacion'].nunique()}")
    print(f"   Días cubiertos: {df['fecha'].min()[:10]} a {df['fecha'].max()[:10]}")
    print(f"\nEl archivo tiene {len(df.columns)} columnas:")
    for numero, columna in enumerate(df.columns, start=1):
        print(f"  {numero:>2}. {columna}")


if __name__ == "__main__":
    main()
