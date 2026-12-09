"""
Limpia el resumen diario de temperatura por estación del IDEAM.

Lee:     data/datos_crudos.csv   (creado por descargar_datos.py)
Guarda:  data/datos_limpios.csv

Cada fila = una estación en un día, con su temperatura promedio, mínima y máxima.

Ejecútalo con:  python limpiar_datos.py
"""

import unicodedata
from pathlib import Path

import pandas as pd

ARCHIVO_ENTRADA = Path("data/datos_crudos.csv")
ARCHIVO_SALIDA = Path("data/datos_limpios.csv")

COLUMNAS_NUMERICAS = ["temp_promedio", "temp_min", "temp_max", "latitud", "longitud", "num_lecturas"]
COLUMNAS_TEXTO = ["nombreestacion", "departamento", "municipio"]

# Reglas de calidad (°C). En Colombia hay páramos con promedios de 2-3 °C,
# así que lo bajo es real; pero un promedio diario > 35 °C o una máxima > 45 °C
# no son creíbles: son fallas del sensor.
PROMEDIO_MAXIMO = 35
MAXIMA_MAXIMA = 45
# Un día con menos de 12 lecturas (medio día si la estación mide cada hora)
# no representa bien ese día, así que no lo usamos.
LECTURAS_MINIMAS = 12
# Distancia máxima creíble entre el promedio del día y su máxima / su mínima (°C).
# Más allá de esto, el extremo viene de una lectura falsa (ver Paso 3).
DISTANCIA_MAX_PICO = 15
DISTANCIA_MIN_PICO = 13
# Distancia máxima creíble respecto a lo normal de cada estación (°C).
DESVIO_PROMEDIO = 6    # para el promedio del día
DESVIO_EXTREMO = 8     # para la máxima y la mínima del día

# Estaciones que se excluyen por completo, con el motivo.
# Son sensores con un error CONSTANTE (no picos), que las reglas de arriba no
# detectan porque todos sus días están "mal por igual".
ESTACIONES_EXCLUIDAS = {
    "2901500072": "Hobo (El Carmen de Bolívar): promedio de ~33 °C todo el tiempo, "
                  "3-4 °C más que cualquier estación vecina. Sensor probablemente expuesto al sol.",
}

NOMBRES_MESES = {
    1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril", 5: "Mayo", 6: "Junio",
    7: "Julio", 8: "Agosto", 9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre",
}

# El mismo departamento aparece escrito de muchas formas ("BOGOTA D.C.", "Bogotá",
# "BOGOTÁ"...). Primero lo "aplanamos" (sin tildes, en mayúsculas, sin puntos ni
# comas) y luego usamos este diccionario para escribir el nombre bonito.
DEPARTAMENTOS = {
    "AMAZONAS": "Amazonas", "ANTIOQUIA": "Antioquia", "ARAUCA": "Arauca",
    "ATLANTICO": "Atlántico", "BOGOTA": "Bogotá D.C.", "BOGOTA DC": "Bogotá D.C.",
    "BOLIVAR": "Bolívar", "BOYACA": "Boyacá", "CALDAS": "Caldas", "CAQUETA": "Caquetá",
    "CASANARE": "Casanare", "CAUCA": "Cauca", "CESAR": "Cesar", "CHOCO": "Chocó",
    "CORDOBA": "Córdoba", "CUNDINAMARCA": "Cundinamarca", "GUAINIA": "Guainía",
    "GUAVIARE": "Guaviare", "HUILA": "Huila", "LA GUAJIRA": "La Guajira",
    "MAGDALENA": "Magdalena", "META": "Meta", "NARINO": "Nariño",
    "NORTE DE SANTANDER": "Norte de Santander", "PUTUMAYO": "Putumayo",
    "QUINDIO": "Quindío", "RISARALDA": "Risaralda", "SANTANDER": "Santander",
    "SUCRE": "Sucre", "TOLIMA": "Tolima", "VALLE DEL CAUCA": "Valle del Cauca",
    "VAUPES": "Vaupés", "VICHADA": "Vichada",
    "SAN ANDRES PROVIDENCIA": "San Andrés y Providencia",
    "ARCHIPIELAGO DE SAN ANDRES PROVIDENCIA Y SANTA CATALINA": "San Andrés y Providencia",
}


def aplanar_texto(texto: str) -> str:
    """'Bogotá, D.C.' -> 'BOGOTA DC'  (sin tildes, mayúsculas, sin puntuación)."""
    # unicodedata separa la "á" en "a" + tilde; luego nos quedamos solo con letras base.
    sin_tildes = "".join(
        letra for letra in unicodedata.normalize("NFD", texto)
        if unicodedata.category(letra) != "Mn"
    )
    sin_puntuacion = sin_tildes.upper().replace(".", "").replace(",", "")
    return " ".join(sin_puntuacion.split())  # quita espacios dobles


def main():
    # -------------------------------------------------------------------------
    # PASO 0: Leer el archivo
    # -------------------------------------------------------------------------
    # dtype=str = "lee todo como texto". Así el código "0026125061" conserva su
    # cero inicial. Luego convertimos a número SOLO las columnas que lo son.
    df = pd.read_csv(ARCHIVO_ENTRADA, dtype=str)
    filas_iniciales = len(df)
    print(f"Filas leídas: {filas_iniciales:,}")

    # -------------------------------------------------------------------------
    # PASO 1: Eliminar filas vacías y duplicadas
    # -------------------------------------------------------------------------
    # Quitamos espacios sobrantes al inicio/final y espacios dobles en los textos.
    for columna in df.columns:
        df[columna] = df[columna].str.strip().str.replace(r"\s+", " ", regex=True)

    # Un texto vacío ("") no cuenta como dato faltante para pandas; lo volvemos NA.
    df = df.replace("", pd.NA)

    # Fila totalmente vacía -> fuera.  Fila copia exacta de otra -> fuera.
    df = df.dropna(how="all").drop_duplicates()
    print(f"Paso 1 - filas vacías o duplicadas eliminadas: {filas_iniciales - len(df):,}")

    # Quitamos las estaciones de la lista de excluidas. isin() pregunta
    # "¿este código está en la lista?" y ~ invierte la respuesta ("NO está").
    antes = len(df)
    df = df[~df["codigoestacion"].isin(ESTACIONES_EXCLUIDAS.keys())]
    print(f"Paso 1 - filas de estaciones excluidas: {antes - len(df):,}")

    # -------------------------------------------------------------------------
    # PASO 2: Convertir las fechas y extraer año y mes
    # -------------------------------------------------------------------------
    # "2023-01-15T00:00:00.000" (texto) -> fecha real, con la que se puede
    # ordenar, filtrar y agrupar. errors="coerce": si una fecha no se entiende,
    # queda vacía (NaT) en vez de detener el programa.
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")

    # ".dt" da acceso a las partes de una fecha.
    df["anio"] = df["fecha"].dt.year                       # 2023
    df["mes"] = df["fecha"].dt.month                       # 1
    df["nombre_mes"] = df["mes"].map(NOMBRES_MESES)        # "Enero"
    # "2023-01": útil como eje X para ver la tendencia mes a mes.
    df["anio_mes"] = df["fecha"].dt.strftime("%Y-%m")

    # -------------------------------------------------------------------------
    # PASO 3: Limpiar los valores numéricos
    # -------------------------------------------------------------------------
    for columna in COLUMNAS_NUMERICAS:
        texto = df[columna].astype("string")
        texto = texto.str.replace(",", ".", regex=False)              # "21,5" -> "21.5"
        texto = texto.str.replace(r"[^0-9.\-eE]", "", regex=True)     # quita símbolos (°C, $, espacios)
        df[columna] = pd.to_numeric(texto, errors="coerce")           # texto -> número

    # Sin fecha o sin temperatura promedio, la fila no sirve.
    antes = len(df)
    df = df.dropna(subset=["fecha", "temp_promedio"])
    print(f"Paso 2/3 - filas sin fecha o sin temperatura válida: {antes - len(df):,}")

    # Reglas de calidad: días con pocas lecturas o valores imposibles.
    antes = len(df)
    pocas_lecturas = df["num_lecturas"] < LECTURAS_MINIMAS
    imposibles = (df["temp_promedio"] > PROMEDIO_MAXIMO) | (df["temp_max"] > MAXIMA_MAXIMA)
    df = df[~(pocas_lecturas | imposibles)].copy()  # el símbolo ~ significa "NO"
    print(f"Paso 3 - días con pocas lecturas o valores imposibles: {antes - len(df):,}")

    # Picos falsos: a veces UNA lectura del día sale en 0 °C o en 40 °C por una
    # falla. El promedio casi no se mueve (hay cientos de lecturas), pero la
    # mínima o la máxima del día quedan absurdas. Normalmente la máxima está
    # ~5 °C sobre el promedio y la mínima ~3 °C debajo; si la distancia es mucho
    # mayor, borramos SOLO ese extremo (queda vacío) y conservamos el promedio.
    pico_maxima = (df["temp_max"] - df["temp_promedio"]) > DISTANCIA_MAX_PICO
    pico_minima = (df["temp_promedio"] - df["temp_min"]) > DISTANCIA_MIN_PICO
    df.loc[pico_maxima, "temp_max"] = pd.NA
    df.loc[pico_minima, "temp_min"] = pd.NA
    print(f"Paso 3 - máximas con pico falso borradas: {pico_maxima.sum():,} | "
          f"mínimas con pico falso borradas: {pico_minima.sum():,}")

    # Ceros disfrazados: el servidor ya descartó las lecturas en 0 exacto, pero
    # algunos sensores envían 0.01 o 0.0000001 cuando no tienen dato. Un
    # extremo del día por debajo de 0.05 °C lo tratamos como "sin dato".
    # (Las heladas reales de páramo, de 0.1 a 1 °C, sí se conservan.)
    ceros_min = df["temp_min"] < 0.05
    ceros_max = df["temp_max"] < 0.05
    df.loc[ceros_min, "temp_min"] = pd.NA
    df.loc[ceros_max, "temp_max"] = pd.NA
    print(f"Paso 3 - mínimas/máximas en ~0 (sensor sin dato) borradas: {ceros_min.sum() + ceros_max.sum():,}")

    # Comparación con lo "normal" de cada estación.
    # En Colombia casi no hay estaciones del año: un mismo lugar tiene
    # temperaturas muy parecidas todo el año. Por eso, si un día se aleja mucho
    # de lo habitual de SU estación, es más probable un sensor dañado que un
    # cambio real del clima.
    # transform("median") calcula la mediana de cada estación y la pone en
    # cada una de sus filas, para poder comparar fila por fila.
    por_estacion = df.groupby("codigoestacion")
    mediana_promedio = por_estacion["temp_promedio"].transform("median")
    mediana_max = por_estacion["temp_max"].transform("median")
    mediana_min = por_estacion["temp_min"].transform("median")

    # Promedio del día muy lejos de lo normal -> descartamos el día completo.
    antes = len(df)
    dia_anormal = (df["temp_promedio"] - mediana_promedio).abs() > DESVIO_PROMEDIO
    df = df[~dia_anormal].copy()  # .copy() = tabla nueva e independiente (evita avisos de pandas)
    print(f"Paso 3 - días anormales para su estación eliminados: {antes - len(df):,}")

    # Máxima o mínima muy lejos de lo normal -> borramos solo ese valor.
    # (.loc[df.index] alinea las medianas con las filas que quedaron.)
    max_anormal = (df["temp_max"] - mediana_max.loc[df.index]).abs() > DESVIO_EXTREMO
    min_anormal = (df["temp_min"] - mediana_min.loc[df.index]).abs() > DESVIO_EXTREMO
    df.loc[max_anormal, "temp_max"] = pd.NA
    df.loc[min_anormal, "temp_min"] = pd.NA
    print(f"Paso 3 - máximas anormales borradas: {max_anormal.sum():,} | "
          f"mínimas anormales borradas: {min_anormal.sum():,}")

    # Redondeamos a 2 decimales (un sensor no mide con más precisión que eso).
    df[["temp_promedio", "temp_min", "temp_max"]] = df[["temp_promedio", "temp_min", "temp_max"]].round(2)

    # Columna nueva: amplitud térmica = qué tanto cambió la temperatura en el día.
    # En la costa suele ser pequeña; en zonas secas o de montaña, grande.
    df["amplitud_termica"] = (df["temp_max"] - df["temp_min"]).round(2)

    # -------------------------------------------------------------------------
    # PASO 4: Unificar los textos (nombres de estaciones, departamentos, municipios)
    # -------------------------------------------------------------------------
    # Departamento: "BOGOTA D.C." / "Bogotá" / "BOGOTÁ" -> "Bogotá D.C."
    aplanado = df["departamento"].fillna("").map(aplanar_texto)
    df["departamento"] = aplanado.map(DEPARTAMENTOS).fillna(df["departamento"].str.title())

    # Nombre de estación: quitamos el código entre corchetes y los guiones sueltos.
    # "SIMON CAMPOS - AUT [21055501]" -> "Simon Campos"
    df["nombreestacion"] = (
        df["nombreestacion"]
        .str.replace(r"\[.*?\]", "", regex=True)   # borra "[...]"
        .str.replace(r"\s*-?\s*\bAUT\b", "", regex=True, case=False)  # borra "- AUT" o "AUT" (= automática)
        .str.strip(" -")                           # borra guiones/espacios en los bordes
        .str.title()                               # "SIMON CAMPOS" -> "Simon Campos"
    )
    # "Bogotá, D.C" -> "Bogotá" (el "D.C." ya está en el departamento).
    df["municipio"] = df["municipio"].str.title().str.replace(r",?\s*D\.?C\.?$", "", regex=True)

    # Una misma estación cambió de nombre/formato con los años. Para que cada
    # estación tenga UN solo nombre y UNA ubicación, usamos los datos de su
    # registro más reciente y los copiamos a todas sus filas.
    columnas_estacion = ["nombreestacion", "departamento", "municipio", "latitud", "longitud"]
    ficha_estacion = (
        df.sort_values("fecha")
        .groupby("codigoestacion")[columnas_estacion]
        .last()   # el último valor no vacío de cada columna
    )
    df = df.drop(columns=columnas_estacion).join(ficha_estacion, on="codigoestacion")

    # Si quedó la misma estación dos veces en el mismo día, nos quedamos con
    # la fila que tiene más lecturas (la más confiable).
    df = (
        df.sort_values("num_lecturas", ascending=False)
        .drop_duplicates(subset=["codigoestacion", "fecha"])
    )

    # -------------------------------------------------------------------------
    # PASO 5: Ordenar y guardar
    # -------------------------------------------------------------------------
    orden_columnas = [
        "fecha", "anio", "mes", "nombre_mes", "anio_mes",
        "codigoestacion", "nombreestacion", "departamento", "municipio", "latitud", "longitud",
        "temp_promedio", "temp_min", "temp_max", "amplitud_termica", "num_lecturas",
    ]
    df = df[orden_columnas].sort_values(["fecha", "codigoestacion"]).reset_index(drop=True)
    df["num_lecturas"] = df["num_lecturas"].astype(int)

    # index=False: no guardar la columna extra con el número de fila.
    # date_format: la fecha se guarda como "2023-01-15" (sin la hora, que no aplica).
    df.to_csv(ARCHIVO_SALIDA, index=False, encoding="utf-8", date_format="%Y-%m-%d")

    print(f"\n✅ Guardado {ARCHIVO_SALIDA} con {len(df):,} filas.")
    print(f"   Estaciones: {df['codigoestacion'].nunique()}  |  Departamentos: {df['departamento'].nunique()}")
    print(f"   Período: {df['fecha'].min():%Y-%m-%d} a {df['fecha'].max():%Y-%m-%d}")
    print("\nTipo de dato de cada columna (object = texto):")
    print(df.dtypes.to_string())
    print("\nResumen de temperaturas (°C):")
    print(df[["temp_promedio", "temp_min", "temp_max", "amplitud_termica"]].describe().round(2).to_string())


if __name__ == "__main__":
    main()
