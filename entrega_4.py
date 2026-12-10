'''
PUNTO 2. Analisis de la API de API-FOOTBALL
Documentacion: https://www.api-football.com/documentation-v3
La API devuelve JSON y requiere la cabecera x-apisports-key en cada consulta.
Su URL base es https://v3.football.api-sports.io.
/players/profiles?search=apellido&page=n devuelve hasta 250 perfiles por pagina
y no requiere temporada. Incluye player.birth.date (YYYY-MM-DD),
player.height (cm) y player.weight (kg). search exige al menos cuatro caracteres.
Se recorre paging.total para recuperar todos los resultados de cada apellido.
Primero se aprovechan los perfiles ya guardados y solo se buscan pendientes.
Una busqueda sirve para todos los jugadores con ese apellido, no solo uno.
La cache anterior de /players y /teams sigue utilizandose para los cruces,
pero ya no se descargan plantillas completas ni se consulta por temporada.
Los nombres pueden estar abreviados: se contrastan nombre y nacionalidad o
seleccion. Las coincidencias ambiguas no se asignan automaticamente.
El plan gratuito ofrece 100 llamadas diarias y las primeras tres paginas de
/players. En diciembre de 2026 permite temporadas 2022-2024, pero no 2026.
La busqueda de perfiles evita depender de esas temporadas y mantiene el Excel de 2026.
Altura y peso corresponden al perfil publicado, no a una medicion en 2026.
/status y las cabeceras de respuesta permiten controlar la cuota disponible.
Un HTTP 200 puede contener errors; null o falta de coincidencia se indican
como datos ausentes. Se guardan respuestas para reanudar sin repetir llamadas.
No se deduce la fecha de nacimiento a partir de la edad ni se imputan medidas.
'''

import json
import re
import time

import matplotlib.pyplot as plt
import pandas as pd
import requests

from pathlib import Path
import streamlit as st
import plotly.express as px

OPENSTREETMAP = "https://nominatim.openstreetmap.org/search"


EXCEL = "jugadoresWC2026.xlsx"
CACHE = "respuestas_api.json"
NUEVAS = ["fecha_nacimiento", "altura_jugador", "peso_jugador"]
MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun",
         "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]

ALIAS_PAISES = {
    "usa": "united states", "united states of america": "united states",
    "ir iran": "iran", "korea republic": "south korea", "korea south": "south korea",
    "czechia": "czech republic", "turkiye": "turkey", "cabo verde": "cape verde",
    "cote d ivoire": "ivory coast", "congo dr": "dr congo",
    "democratic republic of the congo": "dr congo", "congo democratic republic": "dr congo",
    "bosnia herzegovina": "bosnia and herzegovina", "cape verde islands": "cape verde",
    "curacao": "curacao",
}


def normalizar(valor):
    """Clave auxiliar: el texto original del Excel no se altera."""
    if valor is None or pd.isna(valor):
        return ""
    texto = str(valor).lower().strip()
    # Se eliminan tildes con reemplazos para comparar nombres, sin cambiarlos en el Excel.
    acentos = {"a": "áàäâãå", "e": "éèëê", "i": "íìïî", "o": "óòöôõ",
               "u": "úùüû", "n": "ñ", "c": "ç", "y": "ýÿ"}
    for letra, variantes in acentos.items():
        for variante in variantes:
            texto = texto.replace(variante, letra)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


def pais(valor):
    clave = normalizar(valor)
    return ALIAS_PAISES.get(clave, clave)


def perfiles_guardados(cache):
    perfiles = {}
    for consulta, respuesta in cache.items():
        if not consulta.startswith(("players?", "players/profiles?")):
            continue
        for registro in respuesta.get("response", []):
            jugador = registro.get("player", {})
            if not jugador.get("id"):
                continue
            if jugador["id"] not in perfiles:
                perfiles[jugador["id"]] = {"player": {}, "selecciones": []}
            anterior = perfiles[jugador["id"]]
            # Un null en otra consulta no borra un valor ya conocido.
            for campo, valor in jugador.items():
                if valor is not None:
                    anterior["player"][campo] = valor
            for estadistica in registro.get("statistics", []):
                equipo = estadistica.get("team", {})
                if equipo.get("id") and equipo["id"] not in anterior["selecciones"]:
                    anterior["selecciones"].append(equipo["id"])
    return perfiles


def equipos_guardados(cache):
    equipos = {}
    for consulta, respuesta in cache.items():
        if not consulta.startswith("teams?"):
            continue
        for registro in respuesta.get("response", []):
            equipo = registro.get("team", {})
            if equipo.get("national") and equipo.get("id"):
                equipos[pais(equipo["name"])] = equipo["id"]
    return equipos


def candidatos(nombre, seleccion, perfiles, equipos):
    """Solo coincidencias exactas o inclusión de nombres completos; sin fuzzy."""
    buscado = normalizar(nombre)
    if not buscado:
        return []
    exactos, completos = [], []
    for identificador, registro in perfiles.items():
        jugador = registro["player"]
        nacionalidad = pais(jugador.get("nationality"))
        equipo_id = equipos.get(pais(seleccion))
        if nacionalidad != pais(seleccion) and not (
            equipo_id and equipo_id in registro["selecciones"]
        ):
            continue
        nombre_api = normalizar(jugador.get("name"))
        nombre_pila = normalizar(jugador.get("firstname"))
        nombres = [nombre_api, normalizar(
            str(jugador.get("firstname") or "") + " " + str(jugador.get("lastname") or ""))]
        # El Excel combina a veces nombre y apodo: Pedro Pedri / Pablo Gavi.
        # Se construye únicamente a partir de nombres publicados por la API.
        if nombre_pila and len(nombre_api.split()) == 1:
            nombres.extend([nombre_pila + " " + nombre_api,
                            nombre_pila.split()[0] + " " + nombre_api])
        if buscado in nombres:
            exactos.append(identificador)
        elif len(buscado.split()) >= 2 and all(len(t) > 1 for t in buscado.split()):
            if any(set(buscado.split()).issubset(n.split()) for n in nombres):
                completos.append(identificador)
    return exactos or completos


def medida(valor, minimo, maximo):
    coincidencia = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*(?:cm|kg)?\s*", str(valor), re.I)
    numero = float(coincidencia[1].replace(",", ".")) if coincidencia else None
    return numero if numero is not None and minimo <= numero <= maximo else pd.NA


def enriquecer(datos, cache):
    """Añade columnas al DataFrame original manteniendo orden, índice y filas."""
    perfiles, equipos = perfiles_guardados(cache), equipos_guardados(cache)
    fechas, alturas, pesos, ids, estados = [], [], [], [], []
    for indice in datos.index:
        fila = datos.loc[indice]
        opciones = candidatos(fila["nombre_jugador"], fila["seleccion_nacional"], perfiles, equipos)
        identificador = opciones[0] if len(opciones) == 1 else None
        jugador = perfiles[identificador]["player"] if identificador else {}
        fecha = pd.to_datetime((jugador.get("birth") or {}).get("date"), errors="coerce")
        if pd.notna(fecha) and not pd.to_datetime("1940-01-01") <= fecha <= pd.to_datetime("2012-12-31"):
            fecha = pd.NaT
        altura = medida(jugador.get("height"), 120, 250)
        peso = medida(jugador.get("weight"), 35, 180)
        fechas.append(fecha)
        alturas.append(altura)
        pesos.append(peso)
        ids.append(identificador)
        if len(opciones) > 1:
            estado = "Coincidencia ambigua: " + ", ".join(map(str, opciones))
        elif not identificador:
            estado = "Sin identificar en las respuestas disponibles"
        else:
            faltan = [nombre for nombre, valor in zip(NUEVAS, [fecha, altura, peso]) if pd.isna(valor)]
            estado = "Completo" if not faltan else "No disponible o inválido: " + ", ".join(faltan)
        estados.append(estado)
    datos["fecha_nacimiento"] = pd.to_datetime(fechas)
    datos["altura_jugador"] = pd.to_numeric(alturas, errors="coerce")
    datos["peso_jugador"] = pd.to_numeric(pesos, errors="coerce")
    datos["api_player_id"] = ids
    datos["estado_api"] = estados
    # Un mismo ID asignado a dos personas distintas exige revisión manual.
    repetidos = datos["api_player_id"].notna() & datos["api_player_id"].duplicated(keep=False)
    for _, grupo in datos.loc[repetidos].groupby("api_player_id"):
        personas = []
        for indice in grupo.index:
            persona = (normalizar(grupo.loc[indice, "nombre_jugador"]),
                       pais(grupo.loc[indice, "seleccion_nacional"]))
            if persona not in personas:
                personas.append(persona)
        if len(personas) > 1:
            datos.loc[grupo.index, NUEVAS] = pd.NA
            datos.loc[grupo.index, "estado_api"] = "ID compartido entre nombres distintos: revisar"
    return datos


def preparar_api(clave):
    """Carga las respuestas guardadas y prepara la cabecera de autenticacion."""
    try:
        with open(CACHE, "r", encoding="utf-8") as archivo:
            cache = json.load(archivo)
    except FileNotFoundError:
        cache = {}
    return {"headers": {"x-apisports-key": clave}, "cache": cache,
            "consultas": 0, "restantes": 100}


def consultar(api, endpoint, parametros=None):
    """Consulta con requests; reutiliza las respuestas y controla la cuota."""
    if parametros is None:
        parametros = {}
    identificador = endpoint + "?" + json.dumps(parametros, sort_keys=True)
    if endpoint != "status" and identificador in api["cache"]:
        return api["cache"][identificador]
    if api["consultas"] >= 95 or api["restantes"] <= 0:
        raise RuntimeError("Limite de consultas alcanzado. Ejecuta otro dia para continuar con la cache.")
    # Pausa entre peticiones, como en el ejemplo de paginacion de clase.
    time.sleep(6.2)
    api["consultas"] += 1
    try:
        respuesta = requests.get("https://v3.football.api-sports.io/" + endpoint,
                                 params=parametros, headers=api["headers"], timeout=30)
        respuesta.raise_for_status()
        contenido = respuesta.json()
    except (requests.RequestException, ValueError):
        raise RuntimeError("No se pudo completar la consulta a API-FOOTBALL.")
    restante = respuesta.headers.get("x-ratelimit-requests-remaining")
    if restante is not None and restante.isdigit():
        api["restantes"] = int(restante)
    if contenido.get("errors"):
        raise RuntimeError("La API devolvio un error: " + str(contenido["errors"]))
    if endpoint != "status":
        api["cache"][identificador] = contenido
        with open(CACHE, "w", encoding="utf-8") as archivo:
            json.dump(api["cache"], archivo, ensure_ascii=False)
    return contenido


def extraer_jugadores(jugadores, api):
    """Punto 3: aprovecha la cache y busca por apellido solo los pendientes."""
    jugadores = enriquecer(jugadores, api["cache"])
    apellidos = []
    cuota_comprobada = False
    try:
        for indice in jugadores.index:
            if jugadores.loc[indice, "estado_api"] == "Completo":
                continue
            # Una busqueda anterior puede haber completado tambien esta persona.
            actual = enriquecer(jugadores.loc[[indice]].copy(), api["cache"])
            if actual.loc[indice, "estado_api"] == "Completo":
                continue
            nombre = jugadores.loc[indice, "nombre_jugador"]
            partes = normalizar(nombre).split()
            if not partes:
                continue
            if len(partes[-1]) < 4:
                print(f"Pendiente {nombre}: el apellido no alcanza los cuatro caracteres exigidos.")
                continue
            if partes[-1] in apellidos:
                continue

            apellido = partes[-1]
            apellidos.append(apellido)
            print(f"Buscando perfiles con apellido {apellido}...")
            pagina = 1
            while True:
                parametros = {"search": apellido, "page": pagina}
                identificador = "players/profiles?" + json.dumps(parametros, sort_keys=True)
                # La cuota solo se consulta cuando hace falta una peticion nueva.
                if identificador not in api["cache"] and not cuota_comprobada:
                    estado = consultar(api, "status")["response"]
                    cuota = estado["requests"]
                    api["restantes"] = max(0, cuota["limit_day"] - cuota["current"])
                    cuota_comprobada = True
                contenido = consultar(api, "players/profiles", parametros)
                if pagina >= int(contenido.get("paging", {}).get("total", 1)):
                    break
                pagina += 1
    except RuntimeError as error:
        # Incluso al agotar la cuota se incorporan todos los resultados obtenidos.
        print(error)
    return enriquecer(jugadores, api["cache"])


def graficar_nacimientos(jugadores):
    """Punto 4: un unico grafico mensual que agrupa todas las selecciones."""
    censo = jugadores.drop_duplicates(["nombre_jugador", "seleccion_nacional"])
    fechas = pd.to_datetime(censo["fecha_nacimiento"], errors="coerce").dropna()
    conocidos, total = len(fechas), len(censo)
    print(f"Fechas disponibles: {conocidos}/{total}. Sin fecha: {total - conocidos}.")
    if conocidos == 0:
        print("No hay fechas disponibles para representar ni extraer conclusiones.")
        return None
    cantidades = fechas.dt.month.value_counts().reindex(range(1, 13), fill_value=0)
    figura, eje = plt.subplots(figsize=(11, 6))
    barras = eje.bar(MESES, cantidades.values, color="steelblue")
    eje.bar_label(barras, padding=3)
    eje.set(title="Mes de nacimiento de los jugadores del Mundial 2026",
            xlabel="Mes de nacimiento", ylabel="Numero de jugadores")
    eje.set_ylim(0, max(cantidades.max() * 1.15, 1))
    figura.text(0.5, 0.02, f"Todas las selecciones | Fechas disponibles: {conocidos}/{total} | Sin fecha: {total - conocidos}", ha="center")
    figura.tight_layout(rect=(0, 0.05, 1, 1))
    primero = cantidades.loc[1:3].sum()
    ultimo = cantidades.loc[10:12].sum()
    print(f"Primer trimestre: {primero} ({primero/conocidos:.1%}); ultimo: {ultimo} ({ultimo/conocidos:.1%}).")
    print("La distribucion describe los jugadores con fecha conocida; los datos ausentes pueden sesgarla.")
    print("Una concentracion al principio del ano es compatible con la hipotesis, pero no demuestra causalidad.")
    return figura

############################################################### a partir de aquí Sara
'''
PUNTO 5. Analisis de la API de OpenStreetMap

Documentacion:
https://wiki.openstreetmap.org/wiki/API_v0.6
https://nominatim.org/release-docs/latest/api/Search/

Para obtener las coordenadas de los estadios utilizamos Nominatim,
el servicio de geocodificacion de OpenStreetMap.

No requiere usuario ni API key. Las consultas se realizan mediante
peticiones GET utilizando los siguientes parametros:

- q: nombre del estadio que queremos buscar.
- countrycodes: codigo del pais en el que se encuentra.
- format: formato de la respuesta (JSON).
- limit: numero maximo de resultados.

De la respuesta obtenemos los campos lat y lon, correspondientes
a la latitud y longitud del estadio.

Utilizamos una cabecera User-Agent para identificar la aplicacion,
una cache para evitar repetir consultas y una pausa de 1.2 segundos
entre peticiones.
'''

# Cargamos los datos de los estadios y los convertimos a Excel
venues = pd.read_csv("worldcup_venues.csv", sep=";")
venues.to_excel("worldcup_venues.xlsx", index=False)

venues = pd.read_excel("worldcup_venues.xlsx")
estadios = venues[["stadium_name", "city", "country"]].copy()

# Eliminamos los valores nulos y los estadios repetidos
estadios = estadios.dropna(subset=["stadium_name"])
estadios = estadios.drop_duplicates(subset=["stadium_name"])
estadios = estadios.rename(columns={"stadium_name": "estadio", "city": "ciudad", "country": "pais"})
estadios = estadios.reset_index(drop=True)

# Creamos una cache para evitar repetir consultas
archivo_cache = Path("cache_estadios.json")
headers = {"User-Agent": "ProyectoUniversitarioMundial2026/1.0"}

# Recuperamos (si hay) las coordenadas
if archivo_cache.exists():
    cache = json.loads(archivo_cache.read_text())
else:
    cache = {}

# Inicializamos las coordenadas
estadios["latitud"] = float("nan")
estadios["longitud"] = float("nan")

# Nombres alternativos de los estadios de México y Canadá
nombres_alternativos = {
    "vancouver": ["BC Place"],
    "mexico city": ["Estadio Azteca", "Estadio Banorte"],
    "ciudad de méxico": ["Estadio Azteca", "Estadio Banorte"],
    "ciudad de mexico": ["Estadio Azteca", "Estadio Banorte"],
    "guadalajara": ["Estadio Akron"],
    "toronto": ["BMO Field"],     
    "zapopan": ["Estadio Akron"],
    "monterrey": ["Estadio BBVA"],
    "guadalupe": ["Estadio BBVA"]}

codigos_paises = {
    "usa": "us",
    "united states": "us",
    "united states of america": "us",
    "estados unidos": "us",
    "can": "ca",
    "canada": "ca",
    "canadá": "ca",
    "mex": "mx",
    "mexico": "mx",
    "méxico": "mx"}

# Buscamos las coordenadas de cada estadio
for i, fila in estadios.iterrows():

    nombre = fila["estadio"]
    ciudad = fila["ciudad"]
    pais = fila["pais"]

    codigo = codigos_paises[pais.upper()]

    nombres = [nombre.split("(")[0].strip()]

    # Añadimos el nombre alternativo entre parentesis
    if "(" in nombre:
        nombres.append(nombre.split("(")[1].split(")")[0].strip())

    # Añadimos los nombres alternativos del diccionario
    nombres = nombres_alternativos.get(ciudad, []) + nombres

    # Eliminamos nombres repetidos
    nombres = list(dict.fromkeys(nombres))

    for nombre in nombres:

        parametros = {
            "q": nombre,
            "countrycodes": codigo,
            "format": "jsonv2",
            "limit": 10
        }

        consulta = json.dumps(parametros, sort_keys=True)

        # Realizamos la consulta si no esta guardada
        if consulta not in cache:

            respuesta = requests.get(
                OPENSTREETMAP,
                params=parametros,
                headers=headers,
                timeout=10
            )

            respuesta.raise_for_status()
            cache[consulta] = respuesta.json()

            archivo_cache.write_text(json.dumps(cache))
            time.sleep(1.2)

        datos = cache[consulta]

        # Seleccionamos los resultados correspondientes a estadios
        candidatos = [
            dato for dato in datos
            if dato.get("type") == "stadium"
            or dato.get("addresstype") == "stadium"]

        if len(candidatos) > 0:

            estadios.loc[i, "latitud"] = float(candidatos[0]["lat"])
            estadios.loc[i, "longitud"] = float(candidatos[0]["lon"])

            break

# Apartado 7

# Cargamos los datos de los partidos
partidos = pd.read_excel("partidosWC26.xlsx")
st.title("Estadios del Mundial 2026")

# Creamos el desplegabñe para poder seleccionar la ronda
rondas = ["Todas"] + partidos["ronda"].dropna().unique().tolist()

ronda = st.selectbox("Selecciona una ronda", rondas)

# Filtramos los partidos segun la ronda seleccionada en el desplegable
if ronda != "Todas":
    partidos = partidos[partidos["ronda"] == ronda].copy()

# Calculamos los goles totales de cada partido
partidos["goles"] = (partidos["marcador_local"] + partidos["marcador_visitante"])

# Agrupamos los partidos por estadio
resumen = partidos.groupby("estadio").agg(num_partidos=("estadio", "count"),num_goles=("goles", "sum")).reset_index()

# Unimos las coordenadas con las estadisticas de cada estadio
datos_mapa = estadios.merge(resumen, on="estadio", how="inner")

# Creamos el mapa interactivo
fig = px.scatter_geo(
    datos_mapa,
    lat="latitud",
    lon="longitud",
    hover_name="estadio",
    size="num_partidos",
    color="num_goles",
    hover_data=["ciudad", "pais", "num_partidos", "num_goles"],
    scope="north america",
    size_max=45,
    color_continuous_scale="Viridis",
    title="Distribucion de partidos y goles por estadio")

# Mostramos el mapa en Streamlit
st.plotly_chart(fig, use_container_width=True)

if __name__ == "__main__":
    # Ejecutar: python entrega_4.py. Introducir la clave cuando se solicite.
    # La cache se guarda al consultar; permite continuar otro dia sin repetir llamadas.
    jugadores = pd.read_excel(EXCEL)
    if not {"nombre_jugador", "seleccion_nacional"}.issubset(jugadores.columns):
        raise ValueError("El Excel necesita nombre_jugador y seleccion_nacional.")
    # input permite pegar la clave y verla antes de pulsar Enter. No se guarda.
    clave = input("Pega tu API-FOOTBALL key y pulsa Enter: ").strip()
    if not clave.strip():
        raise ValueError("Debes introducir una API key.")
    api = preparar_api(clave)
    jugadores = extraer_jugadores(jugadores, api)
    print(jugadores[["nombre_jugador", *NUEVAS, "estado_api"]].to_string(index=False))
    print(f"Consultas nuevas: {api['consultas']}")
    graficar_nacimientos(jugadores)
    plt.show()
