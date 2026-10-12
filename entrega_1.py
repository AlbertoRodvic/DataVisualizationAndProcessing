import pandas as pd
import re
from sklearn.linear_model import LinearRegression
from IPython.display import display



# CREAR EL DF DE PARTIDOS

# Nos creamos la primera variable, partidos, por lo que cargamos los csv que nos afectan
df_matches = pd.read_csv("Datasets de Trabajo-20261001/matches_mundial2026.csv", sep=";") # lista de partidos
df_stages = pd.read_csv("Datasets de Trabajo-20261001/tournament_stages.csv", sep=",") # nombre rondas y fases
df_venues = pd.read_csv("Datasets de Trabajo-20261001/worldcup_venues.csv", sep=";") # nombre estadios, ciudades y paises
df_teams = pd.read_csv("Datasets de Trabajo-20261001/2026nationalteams.csv", sep=",") # nombre de selecciones
df_referees = pd.read_csv("Datasets de Trabajo-20261001/index_referees.csv", sep=";") # nombre de árbitros

# quitamos los posibles espacios en blanco de las cabeceras
for df in [df_matches, df_stages, df_venues, df_teams, df_referees]:
    df.columns = df.columns.str.replace('\ufeff', '').str.strip()

# Realizamos una exploración inicial: contenido, tamaño y tipos de datos
for nombre, df in [('Partidos', df_matches), ('Ronda / fase', df_stages),('Selecciones', df_teams), ('Estadios, ciudades (países)', df_venues), ('Arbitros', df_referees)]:
    print(nombre)
    print("Filas y columnas:", df.shape)
    display(df.head())
    df.info()

# Quitamos los duplicados en los df de las columnas que nos interesan para luego
df_stages = df_stages.drop_duplicates(subset=['stage_id'])
df_venues = df_venues.drop_duplicates(subset=['venue_id'])
df_teams = df_teams.drop_duplicates(subset=['team_id'])
df_referees = df_referees.iloc[:, [0, 1]].drop_duplicates(subset=['referee_id'])
df_matches = df_matches.drop_duplicates(subset=['match_id'])


# Ahora vamos a unir toda la información en nuestra variable partidos:
partidos = pd.merge(df_matches, df_stages[['stage_id', 'stage_name']], on='stage_id', how='left')
partidos = pd.merge(partidos, df_venues[['venue_id', 'stadium_name', 'city', 'country']], on='venue_id', how='left')
#seleccion_local
partidos = pd.merge(partidos, df_teams[['team_id','team_name']],left_on='home_team_id',right_on='team_id', how='left') 
partidos = partidos.rename(columns={'team_name': 'seleccion_local'})

#seleccion_visitante
partidos = pd.merge(partidos, df_teams[['team_id','team_name']],left_on='away_team_id',right_on='team_id', how='left') 
partidos = partidos.rename(columns={'team_name': 'seleccion_visitante'})


partidos = pd.merge(partidos, df_referees[['referee_id','name']], on='referee_id', how='left') 
partidos = partidos.rename(columns={'name': 'arbitro_partido'})

# Ahora tenemos que añadir la columna 'prorroga', siendo de tipo (SI/NO)
partidos['prorroga'] = partidos['result_type'].apply(lambda x: 'SI' if x in ['AET', 'Penalties'] else 'NO') 


# Vamos a poner el nombre de las columnas que aparece en el pdf
partidos = partidos.rename(columns={'stage_name': 'ronda','stadium_name': 'estadio',
    'city': 'ciudad_partido','country': 'pais_partido','home_score': 'marcador_local',
    'away_score': 'marcador_visitante','home_penalty_score': 'penalty_local','away_penalty_score': 'penalty_visitante'})

# Ahora ponemos la fecha en el formato del pdf (dd/mmmm/aa) usando regex
# este diccionario nos va a servir para mapear el mes (en ingles o español)con su número

meses_map = {
    'junio': '06', 'jun': '06', 'june': '06',
    'julio': '07', 'jul': '07', 'july': '07'}

def normalizar_fecha(fecha: str):
    if pd.isna(fecha):
        return None
    fecha_str = str(fecha).strip().lower()

    # Arreglo de las 3 fechas que aparecen en los datos (números 3, 87 y 99)
    if ('06/12/2026' in fecha_str or '06/12/26' in fecha_str or 'december' in fecha_str):
        return pd.to_datetime('12/06/2026', format='%d/%m/%Y')
    if '07/04/2026' in fecha_str or 'april' in fecha_str:
        return pd.to_datetime('04/07/2026', format='%d/%m/%Y')
    if '07/11/2026' in fecha_str or 'november' in fecha_str:
        return pd.to_datetime('11/07/2026', format='%d/%m/%Y')

    # fechas tipo 19 de julio de 2026
    m1 = re.match(r'^(\d{1,2})\s+de\s+([a-zA-Z]+)\s+de\s+(\d{4})$',fecha_str)
    if m1:
        dia, mes, anio = m1.group(1), m1.group(2).lower(), m1.group(3)
        mes_a_num = meses_map.get(mes, '06') # 06 por defecto
        fecha_str = f"{dia}/{mes_a_num}/{anio}"

    # fechas tipo 20260719
    m2 = re.match(r'^(\d{4})(\d{2})(\d{2})$', fecha_str)
    if m2:
        fecha_str = f"{m2.group(3)}/{m2.group(2)}/{m2.group(1)}"

    # fechas tipo ISO 2026-07-19T19:00:00Z
    m3 = re.match(r'^(\d{4})-(\d{2})-(\d{2})T', fecha_str)
    if m3:
        fecha_str = f"{m3.group(3)}/{m3.group(2)}/{m3.group(1)}"

    # fechas tipo 07-19-2026
    m4 = re.match(r'^(\d{2})-(\d{2})-(\d{4})$', fecha_str)
    if m4:
        fecha_str = f"{m4.group(2)}/{m4.group(1)}/{m4.group(3)}"

    m_std = re.match(r'^(\d{2})/(\d{2})/(\d{4})$', fecha_str)
    if m_std:
        return pd.to_datetime(fecha_str, format='%d/%m/%Y', errors='coerce')

    return pd.to_datetime(fecha_str, errors='coerce', dayfirst=True)

fechas_dt = partidos['date'].apply(normalizar_fecha)
partidos['fecha_partido'] = fechas_dt.dt.strftime('%d/%B/%y').str.lower()

# Quitamos los espacios en ronda y corregimos dónde haya mas de 10 penaltis
partidos['ronda'] = partidos['ronda'].astype(str).str.strip()

for col_pen in ['penalty_local', 'penalty_visitante']:
    partidos[col_pen] = partidos[col_pen].fillna(0).astype(int)
    partidos.loc[partidos[col_pen] >= 10, col_pen] = (
        partidos.loc[partidos[col_pen] >= 10, col_pen] // 10
    )

# Ahora nos quedamos con las 13 columnas que queremos con su respectivo nombre
columnas_partidos = ['fecha_partido', 'ronda', 'estadio', 'ciudad_partido', 'pais_partido',
    'seleccion_local', 'seleccion_visitante', 'marcador_local', 'marcador_visitante',
    'prorroga', 'penalty_local', 'penalty_visitante', 'arbitro_partido']

partidos = partidos[columnas_partidos]

partidos.index = range(1, len(partidos) + 1)
partidos.index.name = 'index_partido'

partidos['penalty_local'] = partidos['penalty_local'].fillna(0).astype(int)
partidos['penalty_visitante'] = partidos['penalty_visitante'].fillna(0).astype(int)
partidos['arbitro_partido'] = partidos['arbitro_partido'].fillna('Por determinar')

# Ahora vamos a tratar los nulos y los duplicados
for columna in partidos.columns:
    nulos = partidos[columna].isna().sum()
    if nulos != 0:
        print(f"Columna '{columna}': {nulos} valores nulos")

print(partidos)




# CREAR EL DATAFRAME DE JUGADORES

# Nos creamos la variable jugadores, por lo que cargamos los csv que nos afectan
df_players = pd.read_csv("Datasets de Trabajo-20261001/2026squads_and_players.csv", sep=";") # datos de jugadores
df_stats = pd.read_csv("Datasets de Trabajo-20261001/2026player_stats.csv", sep=";") # estadísticas del mundial
df_teams_jugadores = pd.read_csv("Datasets de Trabajo-20261001/2026nationalteams.csv", sep=",") # selecciones

# Cargamos también los csv pendientes para explorar todos los archivos del paquete
df_eurocopa = pd.read_csv("Datasets de Trabajo-20261001/2001eurocopa_fem_stats.csv", sep=",") # eurocopa femenina de 2001
df_lineups = pd.read_csv("Datasets de Trabajo-20261001/2026match_lineups.csv", sep=";") # alineaciones del mundial
df_matches_historicos = pd.read_csv("Datasets de Trabajo-20261001/matches_mundial202.csv", sep=",") # mundiales anteriores
df_register_jugadores = pd.read_csv("Datasets de Trabajo-20261001/2026match_register.csv", sep=";") # contraste de goles por jugador

# Quitamos los posibles espacios en blanco de las cabeceras
for df in [df_players, df_stats, df_teams_jugadores, df_eurocopa,
           df_lineups, df_matches_historicos, df_register_jugadores]:
    df.columns = df.columns.str.replace('\ufeff', '').str.strip()

# Realizamos una exploración inicial: contenido, tamaño y tipos de datos
for nombre, df in [('Jugadores', df_players), ('Estadísticas', df_stats),
                   ('Selecciones', df_teams_jugadores), ('Eurocopa femenina', df_eurocopa),
                   ('Alineaciones', df_lineups), ('Mundiales anteriores', df_matches_historicos),
                   ('Registros para contrastar jugadores', df_register_jugadores)]:
    print(nombre)
    print("Filas y columnas:", df.shape)
    display(df.head())
    df.info()
    print('Valores nulos por columna:')
    print(df.isna().sum())
    print('Filas duplicadas:', df.duplicated().sum())

# Comprobamos los años antes de decidir qué datos pertenecen al Mundial 2026
print('Años de la Eurocopa femenina:', df_eurocopa['year'].unique())
print('Años de los mundiales anteriores:', df_matches_historicos['Year'].unique())
# La Eurocopa es de 2001 y el archivo histórico llega hasta 2022; no los unimos al Mundial 2026
# Las alineaciones sirven para contrastar participación, pero no contienen estadísticas de tiros
# Usamos df_stats para las estadísticas agregadas y evitamos multiplicar jugadores por sus alineaciones

# Ahora vamos a unir toda la información en nuestra variable jugadores
jugadores = pd.merge(
    df_players,
    df_stats[['player_id', 'matches_played', 'minutes_played', 'goals',
              'assists', 'shots', 'yellow_cards', 'red_cards',
              'saves', 'goals_conceded', 'average_rating']],
    on='player_id', how='left'
)

# Evitamos que las selecciones repetidas multipliquen las filas al unir
jugadores = pd.merge(
    jugadores,
    df_teams_jugadores[['team_id', 'team_name']].drop_duplicates(),
    on='team_id', how='left'
)

# Vamos a poner los nombres de las columnas que aparecen en el pdf
jugadores = jugadores.rename(columns={
    'player_name': 'nombre_jugador',
    'team_name': 'seleccion_nacional',
    'club_team': 'club_jugador',
    'caps': 'partidos_seleccion',
    'position': 'posicion',
    'market_value_eur': 'valor_mercado',
    'matches_played': 'partidos_jugados',
    'minutes_played': 'minutos_jugados',
    'goals': 'goles',
    'assists': 'asistencias',
    'shots': 'tiros',
    'yellow_cards': 'tarjetas_amarillas',
    'red_cards': 'tarjetas_rojas',
    'saves': 'paradas',
    'goals_conceded': 'goles_concedidos',
    'average_rating': 'calificacion_media'
})

# Ponemos las posiciones en español
posiciones_map = {
    'GK': 'portero', 'DEF': 'defensa',
    'MID': 'centrocampista', 'FWD': 'delantero'
}
jugadores['posicion'] = jugadores['posicion'].map(posiciones_map)



# Tratamiento de duplicados, nulos y anómalos

# Hay un nombre "Mc" repetido, así que recuperamos sus nombres de verdad mediante player_id
nombres_correctos = df_stats.set_index('player_id')['player_name']
es_mc = jugadores['nombre_jugador'].eq('Mc')
jugadores.loc[es_mc, 'nombre_jugador'] = (
    jugadores.loc[es_mc, 'player_id'].map(nombres_correctos)
)

# Sustituir los nulos por 0 en los cinco recuentos de quienes no han jugado
columnas = ['goles', 'asistencias', 'tiros', 'tarjetas_amarillas', 'tarjetas_rojas']

no_jugaron = jugadores['partidos_jugados'].eq(0)

jugadores.loc[no_jugaron, columnas] = (
    jugadores.loc[no_jugaron, columnas].fillna(0)
)

# Revisamos jugadores con más goles que tiros, usando sus identificadores originales
goles_sin_tiros = jugadores['goles'].gt(jugadores['tiros'])
ids_goles_sin_tiros = jugadores.loc[goles_sin_tiros, 'player_id']
revision_tiros = pd.merge(
    jugadores.loc[goles_sin_tiros, ['player_id', 'nombre_jugador', 'seleccion_nacional', 'goles', 'tiros']],
    df_stats[['player_id', 'shots_on_target', 'penalty_goals', 'own_goals']],
    on='player_id', how='left'
)
print('Jugadores con goles superiores a sus tiros y estadísticas originales:')
display(revision_tiros)

# Contrastamos los goles y las alineaciones sin usar el nombre como clave
print('Registros originales de gol de los jugadores con tiros inconsistentes:')
display(df_register_jugadores.loc[
    df_register_jugadores['player_id'].isin(ids_goles_sin_tiros)
    & df_register_jugadores['event_type'].eq('Goal'),
    ['event_id', 'match_id', 'player_id', 'team_id', 'minute']
])
print('Alineaciones originales de los jugadores con tiros inconsistentes:')
display(df_lineups.loc[df_lineups['player_id'].isin(ids_goles_sin_tiros)])

# Los tres casos actuales tienen un gol, cero tiros y ningún autogol ni gol de penalti
# Los tiros a puerta están ausentes y las otras tablas no indican el total de tiros
# Los registros de gol también pueden tener errores de atribución; no son una referencia definitiva
# Conservamos los valores originales y dejamos señalada la inconsistencia, sin inventar tiros

# Para quienes sí jugaron, los tiros ausentes son desconocidos, no cero
# shots_on_target tampoco permite recuperarlos en los datos originales
# Conservamos esos nulos; los goles no permiten deducir el total de tiros
tiros_desconocidos = jugadores['partidos_jugados'].gt(0) & jugadores['tiros'].isna()
print('Jugadores con participación y tiros desconocidos:', tiros_desconocidos.sum())

# Los jugadores que no participaron no tienen una actuación que calificar
# Conservamos su calificación ausente y los excluimos de ambas regresiones
# No ponemos cero, porque significaría una actuación con rendimiento muy bajo
# Esta es la interpretación del apartado de imputación para quienes no disputaron el torneo
# Comprobamos que los jugadores sin partidos tampoco tengan minutos jugados
if jugadores.loc[no_jugaron, 'minutos_jugados'].isna().any() or jugadores.loc[no_jugaron, 'minutos_jugados'].ne(0).any():
    raise ValueError('Hay jugadores sin partidos con minutos ausentes o distintos de cero; revisar su participación')

# Revisamos las calificaciones iguales a cero antes de entrenar la regresión
# El rango permitido es de 0 a 10 y no hay evidencia de que estos ceros sean nulos
# Por eso los conservamos, también en el entrenamiento, sin sustituirlos
calificaciones_cero = jugadores['partidos_jugados'].gt(0) & jugadores['calificacion_media'].eq(0)
print('Jugadores con participación y calificación cero:')
display(jugadores.loc[calificaciones_cero, ['player_id', 'nombre_jugador', 'calificacion_media']])

# Álvaro Fidalgo tiene valor de mercado cero también en el csv original
# No hay evidencia de que sea un dato ausente; lo conservamos antes de calcular las medias
mercado_cero = jugadores['valor_mercado'].eq(0)
print('Jugadores con valor de mercado cero:')
display(jugadores.loc[mercado_cero, ['player_id', 'nombre_jugador', 'valor_mercado']])

# El campo original se llama market_value_eur, pero no confirma la escala
# Los datos disponibles no acreditan si son euros o millones de euros
# Conservamos los valores numéricos originales, sin convertirlos ni añadir M€
# Queda pendiente confirmar la escala en la documentación del dataset

# seleccionamos los jugadores que no son porteros y cuyos valores de paradas o goles_concedidos están ausentes
# Estas estadísticas no aplican a jugadores de campo; sus nulos no significan cero
# Conservamos la diferencia entre no aplicable, desconocido y un recuento igual a cero
no_porteros = jugadores['posicion'].ne('portero')
for columna in ['paradas', 'goles_concedidos']:
    nulos_no_porteros = no_porteros & jugadores[columna].isna()
    jugadores.loc[nulos_no_porteros, columna] = pd.NA



# Ponemos el nombre del jugador como índice y seleccionamos las 15 columnas
jugadores = jugadores.set_index('nombre_jugador')
jugadores = jugadores[[
    'seleccion_nacional', 'club_jugador', 'partidos_seleccion',
    'posicion', 'valor_mercado', 'partidos_jugados', 'minutos_jugados',
    'goles', 'asistencias', 'tiros', 'tarjetas_amarillas', 'tarjetas_rojas',
    'paradas', 'goles_concedidos', 'calificacion_media'
]]

# Aplicamos los tipos de datos correspondientes
# Int64 permite mantener los nulos para tratarlos en los siguientes pasos
columnas_enteras = [
    'partidos_seleccion', 'partidos_jugados', 'minutos_jugados',
    'goles', 'asistencias', 'tiros', 'tarjetas_amarillas',
    'tarjetas_rojas', 'paradas', 'goles_concedidos'
]
jugadores[columnas_enteras] = jugadores[columnas_enteras].astype('Int64')

for columna in ['valor_mercado', 'calificacion_media']:
    jugadores[columna] = jugadores[columna].astype('float64')

for columna in ['seleccion_nacional', 'club_jugador', 'posicion']:
    jugadores[columna] = jugadores[columna].astype('string')

jugadores.index = jugadores.index.astype('string')


# Imputación de valor_mercado por la media
jugadores["valor_mercado"] = jugadores["valor_mercado"].fillna(jugadores.groupby("seleccion_nacional")["valor_mercado"].transform("mean"))




# Imputación de calificacion_media por regresión para no porteros
jugadores_imputed = jugadores.copy()

predictores = ["goles", "asistencias","tarjetas_amarillas", "tarjetas_rojas"]

# Usamos jugadores que hayan jugado y tengan todos los predictores
validos = (
    jugadores_imputed["posicion"].ne("portero").fillna(False)
    & jugadores_imputed["partidos_jugados"].gt(0).fillna(False)
    & jugadores_imputed[predictores].notna().all(axis=1)
)

entrenamiento = validos & jugadores_imputed["calificacion_media"].notna()
mask = validos & jugadores_imputed["calificacion_media"].isna()

model = LinearRegression().fit(
    jugadores_imputed.loc[entrenamiento, predictores],
    jugadores_imputed.loc[entrenamiento, "calificacion_media"]
)

jugadores_imputed.loc[mask, "calificacion_media"] = model.predict(
    jugadores_imputed.loc[mask, predictores]
)

jugadores_imputed["imputed"] = mask



# Imputación de calificacion_media por regresión para porteros
jugadores_imputed = jugadores_imputed.copy()

predictores = ["paradas", "goles_concedidos"]

# Usamos jugadores que hayan jugado y tengan todos los predictores
validos = (
    jugadores_imputed["posicion"].eq("portero").fillna(False)
    & jugadores_imputed["partidos_jugados"].gt(0).fillna(False)
    & jugadores_imputed[predictores].notna().all(axis=1)
)

entrenamiento = validos & jugadores_imputed["calificacion_media"].notna()
mask2 = validos & jugadores_imputed["calificacion_media"].isna()

model = LinearRegression().fit(
    jugadores_imputed.loc[entrenamiento, predictores],
    jugadores_imputed.loc[entrenamiento, "calificacion_media"]
)

jugadores_imputed.loc[mask2, "calificacion_media"] = model.predict(
    jugadores_imputed.loc[mask2, predictores]
)

jugadores_imputed["imputed"] = (mask | mask2)
jugadores = jugadores_imputed.drop(columns=["imputed"])

# Comprobamos el rango después de las regresiones, sin recortar las predicciones
fuera_rango = jugadores['calificacion_media'].notna() & ~jugadores['calificacion_media'].between(0, 10)
if fuera_rango.any():
    raise ValueError('Hay calificaciones fuera del rango de 0 a 10; revisar las regresiones')

# Comprobamos que las calificaciones ausentes sean únicamente de quienes no participaron
sin_participacion = jugadores['partidos_jugados'].eq(0) & jugadores['minutos_jugados'].eq(0)
calificaciones_ausentes = jugadores['calificacion_media'].isna()
con_participacion = jugadores['partidos_jugados'].gt(0)
print('Calificaciones ausentes de jugadores sin participación:', (calificaciones_ausentes & sin_participacion).sum())
print('Calificaciones ausentes de jugadores con participación:', (calificaciones_ausentes & con_participacion).sum())
if (calificaciones_ausentes & ~sin_participacion).any():
    raise ValueError('Quedan calificaciones ausentes en jugadores que no cumplen la excepción de no participación')


jugadores.head(10)






# CREAR EL DATAFRAME DE EVENTOS

df_players = pd.read_csv("Datasets de Trabajo-20261001/2026squads_and_players.csv", sep=";") # datos de jugadores
df_teams = pd.read_csv("Datasets de Trabajo-20261001/2026nationalteams.csv", sep=",") # nombre de selecciones
df_register = pd.read_csv("Datasets de Trabajo-20261001/2026match_register.csv", sep=";")

# Quitamos los posibles espacios en blanco de las cabeceras
for df in [df_players, df_teams, df_register]:
    df.columns = df.columns.str.replace('\ufeff', '').str.strip()

# Realizamos una exploración inicial: contenido, tamaño y tipos de datos
for nombre, df in [('Jugadores', df_players), ('Registros', df_register),
                   ('Selecciones', df_teams)]:
    print(nombre)
    print("Filas y columnas:", df.shape)
    display(df.head())
    df.info()

# Quitamos los duplicados
df_players = df_players.drop_duplicates(subset=['player_id'])
df_teams = df_teams.drop_duplicates(subset=['team_id'])
df_register = df_register.drop_duplicates()

# Aplicamos la correción para los jugadores "Mc"    
nombres_correctos = df_stats.set_index('player_id')['player_name']
es_mc_p = df_players['player_name'].eq('Mc')
df_players.loc[es_mc_p, 'player_name'] = df_players.loc[es_mc_p, 'player_id'].map(nombres_correctos)

# Haecmos el merge con las columnas que queremos
eventos = pd.merge(df_register, df_players[['player_id','player_name', 'team_id']], how="left", on="player_id")

# Nos aseguramos de usar el team_id oficial del jugador
if 'team_id_y' in eventos.columns:
    eventos['team_id'] = eventos['team_id_y']
    eventos = eventos.drop(columns=['team_id_x', 'team_id_y'])
elif 'team_id' not in eventos.columns and 'team_id_x' in eventos.columns:
    eventos['team_id'] = eventos['team_id_x']

eventos = pd.merge(eventos, df_teams[['team_id', 'team_name']], how="left", on="team_id")

# Llamamos a las columnas como queremos y nos quedamos con las que vamos a necesitar
eventos = eventos.rename(columns={'minute': 'minuto_evento', 'event_type': 'tipo_evento', 'team_name': 'seleccion_evento', 'match_id':'index_partido', 'player_name':'nombre_jugador'})
columns = ['minuto_evento', 'seleccion_evento', 'nombre_jugador', 'tipo_evento', 'index_partido']
eventos = eventos[columns]


# Borramos filas fantasma en las que los registren no corresponden a ningun evento real
eventos = eventos.dropna(subset=['index_partido', 'tipo_evento'])

# Ahora vamos a revisar los valores anómalos: nos quedamos con los NaN y con los que pertenecen a (0,130)
eventos = eventos[(eventos["minuto_evento"].isna())| ((eventos["minuto_evento"] >= 0)& (eventos["minuto_evento"] <= 130))]

# Al hacer value_counts, hemos detectado que hay dos eventos iguales: VAR review y Review VAR, asi que los unimos
# Unificamos el valor inconsistente 'Review VAR' a 'VAR Review'
eventos['tipo_evento'] = eventos['tipo_evento'].replace('Review VAR', 'VAR Review')


####################################################
# Vemos los tipos de eventos que hay en tipo_evento
print(eventos['tipo_evento'].value_counts(dropna=False))

# APLICAMOS LA INTERPOLACIÓN EN LA COLUMNA MINUTO_EVENTOS
# ordenamos primero para que se agrupen los eventos de un mismo partido y que la secuencia temporal sea real
eventos = eventos.sort_values(by=["index_partido"])
for partido in eventos['index_partido'].unique():
    eventos.loc[eventos['index_partido'] == partido, 'minuto_evento'] = (eventos.loc[eventos['index_partido'] == partido, 'minuto_evento']
        .interpolate(method='linear')
        .ffill()
        .bfill())

# ponemos el índice correcto con su nombre
eventos = eventos.reset_index(drop=True)
eventos['minuto_evento'] = eventos['minuto_evento'].round().astype(int)
eventos['index_partido'] = eventos['index_partido'].astype(int)

eventos.index = range(1, len(eventos) + 1)
eventos.index.name = 'index_evento'

# Comprobamos la diferencia entre los goles de jugadores y los marcadores
# Los autogoles cuentan en el marcador, pero están separados de goals en las estadísticas
# En los datos actuales: 297 goles de jugadores + 11 autogoles = 308 goles en los marcadores
goles_jugadores = jugadores['goles'].sum()
autogoles = pd.to_numeric(df_stats['own_goals'], errors='coerce').sum()
goles_marcadores = partidos[['marcador_local', 'marcador_visitante']].sum().sum()
print('Goles de jugadores:', goles_jugadores)
print('Autogoles en las estadísticas originales:', autogoles)
print('Goles en los marcadores:', goles_marcadores)
print('Diferencia tras considerar los autogoles:', goles_marcadores - goles_jugadores - autogoles)

# Contrastamos los eventos Goal con los marcadores por el identificador original del partido
# No incluimos los goles de tandas de penaltis ni cambiamos datos para forzar la igualdad
goles_por_partido = df_matches.set_index('match_id')[['home_score', 'away_score']].sum(axis=1).to_frame('goles_marcador')
goles_eventos = eventos.loc[eventos['tipo_evento'].eq('Goal')].groupby('index_partido').size()
goles_por_partido['goles_eventos'] = goles_eventos.reindex(goles_por_partido.index, fill_value=0)
goles_por_partido['diferencia'] = goles_por_partido['goles_marcador'] - goles_por_partido['goles_eventos']
print('Partidos con diferencias entre goles del marcador y eventos:')
display(goles_por_partido.loc[goles_por_partido['diferencia'].ne(0)])

# La igualdad del total con los autogoles no confirma todas las atribuciones por partido
# Los eventos actuales contienen 305 Goal frente a 308 goles en los marcadores
# Las estadísticas de autogoles son por jugador, sin partido; no permiten resolver cada caso
# Conservamos las diferencias detectadas para revisarlas con una fuente más completa




# CONVERTIR A EXCELS COMO RESULTADOS
partidos.to_excel("partidosWC26.xlsx", index= True)
jugadores.to_excel("jugadoresWC2026.xlsx", index= True)
eventos.to_excel("eventosWC26.xlsx", index= True)
