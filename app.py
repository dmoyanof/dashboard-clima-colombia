"""
Dashboard de temperatura en Colombia (estaciones IDEAM, 2023-2026).

Ejecútalo con:  streamlit run app.py
Se abrirá en el navegador (normalmente en http://localhost:8501).
"""

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

# -----------------------------------------------------------------------------
# Configuración general de la página (debe ser la primera instrucción de Streamlit)
# -----------------------------------------------------------------------------
st.set_page_config(page_title="Clima Colombia", page_icon="🌡️", layout="wide")

ARCHIVO_DATOS = "data/datos_limpios.csv"

# Colores para comparar series (estaciones, años, departamentos).
# Este orden está validado para personas con daltonismo: no lo cambies.
COLORES_SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]

# Escala de temperatura: azul (frío) -> gris (templado) -> rojo (caliente).
# Es FIJA (de 4 a 32 °C) para que el mismo color signifique la misma
# temperatura en cualquier mes que elijas en el mapa.
ESCALA_TEMPERATURA = [
    [0.00, "#0f4a96"], [0.25, "#519ced"], [0.50, "#efefef"],
    [0.75, "#f18a59"], [1.00, "#b3261e"],
]
RANGO_TEMPERATURA = (4, 32)   # el gris del centro queda en 18 °C

# Escala de calor (un solo tono, de claro a oscuro): para el calendario.
ESCALA_CALOR = ["#fdeee4", "#f9c7a5", "#f4955f", "#e2622b", "#b3400f", "#7a2a08"]
# Escala azul (un solo tono, de claro a oscuro): para la amplitud térmica.
ESCALA_AMPLITUD = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
# Anomalías: rojo = más cálido de lo normal, azul = más frío de lo normal.
COLOR_CALIDO = "#e2622b"
COLOR_FRIO = "#257de0"

MESES_CORTOS = {1: "Ene", 2: "Feb", 3: "Mar", 4: "Abr", 5: "May", 6: "Jun",
                7: "Jul", 8: "Ago", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dic"}

# Estaciones que aparecen seleccionadas al abrir el "Duelo".
DUELO_POR_DEFECTO = ["0021205791", "0014015080", "0027015330"]  # Bogotá, Cartagena, Medellín


# -----------------------------------------------------------------------------
# Carga de datos
# -----------------------------------------------------------------------------
# @st.cache_data guarda el resultado en memoria: el CSV (33 MB) se lee UNA vez
# y no cada vez que mueves un filtro. Así la app responde rápido.
@st.cache_data
def cargar_datos() -> pd.DataFrame:
    df = pd.read_csv(
        ARCHIVO_DATOS,
        dtype={"codigoestacion": str},   # conserva los ceros iniciales del código
        parse_dates=["fecha"],           # convierte la columna a fecha al leer
    )
    # Etiqueta legible de cada estación para los menús desplegables.
    df["estacion"] = df["nombreestacion"] + " — " + df["municipio"] + " (" + df["departamento"] + ")"
    # Primer día de cada mes: sirve de eje X en las gráficas mensuales.
    df["mes_fecha"] = df["fecha"].dt.to_period("M").dt.to_timestamp()
    return df


def estaciones_constantes(df: pd.DataFrame) -> pd.Index:
    """Códigos de las estaciones que tienen datos en TODOS los años de df."""
    total_anios = df["anio"].nunique()
    anios_por_estacion = df.groupby("codigoestacion")["anio"].nunique()
    return anios_por_estacion[anios_por_estacion == total_anios].index


def marcar_huecos(df: pd.DataFrame, col_tiempo: str, col_serie: str, col_valor: str, frecuencia: str) -> pd.DataFrame:
    """Agrega filas vacías en los meses (o días) sin datos.

    Sin esto, la línea une con una recta los puntos de antes y después de un
    hueco, y parece que hubo datos donde no los hay. Con filas vacías (NaN),
    Plotly corta la línea y el hueco se ve.
    """
    tabla = df.pivot_table(index=col_tiempo, columns=col_serie, values=col_valor)
    todas_las_fechas = pd.date_range(tabla.index.min(), tabla.index.max(), freq=frecuencia)
    tabla = tabla.reindex(todas_las_fechas)
    tabla.index.name = col_tiempo
    return tabla.reset_index().melt(id_vars=col_tiempo, var_name=col_serie, value_name=col_valor)


def etiqueta_mes(periodo: str) -> str:
    """'2024-03' -> 'Mar 2024'"""
    anio, mes = periodo.split("-")
    return f"{MESES_CORTOS[int(mes)]} {anio}"


datos_completos = cargar_datos()

# -----------------------------------------------------------------------------
# Barra lateral: filtros que afectan a toda la app
# -----------------------------------------------------------------------------
st.sidebar.header("Filtros")

anios_disponibles = sorted(datos_completos["anio"].unique())
anio_desde, anio_hasta = st.sidebar.select_slider(
    "Años",
    options=anios_disponibles,
    value=(anios_disponibles[0], anios_disponibles[-1]),
)

departamentos = st.sidebar.multiselect(
    "Departamentos",
    options=sorted(datos_completos["departamento"].unique()),
    placeholder="Todos",
)

solo_constantes = st.sidebar.toggle(
    "Solo estaciones con datos en todos los años",
    value=True,
    help=(
        "La cantidad de estaciones que reportan cambia mucho entre años. "
        "Si mezclamos estaciones distintas cada mes, el promedio sube o baja "
        "por qué estaciones están, no por el clima. Activado = comparación justa."
    ),
)

# Aplicamos los filtros paso a paso.
datos = datos_completos[datos_completos["anio"].between(anio_desde, anio_hasta)]
if departamentos:  # lista vacía = "todos"
    datos = datos[datos["departamento"].isin(departamentos)]
if solo_constantes:
    datos = datos[datos["codigoestacion"].isin(estaciones_constantes(datos))]

st.sidebar.caption(
    "Fuente: IDEAM — [Datos Abiertos Colombia](https://www.datos.gov.co/d/sbwg-7ju4). "
    "Cada dato es el promedio diario de una estación."
)

# -----------------------------------------------------------------------------
# Encabezado y cifras principales
# -----------------------------------------------------------------------------
st.title("🌡️ Temperatura en Colombia")
st.caption(f"Estaciones meteorológicas del IDEAM · {anio_desde}–{anio_hasta}")

if datos.empty:
    st.warning("No hay datos con estos filtros. Prueba con otros años o departamentos.")
    st.stop()  # detiene la app aquí; no se dibuja nada más

# dropna: ignoramos los días sin máxima/mínima (los que la limpieza marcó como falsos).
dia_mas_caliente = datos.dropna(subset=["temp_max"]).loc[lambda d: d["temp_max"].idxmax()]
dia_mas_frio = datos.dropna(subset=["temp_min"]).loc[lambda d: d["temp_min"].idxmin()]

col1, col2, col3, col4 = st.columns(4)
col1.metric("Estaciones", f"{datos['codigoestacion'].nunique():,}")
col2.metric("Temperatura promedio", f"{datos['temp_promedio'].mean():.1f} °C")
col3.metric(
    "Máxima registrada", f"{dia_mas_caliente['temp_max']:.1f} °C",
    help=f"{dia_mas_caliente['estacion']}, {dia_mas_caliente['fecha']:%d/%m/%Y}",
)
col4.metric(
    "Mínima registrada", f"{dia_mas_frio['temp_min']:.1f} °C",
    help=f"{dia_mas_frio['estacion']}, {dia_mas_frio['fecha']:%d/%m/%Y}",
)

(tab_mapa, tab_tendencia, tab_duelo,
 tab_calendario, tab_anomalias, tab_amplitud, tab_records) = st.tabs([
    "🗺️ Mapa", "📈 Tendencia", "⚔️ Duelo de estaciones",
    "🔥 Calendario de calor", "📊 Anomalías", "🌡️ Amplitud térmica", "🏆 Récords",
])

# =============================================================================
# PESTAÑA 1: MAPA
# =============================================================================
with tab_mapa:
    modo = st.radio(
        "Ver", ["Promedio de todo el período", "Un mes específico"], horizontal=True,
    )
    datos_mapa = datos
    titulo_periodo = f"{anio_desde}–{anio_hasta}"
    if modo == "Un mes específico":
        meses = sorted(datos["anio_mes"].unique())
        mes_elegido = st.select_slider("Mes", options=meses, value=meses[-1], format_func=etiqueta_mes)
        datos_mapa = datos[datos["anio_mes"] == mes_elegido]
        titulo_periodo = etiqueta_mes(mes_elegido)

    # Un punto por estación: resumimos todos sus días del período elegido.
    por_estacion = (
        datos_mapa.groupby(
            ["codigoestacion", "nombreestacion", "municipio", "departamento", "latitud", "longitud"]
        )
        .agg(
            temp_promedio=("temp_promedio", "mean"),
            temp_max=("temp_max", "max"),
            temp_min=("temp_min", "min"),
            dias=("fecha", "size"),
        )
        .reset_index()
        .round(1)
    )

    col_mapa, col_ranking = st.columns([3, 1])

    with col_mapa:
        fig = px.scatter_map(
            por_estacion,
            lat="latitud",
            lon="longitud",
            color="temp_promedio",
            color_continuous_scale=ESCALA_TEMPERATURA,
            range_color=RANGO_TEMPERATURA,
            hover_name="nombreestacion",
            hover_data={
                "municipio": True, "departamento": True,
                "temp_promedio": ":.1f", "temp_max": ":.1f", "temp_min": ":.1f",
                "dias": True, "latitud": False, "longitud": False,
            },
            labels={
                "temp_promedio": "Promedio (°C)", "temp_max": "Máxima (°C)",
                "temp_min": "Mínima (°C)", "dias": "Días con datos",
                "municipio": "Municipio", "departamento": "Departamento",
            },
            map_style="carto-positron",
            center={"lat": 4.0, "lon": -74.0},
            zoom=4.2,
            height=640,
        )
        fig.update_traces(marker={"size": 10})
        fig.update_layout(
            margin={"l": 0, "r": 0, "t": 0, "b": 0},
            coloraxis_colorbar={"title": "°C", "thickness": 12},
        )
        st.plotly_chart(fig, width="stretch")
        st.caption(f"Temperatura promedio por estación · {titulo_periodo} · "
                   f"{len(por_estacion)} estaciones")

    with col_ranking:
        tabla = por_estacion.sort_values("temp_promedio", ascending=False)
        columnas = ["nombreestacion", "temp_promedio"]
        # column_config controla cómo se ve cada columna (título, ancho, decimales).
        formato = {
            "nombreestacion": st.column_config.TextColumn("Estación", width=170),
            "temp_promedio": st.column_config.NumberColumn("°C", format="%.1f", width=50),
        }
        st.markdown("**🔥 Más calurosas**")
        st.dataframe(tabla.head(5)[columnas], column_config=formato, hide_index=True)
        st.markdown("**🧊 Más frías**")
        st.dataframe(tabla.tail(5).iloc[::-1][columnas], column_config=formato, hide_index=True)

# =============================================================================
# PESTAÑA 2: TENDENCIA
# =============================================================================
with tab_tendencia:
    # --- Cifras por año, con la diferencia frente al año anterior ---
    por_anio = datos.groupby("anio")["temp_promedio"].mean()
    columnas_anio = st.columns(len(por_anio))
    for i, (anio, temperatura) in enumerate(por_anio.items()):
        diferencia = None if i == 0 else f"{temperatura - por_anio.iloc[i - 1]:+.2f} °C"
        # delta_color="inverse": subir de temperatura se muestra en rojo.
        columnas_anio[i].metric(str(anio), f"{temperatura:.2f} °C", diferencia, delta_color="inverse")

    # --- Línea mes a mes ---
    comparar = st.multiselect(
        "Comparar departamentos (opcional, hasta 4)",
        options=sorted(datos["departamento"].unique()),
        max_selections=4,
        placeholder="Promedio de todas las estaciones filtradas",
    )

    if comparar:
        base = datos[datos["departamento"].isin(comparar)]
        mensual = base.groupby(["mes_fecha", "departamento"])["temp_promedio"].mean().reset_index()
        mensual = marcar_huecos(mensual, "mes_fecha", "departamento", "temp_promedio", "MS")
        color = "departamento"
        # Cada departamento conserva su color aunque agregues o quites otros.
        mapa_colores = {d: COLORES_SERIES[i] for i, d in enumerate(comparar)}
    else:
        mensual = datos.groupby("mes_fecha")["temp_promedio"].mean().reset_index()
        color = None
        mapa_colores = None

    fig = px.line(
        mensual, x="mes_fecha", y="temp_promedio", color=color,
        color_discrete_map=mapa_colores,
        color_discrete_sequence=COLORES_SERIES,
        labels={"mes_fecha": "", "temp_promedio": "Temperatura promedio (°C)", "departamento": ""},
        markers=True,
    )
    fig.update_traces(line={"width": 2}, marker={"size": 6},
                      hovertemplate="%{y:.1f} °C")
    fig.update_layout(hovermode="x unified", legend={"orientation": "h", "y": 1.1},
                      margin={"t": 30})
    fig.update_xaxes(dtick="M3", tickformat="%b\n%Y")
    st.subheader("Temperatura promedio mes a mes")
    st.plotly_chart(fig, width="stretch")

    # --- Año contra año: los mismos meses de cada año, uno encima del otro ---
    st.subheader("Año contra año")
    st.caption("Cada línea es un año. Si una línea va por encima de las demás, ese año fue más cálido.")
    anual = datos.groupby(["anio", "mes"])["temp_promedio"].mean().reset_index()
    anual["anio"] = anual["anio"].astype(str)   # texto = un color por año (no una escala)
    anual["mes_nombre"] = anual["mes"].map(MESES_CORTOS)
    fig = px.line(
        anual, x="mes_nombre", y="temp_promedio", color="anio",
        color_discrete_sequence=COLORES_SERIES,
        labels={"mes_nombre": "", "temp_promedio": "Temperatura promedio (°C)", "anio": ""},
        markers=True,
        category_orders={"mes_nombre": list(MESES_CORTOS.values())},
    )
    fig.update_traces(line={"width": 2}, marker={"size": 6}, hovertemplate="%{y:.1f} °C")
    fig.update_layout(hovermode="x unified", legend={"orientation": "h", "y": 1.1},
                      margin={"t": 30})
    st.plotly_chart(fig, width="stretch")

    with st.expander("Ver la tabla de datos"):
        tabla = anual.pivot(index="anio", columns="mes", values="temp_promedio").round(2)
        tabla.columns = [MESES_CORTOS[m] for m in tabla.columns]
        st.dataframe(tabla, width="stretch")

    if not solo_constantes:
        st.info("💡 Activa *Solo estaciones con datos en todos los años* en la barra "
                "lateral para que la comparación entre años sea justa.")

# =============================================================================
# PESTAÑA 3: DUELO DE ESTACIONES
# =============================================================================
with tab_duelo:
    # Lista de estaciones disponibles con los filtros actuales.
    opciones = (
        datos[["codigoestacion", "estacion"]].drop_duplicates()
        .sort_values("estacion").set_index("codigoestacion")["estacion"]
    )
    por_defecto = [c for c in DUELO_POR_DEFECTO if c in opciones.index] or list(opciones.index[:2])

    elegidas = st.multiselect(
        "Elige de 2 a 4 estaciones",
        options=list(opciones.index),
        default=por_defecto,
        format_func=lambda codigo: opciones[codigo],   # muestra el nombre, guarda el código
        max_selections=4,
    )

    if len(elegidas) < 2:
        st.info("Elige al menos 2 estaciones para compararlas.")
    else:
        duelo = datos[datos["codigoestacion"].isin(elegidas)]
        nombres = [opciones[c] for c in elegidas]
        # Color fijo por estación según el orden en que la elegiste.
        colores_duelo = {opciones[c]: COLORES_SERIES[i] for i, c in enumerate(elegidas)}

        # --- Ficha de cada estación ---
        columnas_ficha = st.columns(len(elegidas))
        for columna, codigo in zip(columnas_ficha, elegidas):
            d = duelo[duelo["codigoestacion"] == codigo]
            con_max = d.dropna(subset=["temp_max"])
            con_min = d.dropna(subset=["temp_min"])
            with columna:
                st.markdown(
                    f"<span style='color:{colores_duelo[opciones[codigo]]}'>●</span> "
                    f"**{d['nombreestacion'].iloc[0]}**<br>"
                    f"<small>{d['municipio'].iloc[0]}, {d['departamento'].iloc[0]}</small>",
                    unsafe_allow_html=True,
                )
                st.metric("Promedio", f"{d['temp_promedio'].mean():.1f} °C")
                if not con_max.empty:
                    dia_max = con_max.loc[con_max["temp_max"].idxmax()]
                    st.metric("Máxima récord", f"{dia_max['temp_max']:.1f} °C",
                              help=f"{dia_max['fecha']:%d/%m/%Y}")
                if not con_min.empty:
                    dia_min = con_min.loc[con_min["temp_min"].idxmin()]
                    st.metric("Mínima récord", f"{dia_min['temp_min']:.1f} °C",
                              help=f"{dia_min['fecha']:%d/%m/%Y}")
                st.metric("Cambio típico en un día", f"{d['amplitud_termica'].mean():.1f} °C",
                          help="Amplitud térmica: diferencia promedio entre la máxima y la mínima de cada día.")

        # --- Evolución en el tiempo ---
        detalle = st.radio("Detalle", ["Mensual", "Diario"], horizontal=True)
        columna_tiempo = "mes_fecha" if detalle == "Mensual" else "fecha"
        serie = duelo.groupby([columna_tiempo, "estacion"])["temp_promedio"].mean().reset_index()
        # "MS" = inicio de cada mes, "D" = cada día.
        serie = marcar_huecos(serie, columna_tiempo, "estacion", "temp_promedio",
                              "MS" if detalle == "Mensual" else "D")
        fig = px.line(
            serie, x=columna_tiempo, y="temp_promedio", color="estacion",
            color_discrete_map=colores_duelo, category_orders={"estacion": nombres},
            labels={columna_tiempo: "", "temp_promedio": "Temperatura promedio (°C)", "estacion": ""},
            markers=(detalle == "Mensual"),
        )
        fig.update_traces(line={"width": 2 if detalle == "Mensual" else 1},
                          hovertemplate="%{y:.1f} °C")
        fig.update_layout(hovermode="x unified", legend={"orientation": "h", "y": -0.15},
                          margin={"t": 30})
        st.subheader("Evolución en el tiempo")
        st.plotly_chart(fig, width="stretch")

        # --- Perfil del año: cómo se comporta cada estación en un año típico ---
        st.subheader("Un año típico")
        st.caption("Promedio de cada mes calendario. La franja muestra el rango "
                   "entre la mínima y la máxima promedio del día.")
        perfil = (
            duelo.groupby(["estacion", "mes"])
            .agg(promedio=("temp_promedio", "mean"), minima=("temp_min", "mean"), maxima=("temp_max", "mean"))
            .reset_index()
        )
        perfil["mes_nombre"] = perfil["mes"].map(MESES_CORTOS)
        fig = px.line(
            perfil, x="mes_nombre", y="promedio", color="estacion",
            color_discrete_map=colores_duelo, category_orders={"estacion": nombres,
                                                               "mes_nombre": list(MESES_CORTOS.values())},
            labels={"mes_nombre": "", "promedio": "Temperatura (°C)", "estacion": ""},
            markers=True,
        )
        fig.update_traces(line={"width": 2})
        # Franja sombreada (mínima a máxima) detrás de cada línea.
        for nombre in nombres:
            p = perfil[perfil["estacion"] == nombre]
            fig.add_scatter(
                x=list(p["mes_nombre"]) + list(p["mes_nombre"])[::-1],
                y=list(p["maxima"]) + list(p["minima"])[::-1],
                fill="toself", fillcolor=colores_duelo[nombre], opacity=0.15,
                line={"width": 0}, hoverinfo="skip", showlegend=False,
            )
        fig.update_layout(hovermode="x unified", legend={"orientation": "h", "y": -0.15},
                          margin={"t": 30})
        fig.update_traces(hovertemplate="%{y:.1f} °C", selector={"mode": "lines+markers"})
        st.plotly_chart(fig, width="stretch")


# =============================================================================
# PESTAÑA 4: CALENDARIO DE CALOR
# =============================================================================
with tab_calendario:
    st.subheader("Calendario de calor")
    st.caption("Cada cuadro es un mes (o un día). Más oscuro = más caliente. "
               "Sirve para ver de un vistazo qué meses se salieron de lo común.")

    VARIABLES = {"temp_promedio": "Promedio", "temp_max": "Máxima", "temp_min": "Mínima"}
    col_a, col_b = st.columns(2)
    vista = col_a.radio("Vista", ["Mes × año", "Día a día de un año"], horizontal=True)
    variable = col_b.radio("Temperatura", list(VARIABLES), format_func=VARIABLES.get, horizontal=True)

    if vista == "Mes × año":
        # unstack() convierte los meses (filas) en columnas: queda una tabla año × mes.
        tabla = datos.groupby(["anio", "mes"])[variable].mean().unstack()
        tabla = tabla.reindex(columns=range(1, 13))  # asegura las 12 columnas
        fig = px.imshow(
            tabla.round(1),
            x=list(MESES_CORTOS.values()),
            y=[str(a) for a in tabla.index],
            color_continuous_scale=ESCALA_CALOR,
            text_auto=".1f",       # escribe el valor dentro de cada cuadro
            aspect="auto",
            labels={"color": "°C", "x": "", "y": ""},
        )
        fig.update_traces(hovertemplate="%{x} %{y}: %{z:.1f} °C<extra></extra>")
        altura = 120 + 70 * len(tabla)
    else:
        anios_cal = sorted(datos["anio"].unique())
        anio_cal = st.selectbox("Año", anios_cal, index=len(anios_cal) - 1)
        del_anio = datos[datos["anio"] == anio_cal]
        diario = del_anio.groupby("fecha")[variable].mean()
        # Si un día reportaron pocas estaciones (ej. solo las de montaña), su
        # promedio sale engañoso. Solo mostramos los días en que reportó al
        # menos la mitad de las estaciones de un día normal.
        estaciones_por_dia = del_anio.groupby("fecha")["codigoestacion"].nunique()
        dias_completos = estaciones_por_dia >= estaciones_por_dia.median() / 2
        diario = diario[dias_completos]
        # Tabla mes × día del mes (1 a 31).
        tabla = (
            diario.to_frame("valor")
            .assign(mes=lambda d: d.index.month, dia=lambda d: d.index.day)
            .pivot(index="mes", columns="dia", values="valor")
            .reindex(index=range(1, 13), columns=range(1, 32))
        )
        fig = px.imshow(
            tabla,
            x=[str(d) for d in tabla.columns],
            y=list(MESES_CORTOS.values()),
            color_continuous_scale=ESCALA_CALOR,
            aspect="auto",
            labels={"color": "°C", "x": "", "y": ""},
        )
        fig.update_traces(hovertemplate="%{x} %{y}: %{z:.1f} °C<extra></extra>")
        fig.update_xaxes(title="Día del mes", side="top")
        altura = 520

    # xgap/ygap: separación de 2 px entre cuadros, para distinguirlos mejor.
    fig.update_traces(xgap=2, ygap=2)
    # type="category": trata años y días como etiquetas, no como números
    # (si no, Plotly inventa valores intermedios como "2023.5").
    fig.update_xaxes(type="category")
    fig.update_yaxes(type="category")
    fig.update_layout(height=altura, margin={"t": 40, "b": 10},
                      coloraxis_colorbar={"title": "°C", "thickness": 12})
    st.plotly_chart(fig, width="stretch")
    st.caption("Los cuadros vacíos son meses o días sin datos (o, en la vista diaria, "
               "días en que reportaron menos de la mitad de las estaciones). "
               f"El último mes disponible solo llega hasta el {datos['fecha'].max():%d/%m/%Y}.")

# =============================================================================
# PESTAÑA 5: ANOMALÍAS
# =============================================================================
with tab_anomalias:
    st.subheader("¿Más cálido o más frío de lo normal?")
    st.markdown(
        "Una **anomalía** es la diferencia entre la temperatura de un mes y lo *normal* "
        "para ese mes. Así trabajan los climatólogos: no importa si Cartagena es más "
        "caliente que Bogotá, sino si **cada lugar** estuvo más caliente que de costumbre."
    )

    if datos["anio"].nunique() < 2:
        st.info("Elige al menos 2 años en la barra lateral para calcular anomalías.")
    else:
        # Paso 1: promedio de cada estación en cada mes.
        mensual_est = (
            datos.groupby(["codigoestacion", "departamento", "anio", "mes", "mes_fecha"])["temp_promedio"]
            .mean().reset_index()
        )
        # Paso 2: lo "normal" de cada estación para cada mes del calendario
        # (ej. el promedio de todos los eneros de Bogotá).
        normal = mensual_est.groupby(["codigoestacion", "mes"])["temp_promedio"].transform("mean")
        # Paso 3: anomalía = lo que pasó - lo normal.
        mensual_est["anomalia"] = mensual_est["temp_promedio"] - normal

        # Paso 4: promedio de las anomalías de todas las estaciones, mes a mes.
        anomalias = mensual_est.groupby("mes_fecha")["anomalia"].mean().reset_index()
        # np.where(condición, si_sí, si_no): etiqueta cada mes según su signo.
        anomalias["tipo"] = np.where(anomalias["anomalia"] >= 0,
                                     "Más cálido de lo normal", "Más frío de lo normal")

        mes_calido = anomalias.loc[anomalias["anomalia"].idxmax()]
        mes_frio = anomalias.loc[anomalias["anomalia"].idxmin()]
        c1, c2 = st.columns(2)
        c1.metric("🔥 Mes más cálido de lo normal", f"{mes_calido['mes_fecha']:%m/%Y}",
                  f"{mes_calido['anomalia']:+.2f} °C", delta_color="inverse")
        c2.metric("🧊 Mes más frío de lo normal", f"{mes_frio['mes_fecha']:%m/%Y}",
                  f"{mes_frio['anomalia']:+.2f} °C", delta_color="inverse")

        fig = px.bar(
            anomalias, x="mes_fecha", y="anomalia", color="tipo",
            color_discrete_map={"Más cálido de lo normal": COLOR_CALIDO,
                                "Más frío de lo normal": COLOR_FRIO},
            labels={"mes_fecha": "", "anomalia": "Diferencia con lo normal (°C)", "tipo": ""},
        )
        fig.update_traces(hovertemplate="%{x|%b %Y}: %{y:+.2f} °C<extra></extra>")
        fig.add_hline(y=0, line_color="#888888", line_width=1)
        fig.update_layout(legend={"orientation": "h", "y": 1.1}, bargap=0.15, margin={"t": 30})
        fig.update_xaxes(dtick="M3", tickformat="%b\n%Y")
        st.plotly_chart(fig, width="stretch")

        # --- Anomalía por departamento en un año ---
        st.subheader("¿Qué departamentos se calentaron más?")
        anios_anom = sorted(datos["anio"].unique())
        anio_anom = st.selectbox("Año a comparar", anios_anom, index=len(anios_anom) - 1)
        por_depto = (
            mensual_est[mensual_est["anio"] == anio_anom]
            .groupby("departamento")["anomalia"].mean()
            .sort_values().reset_index()
        )
        por_depto["tipo"] = np.where(por_depto["anomalia"] >= 0,
                                     "Más cálido de lo normal", "Más frío de lo normal")
        fig = px.bar(
            por_depto, x="anomalia", y="departamento", color="tipo", orientation="h",
            color_discrete_map={"Más cálido de lo normal": COLOR_CALIDO,
                                "Más frío de lo normal": COLOR_FRIO},
            labels={"anomalia": "Diferencia con lo normal (°C)", "departamento": "", "tipo": ""},
        )
        fig.update_traces(hovertemplate="%{y}: %{x:+.2f} °C<extra></extra>")
        fig.add_vline(x=0, line_color="#888888", line_width=1)
        fig.update_layout(height=max(300, 26 * len(por_depto)),
                          legend={"orientation": "h", "y": 1.05}, margin={"t": 30})
        st.plotly_chart(fig, width="stretch")

        st.caption(f"\"Lo normal\" = el promedio de {anio_desde}–{anio_hasta} para cada estación y mes. "
                   "Los climatólogos usan 30 años; con 4 años es una aproximación, pero ya "
                   "muestra qué meses se salieron de lo común.")

# =============================================================================
# PESTAÑA 6: AMPLITUD TÉRMICA
# =============================================================================
with tab_amplitud:
    st.subheader("¿Dónde cambia más la temperatura en un solo día?")
    st.markdown(
        "La **amplitud térmica** es la diferencia entre la máxima y la mínima del día. "
        "Rodeado de mar es pequeña (el agua guarda el calor y lo suelta despacio: mira "
        "San Andrés); en valles secos y en el altiplano es grande (el aire seco se "
        "calienta rápido con el sol y se enfría rápido en la noche)."
    )

    amplitud_est = (
        datos.dropna(subset=["amplitud_termica"])
        .groupby(["codigoestacion", "nombreestacion", "municipio", "departamento", "latitud", "longitud"])
        .agg(amplitud=("amplitud_termica", "mean"), temp_promedio=("temp_promedio", "mean"))
        .reset_index().round(1)
    )

    col_mapa_a, col_barras_a = st.columns([3, 2])
    with col_mapa_a:
        fig = px.scatter_map(
            amplitud_est, lat="latitud", lon="longitud", color="amplitud",
            color_continuous_scale=ESCALA_AMPLITUD, range_color=(3, 16),
            hover_name="nombreestacion",
            hover_data={"municipio": True, "departamento": True, "amplitud": ":.1f",
                        "temp_promedio": ":.1f", "latitud": False, "longitud": False},
            labels={"amplitud": "Amplitud (°C)", "temp_promedio": "Promedio (°C)",
                    "municipio": "Municipio", "departamento": "Departamento"},
            map_style="carto-positron", center={"lat": 4.0, "lon": -74.0}, zoom=4.2, height=600,
        )
        fig.update_traces(marker={"size": 10})
        fig.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0},
                          coloraxis_colorbar={"title": "°C", "thickness": 12})
        st.plotly_chart(fig, width="stretch")

    with col_barras_a:
        por_depto_a = (
            amplitud_est.groupby("departamento")["amplitud"].mean()
            .sort_values().reset_index()
        )
        fig = px.bar(
            por_depto_a, x="amplitud", y="departamento", orientation="h",
            labels={"amplitud": "Amplitud promedio (°C)", "departamento": ""},
            color_discrete_sequence=[COLOR_FRIO],
        )
        fig.update_traces(hovertemplate="%{y}: %{x:.1f} °C<extra></extra>")
        fig.update_layout(height=600, margin={"t": 10})
        st.plotly_chart(fig, width="stretch")

# =============================================================================
# PESTAÑA 7: RÉCORDS
# =============================================================================
with tab_records:
    st.subheader("Récords del período")

    con_max = datos.dropna(subset=["temp_max"])
    con_min = datos.dropna(subset=["temp_min"])
    con_amp = datos.dropna(subset=["amplitud_termica"])

    record_calor = con_max.loc[con_max["temp_max"].idxmax()]
    record_frio = con_min.loc[con_min["temp_min"].idxmin()]
    record_amp = con_amp.loc[con_amp["amplitud_termica"].idxmax()]
    # Día más caluroso "del país": promedio de todas las estaciones ese día.
    por_dia = datos.groupby("fecha")["temp_promedio"].mean()
    dia_pais = por_dia.idxmax()

    r1, r2, r3, r4 = st.columns(4)
    r1.metric("🔥 Temperatura más alta", f"{record_calor['temp_max']:.1f} °C",
              help=f"{record_calor['estacion']}, {record_calor['fecha']:%d/%m/%Y}")
    r1.caption(f"{record_calor['nombreestacion']} · {record_calor['fecha']:%d/%m/%Y}")
    r2.metric("🧊 Temperatura más baja", f"{record_frio['temp_min']:.1f} °C",
              help=f"{record_frio['estacion']}, {record_frio['fecha']:%d/%m/%Y}")
    r2.caption(f"{record_frio['nombreestacion']} · {record_frio['fecha']:%d/%m/%Y}")
    r3.metric("🎢 Mayor cambio en un día", f"{record_amp['amplitud_termica']:.1f} °C",
              help=f"{record_amp['estacion']}: de {record_amp['temp_min']:.1f} a {record_amp['temp_max']:.1f} °C")
    r3.caption(f"{record_amp['nombreestacion']} · {record_amp['fecha']:%d/%m/%Y}")
    r4.metric("🇨🇴 Día más caluroso del país", f"{por_dia.max():.1f} °C",
              help="Promedio de todas las estaciones filtradas ese día.")
    r4.caption(f"{dia_pais:%d/%m/%Y}")

    # Top 10: el mejor día de CADA estación (si no, una sola estación muy
    # caliente llenaría toda la lista).
    def top_estaciones(df, columna, mayores=True, n=10):
        if mayores:
            idx = df.groupby("codigoestacion")[columna].idxmax()   # fila del máximo de cada estación
        else:
            idx = df.groupby("codigoestacion")[columna].idxmin()   # fila del mínimo de cada estación
        mejores = df.loc[idx].sort_values(columna, ascending=not mayores).head(n)
        return mejores[["nombreestacion", "departamento", "fecha", columna]]

    formato_records = {
        "nombreestacion": st.column_config.TextColumn("Estación"),
        "municipio": st.column_config.TextColumn("Municipio"),
        "departamento": st.column_config.TextColumn("Departamento"),
        "fecha": st.column_config.DateColumn("Fecha", format="DD/MM/YYYY"),
        "temp_max": st.column_config.NumberColumn("Máxima (°C)", format="%.1f"),
        "temp_min": st.column_config.NumberColumn("Mínima (°C)", format="%.1f"),
    }
    t1, t2 = st.columns(2)
    with t1:
        st.markdown("**🔥 Las 10 estaciones con el día más caliente**")
        st.dataframe(top_estaciones(con_max, "temp_max"), column_config=formato_records,
                     hide_index=True, width="stretch")
    with t2:
        st.markdown("**🧊 Las 10 estaciones con la noche más fría**")
        st.dataframe(top_estaciones(con_min, "temp_min", mayores=False), column_config=formato_records,
                     hide_index=True, width="stretch")

    # Récord de cada departamento.
    st.markdown("**🗺️ Récords por departamento**")
    fila_max = con_max.loc[con_max.groupby("departamento")["temp_max"].idxmax()]
    fila_min = con_min.loc[con_min.groupby("departamento")["temp_min"].idxmin()]
    por_depto_r = pd.DataFrame({
        "Departamento": fila_max["departamento"].values,
        "Máxima (°C)": fila_max["temp_max"].values,
        "Dónde (máxima)": (fila_max["nombreestacion"] + " · " + fila_max["fecha"].dt.strftime("%d/%m/%Y")).values,
    }).merge(
        pd.DataFrame({
            "Departamento": fila_min["departamento"].values,
            "Mínima (°C)": fila_min["temp_min"].values,
            "Dónde (mínima)": (fila_min["nombreestacion"] + " · " + fila_min["fecha"].dt.strftime("%d/%m/%Y")).values,
        }),
        on="Departamento", how="outer",
    ).sort_values("Máxima (°C)", ascending=False)
    st.dataframe(
        por_depto_r, hide_index=True, width="stretch",
        height=35 * (len(por_depto_r) + 1) + 3,   # alto suficiente para ver todas las filas sin desplazarse
        column_config={"Máxima (°C)": st.column_config.NumberColumn(format="%.1f"),
                       "Mínima (°C)": st.column_config.NumberColumn(format="%.1f")},
    )
