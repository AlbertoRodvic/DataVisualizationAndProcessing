import pandas as pd
import plotly.express as px
import streamlit as st



# ANALISIS 1: VENTANAS DE PARTIDOS
# Cargamos los excel generados en el bloque 1
partidos = pd.read_excel("partidosWC26.xlsx")
eventos = pd.read_excel("eventosWC26.xlsx")

# Cargamos el Excel de jugadores generado en el bloque 1
jugadores = pd.read_excel("jugadoresWC2026.xlsx")

# Nos aseguramos de que las columnas numéricas tengan el tipo correcto
columnas_numericas = [
    'valor_mercado', 'calificacion_media', 'partidos_jugados',
    'minutos_jugados', 'goles', 'asistencias',
    'tarjetas_amarillas', 'tarjetas_rojas', 'goles_concedidos'
]

for columna in columnas_numericas:
    jugadores[columna] = pd.to_numeric(
        jugadores[columna], errors='coerce'
    )

# Unimos los eventos con sus partidos para saber la ronda y las selecciones
datos = pd.merge(
    eventos,
    partidos[['index_partido', 'ronda', 'seleccion_local', 'seleccion_visitante']],
    on='index_partido',
    how='left'
)

# Creamos la ventana principal de Streamlit
st.set_page_config(page_title="Mundial 2026", layout="wide")
st.title("Mundial 2026")
st.header("Análisis 1: Ventanas de partidos")

# Creamos tres pestañas, una para cada ejercicio
tab1, tab2, tab3 = st.tabs([
    "Eventos por partido",
    "Mapa de calor",
    "Eventos por selección"
])


# EJERCICIO 1: EVENTOS DE UN PARTIDO
with tab1:
    st.subheader("Eventos de un partido")

    # Creamos una etiqueta para identificar fácilmente cada partido
    partidos['nombre_partido'] = (
        partidos['seleccion_local'] + " vs " +
        partidos['seleccion_visitante'] + " (" +
        partidos['index_partido'].astype(str) + ")"
    )

    # Permitimos escoger un partido
    partido_elegido = st.selectbox(
        "Selecciona un partido",
        partidos['nombre_partido']
    )

    # Buscamos el índice del partido seleccionado
    indice = partidos.loc[
        partidos['nombre_partido'] == partido_elegido,
        'index_partido'
    ].iloc[0]

    # Filtramos únicamente los eventos de ese partido
    eventos_partido = datos[
        datos['index_partido'] == indice
    ].copy()

    # Ordenamos los eventos por minuto
    eventos_partido = eventos_partido.sort_values('minuto_evento')

    # Cada evento tendrá una barra de altura 1
    eventos_partido['cantidad'] = 1

    # Creamos el gráfico de barras con Plotly
    fig1 = px.bar(
        eventos_partido,
        x='minuto_evento',
        y='cantidad',
        color='tipo_evento',
        hover_data=['nombre_jugador', 'minuto_evento', 'tipo_evento'],
        labels={
            'minuto_evento': 'Minuto del partido',
            'cantidad': 'Número de eventos',
            'tipo_evento': 'Tipo de evento',
            'nombre_jugador': 'Jugador'
        },
        title=partido_elegido
    )

    fig1.update_layout(barmode='stack')
    st.plotly_chart(fig1, use_container_width=True)



# EJERCICIO 2: MAPA DE CALOR DE EVENTOS
with tab2:
    st.subheader("Distribución temporal de los eventos")

    # Permitimos filtrar por tipo de evento y ronda
    tipos = st.multiselect(
        "Selecciona los tipos de evento",
        sorted(datos['tipo_evento'].dropna().unique()),
        default=sorted(datos['tipo_evento'].dropna().unique())
    )

    rondas = st.multiselect(
        "Selecciona las rondas",
        sorted(datos['ronda'].dropna().unique()),
        default=sorted(datos['ronda'].dropna().unique())
    )

    # Filtramos los datos utilizando las dos condiciones
    eventos_filtrados = datos[
        datos['tipo_evento'].isin(tipos) &
        datos['ronda'].isin(rondas)
    ].copy()

    # Dividimos el partido en intervalos de 15 minutos
    limites = list(range(0, 136, 15))

    etiquetas = [
        "0-15", "16-30", "31-45",
        "46-60", "61-75", "76-90",
        "91-105", "106-120", "121-135"
    ]

    eventos_filtrados['intervalo'] = pd.cut(
        eventos_filtrados['minuto_evento'],
        bins=limites,
        labels=etiquetas,
        include_lowest=True
    )

    # Contamos los eventos de cada tipo en cada intervalo
    tabla = eventos_filtrados.pivot_table(
        index='tipo_evento',
        columns='intervalo',
        values='index_partido',
        aggfunc='count',
        fill_value=0,
        observed=False
    )

    # Generamos el mapa de calor
    if not tabla.empty:
        fig2 = px.imshow(
            tabla,
            text_auto=True,
            color_continuous_scale='YlOrRd',
            labels={
                'x': 'Minutos',
                'y': 'Tipo de evento',
                'color': 'Número de eventos'
            },
            title="Distribución de eventos por intervalo"
        )

        st.plotly_chart(fig2, use_container_width=True)
    else:
        st.info("No hay eventos para los filtros seleccionados.")

    # Calculamos los goles en las distintas partes del partido
    goles = eventos_filtrados[
        eventos_filtrados['tipo_evento'] == 'Goal'
    ]

    primera_parte = goles[
        goles['minuto_evento'] <= 45
    ].shape[0]

    segunda_parte = goles[
        (goles['minuto_evento'] > 45) &
        (goles['minuto_evento'] <= 90)
    ].shape[0]

    tiempo_adicional = goles[
        goles['minuto_evento'] > 90
    ].shape[0]

    st.write("Goles entre los minutos 0 y 45:", primera_parte)
    st.write("Goles entre los minutos 46 y 90:", segunda_parte)
    st.write("Goles después del minuto 90:", tiempo_adicional)

    # Obtenemos el intervalo con mayor número de goles
    goles_intervalo = goles.groupby(
        'intervalo', observed=False
    ).size()

    if len(goles) > 0:
        st.write(
            "Intervalo con más goles:",
            goles_intervalo.idxmax()
        )



# EJERCICIO 3: EVENTOS A FAVOR Y EN CONTRA POR SELECCION
with tab3:
    st.subheader("Distribución de eventos por selección")

    # Obtenemos todas las selecciones participantes
    selecciones = sorted(
        pd.concat([
            partidos['seleccion_local'],
            partidos['seleccion_visitante']
        ]).dropna().unique()
    )

    # Permitimos seleccionar una selección
    seleccion = st.selectbox(
        "Selecciona una selección",
        selecciones
    )

    # Buscamos todos los partidos disputados por esa selección
    partidos_seleccion = partidos[
        (partidos['seleccion_local'] == seleccion) |
        (partidos['seleccion_visitante'] == seleccion)
    ]

    # Nos quedamos con los eventos de esos partidos
    eventos_seleccion = eventos[
        eventos['index_partido'].isin(
            partidos_seleccion['index_partido']
        )
    ].copy()

    # Distinguimos los eventos propios de los del rival
    eventos_seleccion['sentido'] = 'En contra'

    eventos_seleccion.loc[
        eventos_seleccion['seleccion_evento'] == seleccion,
        'sentido'
    ] = 'A favor'

    # Contamos los eventos de cada tipo y sentido
    resumen = eventos_seleccion.groupby(
        ['tipo_evento', 'sentido']
    ).size().reset_index(name='cantidad')

    # Creamos una etiqueta que indique el tipo y el sentido
    resumen['evento'] = (
        resumen['tipo_evento'] + ' - ' + resumen['sentido']
    )

    # Construimos el gráfico circular
    if not resumen.empty:
        fig3 = px.pie(
            resumen,
            names='evento',
            values='cantidad',
            color='sentido',
            title="Eventos de " + seleccion,
            hover_data=['tipo_evento', 'sentido', 'cantidad']
        )

        st.plotly_chart(fig3, use_container_width=True)
    else:
        st.info("No hay eventos para esta selección.")

    # Mostramos también la tabla de cantidades exactas
    st.write("Resumen de eventos:")
    st.dataframe(resumen)