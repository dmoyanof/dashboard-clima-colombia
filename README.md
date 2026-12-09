# 🌡️ Temperatura en Colombia — Dashboard IDEAM 2023–2026

Dashboard interactivo hecho con **Python, pandas, Plotly y Streamlit** que analiza casi cuatro años de temperatura registrada por más de 500 estaciones meteorológicas del IDEAM.

**👉 [Ver la app en vivo](#)** <!-- Reemplaza "#" por el enlace de Streamlit Cloud -->

## ¿Qué se puede explorar?

| Pestaña | Pregunta que responde |
|---|---|
| 🗺️ **Mapa** | ¿Qué tan caliente es cada lugar del país, en promedio o en un mes concreto? |
| 📈 **Tendencia** | ¿Colombia se está calentando? ¿Cómo se compara cada año con el anterior? |
| ⚔️ **Duelo de estaciones** | ¿En qué se diferencian Bogotá, Cartagena y Medellín (o cualquier estación)? |
| 🔥 **Calendario de calor** | ¿Qué meses y días se salieron de lo común? |
| 📊 **Anomalías** | ¿Cada mes fue más cálido o más frío de lo normal? ¿Qué departamentos se calentaron más? |
| 🌡️ **Amplitud térmica** | ¿Dónde cambia más la temperatura entre el día y la noche? |
| 🏆 **Récords** | ¿Dónde y cuándo se registraron los extremos? |

## Lo que muestran los datos

- **2026 es el año más cálido** de la serie (+0.71 °C sobre 2025), con un segundo semestre claramente por encima de lo normal.
- Entre **mediados de 2023 y comienzos de 2024** hubo un período cálido, que coincide con el fenómeno de El Niño de esos años; **2025** fue más fresco que lo normal.
- La **amplitud térmica** es mínima en San Andrés (rodeado de mar) y máxima en valles secos y en el altiplano boyacense, donde hay heladas de casi 0 °C con tardes de más de 25 °C.

## Datos

- **Fuente:** [Temperatura Ambiente del Aire — IDEAM](https://www.datos.gov.co/d/sbwg-7ju4), Portal de Datos Abiertos de Colombia.
- **Período:** 1 de enero de 2023 a 7 de diciembre de 2026.
- **Granularidad:** un resumen diario por estación (promedio, mínima y máxima), calculado por la API a partir de las lecturas cada pocos minutos.

### Limpieza aplicada

Los datos crudos traen errores de sensor y textos inconsistentes. `limpiar_datos.py`:

1. Unifica los nombres de departamentos (~70 escrituras distintas → 32) y de estaciones.
2. Descarta días con menos de 12 lecturas o con valores imposibles (promedio > 35 °C, máxima > 45 °C).
3. Elimina picos falsos: extremos muy alejados del promedio del día o de lo normal para esa estación, y lecturas de "0 °C" que en realidad son "sin dato".
4. Excluye estaciones con error constante (ver `ESTACIONES_EXCLUIDAS`).

**Comparación justa entre años:** la cantidad de estaciones activas varía mucho entre años (de ~85 a ~380). Por eso, por defecto la app usa solo las estaciones con datos en todos los años seleccionados.

## Ejecutarlo en tu computador

```bash
# 1. Crear y activar un entorno virtual
python3 -m venv .venv
source .venv/bin/activate          # En Windows: .venv\Scripts\activate

# 2. Instalar las librerías
pip install -r requirements.txt

# 3. Abrir la app (los datos limpios ya vienen incluidos)
streamlit run app.py
```

Para **actualizar los datos** con lo más reciente del IDEAM:

```bash
python descargar_datos.py   # ~10 minutos la primera vez
python limpiar_datos.py
```

## Estructura del proyecto

```
├── app.py                  # La app de Streamlit
├── descargar_datos.py      # Descarga el resumen diario desde datos.gov.co
├── limpiar_datos.py        # Limpia y unifica los datos
├── requirements.txt        # Librerías necesarias
└── data/
    └── datos_limpios.csv   # Datos listos para la app
```
