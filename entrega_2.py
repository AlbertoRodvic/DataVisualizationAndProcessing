import pandas as pd
import plotly.express as px
import streamlit as st





# ANALISIS 1: VENTANAS DE PARTIDOS
# Cargamos los excel generados en el bloque 1
partidos = pd.read_excel("partidosWC26.xlsx")
eventos = pd.read_excel("eventosWC26.xlsx")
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
datos = pd.merge(eventos, partidos[['index_partido', 'ronda', 'seleccion_local', 'seleccion_visitante']],on='index_partido',how='left')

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
        partidos['ronda'] + ")"
    )

    # Permitimos escoger un partido
    partido_elegido = st.selectbox("Elige un partido", partidos['nombre_partido'])

    # Buscamos el índice del partido seleccionado
    indice = partidos.loc[
        partidos['nombre_partido'] == partido_elegido,
        'index_partido'].iloc[0]

    # Nos quedamos sólo con los eventos del partido que se ha seleccionado
    eventos_partido = datos[
        datos['index_partido'] == indice].copy()

    # Ordenamos los eventos por minuto
    eventos_partido = eventos_partido.sort_values('minuto_evento')

    # Cada evento va a tener una altura 1
    eventos_partido['cantidad'] = 1

    # Creamos el gráfico de barras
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

    # Usamos multiselect para poder filtrar por tipo de evento y por las rondas
    tipos = st.multiselect(
        "Selecciona los tipos de eventos",
        sorted(datos['tipo_evento'].dropna().unique()),
        default=sorted(datos['tipo_evento'].dropna().unique()))

    rondas = st.multiselect(
        "Selecciona las rondas",
        sorted(datos['ronda'].dropna().unique()),
        default=sorted(datos['ronda'].dropna().unique()))

    # Filtramos los datos utilizando los tipos de eventos y rondas seleccionadas
    eventos_filtrados = datos[
        datos['tipo_evento'].isin(tipos) &
        datos['ronda'].isin(rondas)
    ].copy()

    # Dividimos el partido en intervalos de 15 minutos y creamos etiquetas para luego cuando pintemos
    limites = list(range(0, 136, 15))

    etiquetas = [
        "0-15", "16-30", "31-45",
        "46-60", "61-75", "76-90",
        "91-105", "106-120", "121-135"]

    eventos_filtrados['intervalo'] = pd.cut(
        eventos_filtrados['minuto_evento'],
        bins=limites,
        labels=etiquetas,
        include_lowest=True)

    # Contamos los eventos de cada tipo en cada intervalo
    tabla = eventos_filtrados.pivot_table(
        index='tipo_evento',
        columns='intervalo',
        values='index_partido',
        aggfunc='count',
        fill_value=0,
        observed=False)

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
        eventos_filtrados['tipo_evento'] == 'Goal']

    primera_parte = goles[
        goles['minuto_evento'] <= 45].shape[0]

    segunda_parte = goles[
        (goles['minuto_evento'] > 45) &
        (goles['minuto_evento'] <= 90)].shape[0]

    tiempo_adicional = goles[
        goles['minuto_evento'] > 90].shape[0]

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
        "Elige una selección",
        selecciones
    )

    # Buscamos todos los partidos disputados por esa selección
    partidos_seleccion = partidos[
        (partidos['seleccion_local'] == seleccion) |
        (partidos['seleccion_visitante'] == seleccion)]

    # Nos quedamos con los eventos de esos partidos
    eventos_seleccion = eventos[
        eventos['index_partido'].isin(
            partidos_seleccion['index_partido']
        )].copy()

    # Distinguimos los eventos de la selección elegida de los otros, para ver qué es a favor y qué en contra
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
        resumen['tipo_evento'] + ' - ' + resumen['sentido'])

    # Construimos el gráfico circular
    if not resumen.empty:
        fig3 = px.pie(
            resumen,
            names='evento',
            values='cantidad',
            color='evento',
            color_discrete_map={
                'Goal - A favor': '#14532d',
                'Assist - A favor': '#4ade80',
                'Yellow Card - A favor': '#bbf7d0',
                'Red Card - A favor': '#15803d',
                'VAR Review - A favor': '#60a5fa',
                'Goal - En contra': '#7f1d1d',
                'Assist - En contra': '#f87171',
                'Yellow Card - En contra': '#fecaca',
                'Red Card - En contra': '#b91c1c',
                'VAR Review - En contra': '#60a5fa'
            },
            title="Eventos de " + seleccion,
            hover_data=['tipo_evento', 'sentido', 'cantidad']
        )

        st.plotly_chart(fig3, use_container_width=True)
    else:
        st.info("No hay eventos para esta selección.")

    # Mostramos también la tabla de cantidades exactas
    st.write("Resumen de eventos:")
    st.dataframe(resumen)


st.header("Análisis 2: Rendimiento de jugadores clave")

# Creamos tres pestañas, una para cada ejercicio
tab4, tab5, tab6 = st.tabs([
    "Valor de Mercado vs Calificación Media",
    "Top 15 jugadores",
    "Minutos Jugados - Calificación Media - Valor de Mercado"
])



# EJERCICIO 4: VALOR DE MERCADO vs CALIFICACION MEDIA
with tab4:
    st.subheader("Valor de Mercado vs Calificación Media")

    # Nos quedamos con los jugadores que hayan jugado al menos 180 mins
    jugadores_180 = jugadores[jugadores['minutos_jugados'] >= 180].copy()

    # Permitimos filtrar por Selección, Partidos Jugados ó Posición
    seleccion = st.selectbox(
        "Elige una selección",
        ['Todas'] + sorted(jugadores_180['seleccion_nacional'].dropna().unique()),
        key='seleccion4')

    posicion = st.selectbox(
        "Elige una posición",
        ['Todas'] + sorted(jugadores_180['posicion'].dropna().unique()),
        key='posicion4')

    partidos_jugados = st.selectbox(
        "Selecciona el número de partidos jugados",
        ['Todos'] + sorted(jugadores_180['partidos_jugados'].dropna().unique().tolist()))

    # Aplicamos los filtros
    jugadores_filtrados = jugadores_180.copy()
    
    if seleccion != 'Todas':
        jugadores_filtrados = jugadores_filtrados[
            jugadores_filtrados['seleccion_nacional'] == seleccion]

    if posicion != 'Todas':
        jugadores_filtrados = jugadores_filtrados[
            jugadores_filtrados['posicion'] == posicion]

    if partidos_jugados != 'Todos':
        jugadores_filtrados = jugadores_filtrados[
            jugadores_filtrados['partidos_jugados'] == partidos_jugados]

    # Eliminamos los nulos y nos quedamos con los dos subsets que nos interesan, el valor y calificación
    jugadores_filtrados = jugadores_filtrados.dropna(
            subset=['valor_mercado', 'calificacion_media'])

    if not jugadores_filtrados.empty:
        fig4 = px.scatter(
            jugadores_filtrados,
            x='valor_mercado',
            y='calificacion_media',
            color='posicion',
            hover_name='nombre_jugador',
            hover_data=['seleccion_nacional', 'partidos_jugados'],
            labels={
                'valor_mercado': 'Valor de mercado',
                'calificacion_media': 'Calificación media',
                'posicion': 'Posición'
            },
            title="Valor de mercado vs Calificación media")

        st.plotly_chart(fig4, use_container_width=True)

        correlacion = jugadores_filtrados[
                    ['valor_mercado', 'calificacion_media']
                ].corr().iloc[0, 1]
        
        st.write("Correlación (Valor Mercado vs Calificación Media):", round(correlacion, 3))

    else:
        st.info("No hay jugadores con los filtros seleccionados.")



# EJERCICIO 5: TOP 15 JUGADORES
with tab5:
    st.subheader("Ranking de rendimiento de jugadores")

    # Nos quedamos con los jugadores que hayan jugado más de 0 minutos
    rendimiento = jugadores[jugadores['minutos_jugados'] > 0].copy()

    # Calculamos las métricas / minuto y añadimos la métrica agregada que pondera todas
    rendimiento['goles_minuto'] = (rendimiento['goles'] / rendimiento['minutos_jugados'])

    rendimiento['goles_asistencias_minuto'] = ((rendimiento['goles'] + rendimiento['asistencias'])/ rendimiento['minutos_jugados'])

    rendimiento['asistencias_minuto'] = (rendimiento['asistencias'] / rendimiento['minutos_jugados'])

    rendimiento['goles_concedidos_minuto'] = (rendimiento['goles_concedidos'] / rendimiento['minutos_jugados'])

    rendimiento['amarillas_minuto'] = (rendimiento['tarjetas_amarillas'] / rendimiento['minutos_jugados'])

    rendimiento['rojas_minuto'] = (rendimiento['tarjetas_rojas'] / rendimiento['minutos_jugados'])

    rendimiento['metrica_ponderada'] = (
            5 * rendimiento['goles'].fillna(0)
            + 3 * rendimiento['asistencias'].fillna(0)
            - rendimiento['tarjetas_amarillas'].fillna(0)
            - 5 * rendimiento['tarjetas_rojas'].fillna(0)
            - 3 * rendimiento['goles_concedidos'].fillna(0)) / rendimiento['minutos_jugados'] * 90

    # Creamos el ranking del valor de mercado
    jugadores['ranking_mercado'] = jugadores['valor_mercado'].rank(
        ascending=False, method='min')

    rendimiento = pd.merge(
        rendimiento,
        jugadores[['nombre_jugador', 'ranking_mercado']],
        on='nombre_jugador',
        how='left')

    # Permitimos escoger las métricas

    metricas = [
            'goles_minuto',
            'goles_asistencias_minuto',
            'asistencias_minuto',
            'goles_concedidos_minuto',
            'amarillas_minuto',
            'rojas_minuto',
            'metrica_ponderada']

    metrica = st.selectbox(
            "Selecciona una métrica",
            metricas)

    # Si se elige la métrica de goles concedidos, nos quedamos con los porteros solo obviamente
    if metrica == 'goles_concedidos_minuto':
            rendimiento_filtrado = rendimiento[
                rendimiento['posicion'] == 'portero'].copy()
    else:
        rendimiento_filtrado = rendimiento.copy()

    # Para tarjetas y goles concedidos, menor valor es mejor
    menos_tarjetas_goles_concedidos = metrica in ['goles_concedidos_minuto','amarillas_minuto','rojas_minuto']

    # Ordenamos y nos quedamos con los 15 mejores jugadores
    top15 = rendimiento_filtrado.dropna(subset=[metrica])

    top15 = top15.sort_values(
        metrica, ascending=menos_tarjetas_goles_concedidos).head(15)

    # Creamos el gráfico de barras
    fig5 = px.bar(
        top15,
        x='nombre_jugador',
        y=metrica,
        color='posicion',
        hover_data=['seleccion_nacional', 'ranking_mercado', 'valor_mercado'],
        labels={
            'nombre_jugador': 'Jugador',
            'posicion': 'Posición',
            'ranking_mercado': 'Ranking valor de mercado',
            'valor_mercado': 'Valor de mercado'
        },
        title="Top 15 jugadores: " + metrica
    )

    st.plotly_chart(fig5, use_container_width=True)



# EJERCICIO 6: GRAFICO DE BURBUJAS
with tab6:
    st.subheader("Minutos jugados, calificación y valor de mercado")

    # Creamos los filtros por selección y posición
    seleccion = st.selectbox(
        "Selecciona una selección",
        ['Todas'] + sorted(jugadores['seleccion_nacional'].dropna().unique()),
        key='seleccion6')

    posicion = st.selectbox(
        "Selecciona una posición",
        ['Todas'] + sorted(jugadores['posicion'].dropna().unique()),
        key='posicion6')

    # Nos quedamos con los jugadores que hayan disputado minutos
    burbujas = jugadores[jugadores['minutos_jugados'] > 0].copy()

    # Aplicamos los filtros seleccionados
    if seleccion != 'Todas':
        burbujas = burbujas[burbujas['seleccion_nacional'] == seleccion]

    if posicion != 'Todas':
        burbujas = burbujas[burbujas['posicion'] == posicion]

    # Vamos a marcar aquellos que hayan marcado para luego pintarlos de un color específico
    burbujas['ha_marcado'] = 'No ha marcado'

    burbujas.loc[burbujas['goles'] > 0, 'ha_marcado'] = 'Ha marcado'

    # Borramos los NaN
    burbujas = burbujas.dropna(subset=['minutos_jugados', 'calificacion_media', 'valor_mercado'])

    if not burbujas.empty:
        fig6 = px.scatter(
            burbujas,
            x='minutos_jugados',
            y='calificacion_media',
            size='valor_mercado',
            color='ha_marcado',
            hover_name='nombre_jugador',
            hover_data=['seleccion_nacional', 'posicion', 'valor_mercado'],
            size_max=40,
            opacity=0.7,
            labels={
                'minutos_jugados': 'Minutos jugados',
                'calificacion_media': 'Calificación media',
                'valor_mercado': 'Valor de mercado',
                'ha_marcado': '¿Ha marcado?'
            },
            title="Rendimiento y valor de mercado"
        )

        st.plotly_chart(fig6, use_container_width=True)

    else:
        st.info("No hay jugadores con los filtros seleccionados.")





# ANALISIS 3: IMPACTO ARBITRAL
st.header("Análisis 3: Impacto arbitral")

# Unimos los eventos con la información de sus partidos
datos_arbitros = pd.merge(
    eventos,
    partidos[['index_partido', 'ronda', 'arbitro_partido',
              'seleccion_local', 'seleccion_visitante']],
    on='index_partido',
    how='left'
)

# Creamos las dos pestañas del análisis
tab7, tab8 = st.tabs([
    "Tarjetas por ronda",
    "Índice de intervención arbitral"
])



# EJERCICIO 7: DISTRIBUCION DE TARJETAS POR RONDA
with tab7:
    st.subheader("Número de tarjetas por partido y ronda")

    # Nos quedamos únicamente con las tarjetas amarillas y rojas
    tarjetas = datos_arbitros[
        datos_arbitros['tipo_evento'].isin(['Yellow Card', 'Red Card'])
    ].copy()

    # Contamos las tarjetas de cada partido
    tarjetas_partido = tarjetas.groupby(
        'index_partido'
    ).size().reset_index(name='numero_tarjetas')

    # Unimos el resultado con los partidos para conocer su ronda
    resumen_tarjetas = pd.merge(
        partidos[['index_partido', 'ronda',
                  'seleccion_local', 'seleccion_visitante']],
        tarjetas_partido,
        on='index_partido',
        how='left'
    )

    # Los partidos sin tarjetas tienen un total de cero
    resumen_tarjetas['numero_tarjetas'] = (
        resumen_tarjetas['numero_tarjetas'].fillna(0)
    )

    # Creamos una etiqueta para identificar cada partido
    resumen_tarjetas['partido'] = (
        resumen_tarjetas['seleccion_local'] + " vs " +
        resumen_tarjetas['seleccion_visitante']
    )

    # Creamos el diagrama de caja
    fig7 = px.box(
        resumen_tarjetas,
        x='ronda',
        y='numero_tarjetas',
        color='ronda',
        points='all',
        hover_data=['partido', 'index_partido'],
        labels={
            'ronda': 'Ronda del Mundial',
            'numero_tarjetas': 'Número de tarjetas',
            'partido': 'Partido'
        },
        title="Distribución de tarjetas por ronda"
    )

    st.plotly_chart(fig7, use_container_width=True)



# EJERCICIO 8: INDICE DE INTERVENCION ARBITRAL
with tab8:
    st.subheader("Índice de intervención arbitral")

    # Definimos la puntuación asociada a cada evento
    puntos_eventos = {
        'Yellow Card': 1,
        'Red Card': 3,
        'VAR Review': 1,
        'Goal': 0.2
    }

    # Asignamos los puntos correspondientes a cada evento
    # Los eventos no incluidos en el índice reciben cero puntos
    datos_arbitros['puntos'] = (
        datos_arbitros['tipo_evento'].map(puntos_eventos).fillna(0)
    )

    # Sumamos los puntos de todos los eventos de cada partido
    indice_partido = datos_arbitros.groupby(
        'index_partido'
    )['puntos'].sum().reset_index(name='indice_intervencion')

    # Unimos el índice con los datos de todos los partidos
    indice_partido = pd.merge(
        partidos[['index_partido', 'ronda', 'arbitro_partido',
                  'seleccion_local', 'seleccion_visitante']],
        indice_partido,
        on='index_partido',
        how='left'
    )

    indice_partido['indice_intervencion'] = (
        indice_partido['indice_intervencion'].fillna(0)
    )

    # Creamos una etiqueta para identificar cada partido
    indice_partido['partido'] = (
        indice_partido['seleccion_local'] + " vs " +
        indice_partido['seleccion_visitante']
    )

    # Permitimos filtrar por ronda y selección
    ronda = st.selectbox(
        "Selecciona una ronda",
        ['Todas'] + sorted(indice_partido['ronda'].dropna().unique()),
        key='ronda8'
    )

    seleccion = st.selectbox(
        "Selecciona una selección",
        ['Todas'] + sorted(
            pd.concat([
                partidos['seleccion_local'],
                partidos['seleccion_visitante']
            ]).dropna().unique()
        ),
        key='seleccion8'
    )

    # Aplicamos los filtros
    indice_filtrado = indice_partido.copy()

    if ronda != 'Todas':
        indice_filtrado = indice_filtrado[
            indice_filtrado['ronda'] == ronda
        ]

    if seleccion != 'Todas':
        indice_filtrado = indice_filtrado[
            (indice_filtrado['seleccion_local'] == seleccion) |
            (indice_filtrado['seleccion_visitante'] == seleccion)
        ]

    if not indice_filtrado.empty:

        # Calculamos la media del índice para cada árbitro
        medias_arbitros = indice_filtrado.groupby(
            'arbitro_partido'
        )['indice_intervencion'].mean().reset_index()

        # Identificamos los puntos individuales y las medias
        indice_filtrado['tipo'] = 'Partido'
        medias_arbitros['tipo'] = 'Media'

        # Unimos ambas tablas para representarlas en el mismo gráfico
        grafico_arbitros = pd.concat(
            [indice_filtrado, medias_arbitros],
            ignore_index=True
        )

        # Representamos los partidos y la media de cada árbitro
        fig8 = px.scatter(
            grafico_arbitros,
            x='indice_intervencion',
            y='arbitro_partido',
            color='tipo',
            symbol='tipo',
            hover_data=['partido', 'ronda'],
            labels={
                'indice_intervencion': 'Índice de intervención',
                'arbitro_partido': 'Árbitro',
                'tipo': 'Dato'
            },
            title="Índice de intervención por árbitro"
        )

        st.plotly_chart(fig8, use_container_width=True)

        # Ordenamos las medias de menor a mayor intervención
        medias_arbitros = medias_arbitros.sort_values(
            'indice_intervencion'
        )

        st.write("Media del índice de intervención por árbitro:")
        st.dataframe(medias_arbitros)

        # Identificamos los árbitros con menor y mayor índice medio
        st.write(
            "Árbitro con menor índice medio:",
            medias_arbitros.iloc[0]['arbitro_partido']
        )

        st.write(
            "Árbitro con mayor índice medio:",
            medias_arbitros.iloc[-1]['arbitro_partido']
        )

    else:
        st.info("No hay partidos con los filtros seleccionados.")