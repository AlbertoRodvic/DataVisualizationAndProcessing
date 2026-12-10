'''
Ejecucion de los puntos 2, 3 y 4: python entrega_4.py
Ejecucion de los puntos 5, 6 y 7: streamlit run entrega_4.py

PUNTO 2. Analisis de las APIs
Documentacion: https://www.api-football.com/documentation-v3
https://www.football-data.org/documentation/quickstart
https://docs.football-data.org/general/v4/team.html
https://docs.football-data.org/general/v4/policies.html
https://docs.football-data.org/general/v4/lookup_tables.html#_response_headers
Football-data.org usa https://api.football-data.org/v4 y la cabecera X-Auth-Token.
Su token es distinto de la clave de API-FOOTBALL. El plan gratuito incluye
el Mundial y las cinco grandes ligas, con diez llamadas por minuto.
Las pausas se ajustan a X-RequestCounter-Reset (segundos hasta el reinicio) y
x-requests-available-minute (peticiones restantes, observado en la API).
Tambien se admite X-RequestsAvailable, el nombre indicado en la documentacion.
Ante un 429 se respeta Retry-After, tanto en segundos como en fecha HTTP.
Si no llegan cabeceras utilizables, se mantiene una pausa conservadora de 6,2 s.
/competitions/WC/teams?season=2026 obtiene las selecciones; /teams/{id}
devuelve su squad, con id, name, nationality y dateOfBirth de los jugadores.
/competitions/{codigo}/teams?season=2025 identifica los clubes de cada liga
en 2025/26, la temporada anterior al Mundial. Codigos: PD, PL, BL1, SA y FL1.
Si una lista no incluye squad, se consulta /teams/{id}, una vez por equipo.
Asi se descargan plantillas completas en lugar de consultar persona a persona.
Las plantillas de /teams/{id} son actuales: sirven para identificar personas
y fechas inmutables, pero no prueban su club en junio de 2026. Para asignar la
liga se cruza el club del Excel con el catalogo de clubes de la temporada elegida.
El censo del nuevo punto 3 se obtiene de las selecciones de WC, temporada 2026:
ya no es obligatorio partir del Excel. Se cruzan los ID de sus jugadores con
los de las cinco ligas, evitando depender de nombres completos o abreviados.
Si las cinco listas estan completas, quien no aparece pertenece a otras ligas
segun las plantillas consultadas. Con listas incompletas no se supone esto.
El Excel se conserva como apoyo para los partidos disputados; los casos que
no se pueden cruzar se indican como desconocidos, no como cero partidos.
Las respuestas de football-data se reutilizan solo en memoria; no se guardan.
Si una temporada no esta autorizada, se informa; no se sustituye por otra.
Los puntos 3 y 4 usan el censo de la API si se facilita su token. Se distingue entre
convocados y jugadores con partidos_jugados > 0. La comparacion historica usa
convocados, pues los denominadores dados son jugadores totales: 736 y 831.
Los datos de 2018 (385/736) y 2022 (417/831) son los del enunciado.

API-FOOTBALL se conserva como alternativa y para aprovechar la cache anterior.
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
from email.utils import parsedate_to_datetime

import matplotlib.pyplot as plt
import pandas as pd
import requests

from pathlib import Path
import streamlit as st
import plotly.express as px

OPENSTREETMAP = "https://nominatim.openstreetmap.org/search"


EXCEL = "jugadoresWC2026.xlsx"
CACHE = "respuestas_api.json"
# Altura y peso se conservan de la version anterior, aunque ya no se exigen.
NUEVAS = ["fecha_nacimiento", "altura_jugador", "peso_jugador"]
TEMPORADA_LIGAS = 2025
LIGAS = {"PD": "La Liga", "PL": "Premier League", "BL1": "Bundesliga",
         "SA": "Serie A", "FL1": "Ligue 1"}
CATEGORIAS_LIGAS = list(LIGAS.values()) + ["Otras ligas", "Sin identificar"]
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
    '''Clave auxiliar: el texto original del Excel no se altera.'''
    if valor is None or pd.isna(valor):
        return ""
    texto = str(valor).lower().strip()
    # Se eliminan tildes con reemplazos para comparar nombres, sin cambiarlos en el Excel.
    acentos = {"a": "áàäâãåăą", "e": "éèëêěę", "i": "íìïî", "o": "óòöôõ",
               "u": "úùüû", "n": "ñńň", "c": "çćč", "y": "ýÿ",
               "s": "šş", "z": "žźż", "l": "ł", "d": "đ", "r": "ř",
               "g": "ğ", "t": "ť"}
    for letra, variantes in acentos.items():
        for variante in variantes:
            texto = texto.replace(variante, letra)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


def normalizar_pais(valor):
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
    for registro in perfiles.values():
        registro["pais_normalizado"] = normalizar_pais(registro["player"].get("nationality"))
    return perfiles


def equipos_guardados(cache):
    equipos = {}
    for consulta, respuesta in cache.items():
        if not consulta.startswith("teams?"):
            continue
        for registro in respuesta.get("response", []):
            equipo = registro.get("team", {})
            if equipo.get("national") and equipo.get("id"):
                equipos[normalizar_pais(equipo["name"])] = equipo["id"]
    return equipos


def buscar_candidatos(nombre, seleccion, perfiles, equipos):
    '''Solo coincidencias exactas o inclusión de nombres completos; sin fuzzy.'''
    buscado = normalizar(nombre)
    if not buscado:
        return []
    exactos, completos = [], []
    seleccion_normalizada = normalizar_pais(seleccion)
    equipo_id = equipos.get(seleccion_normalizada)
    for identificador, registro in perfiles.items():
        jugador = registro["player"]
        nacionalidad = registro.get("pais_normalizado") or normalizar_pais(jugador.get("nationality"))
        if nacionalidad != seleccion_normalizada and not (
            equipo_id and equipo_id in registro["selecciones"]
        ):
            continue
        nombre_api = normalizar(jugador.get("name"))
        nombre_pila = normalizar(jugador.get("firstname"))
        nombres = [nombre_api, normalizar(
            str(jugador.get("firstname") or "") + " " + str(jugador.get("lastname") or ""))]
        '''
        El Excel combina a veces nombre y apodo: Pedro Pedri / Pablo Gavi.
        Se construye únicamente a partir de nombres publicados por la API.
        '''
        if nombre_pila and len(nombre_api.split()) == 1:
            nombres.extend([nombre_pila + " " + nombre_api,
                            nombre_pila.split()[0] + " " + nombre_api,
                            nombre_api + " " + nombre_pila.split()[0]])
        # Min-Jae Kim y Minjae Kim son la misma secuencia sin espacios/guiones.
        if buscado in nombres or buscado.replace(" ", "") in [n.replace(" ", "") for n in nombres]:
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
    '''Añade columnas al DataFrame original manteniendo orden, índice y filas.'''
    perfiles, equipos = perfiles_guardados(cache), equipos_guardados(cache)
    fechas, alturas, pesos, ids, estados = [], [], [], [], []
    for indice in datos.index:
        fila = datos.loc[indice]
        opciones = buscar_candidatos(fila["nombre_jugador"], fila["seleccion_nacional"], perfiles, equipos)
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
                       normalizar_pais(grupo.loc[indice, "seleccion_nacional"]))
            if persona not in personas:
                personas.append(persona)
        if len(personas) > 1:
            datos.loc[grupo.index, NUEVAS] = pd.NA
            datos.loc[grupo.index, "estado_api"] = "ID compartido entre nombres distintos: revisar"
    return datos


def preparar_api(clave):
    '''Carga las respuestas guardadas y prepara la cabecera de autenticacion.'''
    try:
        with open(CACHE, "r", encoding="utf-8") as archivo:
            cache = json.load(archivo)
    except FileNotFoundError:
        cache = {}
    return {"headers": {"x-apisports-key": clave}, "cache": cache,
            "consultas": 0, "restantes": 100}


def consultar(api, endpoint, parametros=None):
    '''Consulta con requests; reutiliza las respuestas y controla la cuota.'''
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
    '''Punto 3: aprovecha la cache y busca por apellido solo los pendientes.'''
    jugadores = enriquecer(jugadores, api["cache"])
    apellidos = []
    cuota_comprobada = False
    try:
        for indice in jugadores.index:
            if pd.notna(jugadores.loc[indice, "fecha_nacimiento"]):
                continue
            # Una busqueda anterior puede haber completado tambien esta persona.
            actual = enriquecer(jugadores.loc[[indice]].copy(), api["cache"])
            if pd.notna(actual.loc[indice, "fecha_nacimiento"]):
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
    '''Punto 3 actualizado: un unico grafico con todas las selecciones.'''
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



def actualizar_pausa(api, cabeceras, bloqueado=False):
    '''Planifica la siguiente peticion segun la cuota comunicada por el servidor.'''
    cabeceras = {nombre.lower(): str(valor).strip() for nombre, valor in cabeceras.items()}
    restantes = cabeceras.get("x-requests-available-minute", cabeceras.get("x-requestsavailable", ""))
    reinicio = cabeceras.get("x-requestcounter-reset", "")
    espera = 6.2
    if restantes.isdigit() and reinicio.isdigit():
        # Reparte las peticiones que quedan hasta el siguiente reinicio.
        if int(restantes) == 0:
            espera = int(reinicio) + 0.2
        else:
            espera = int(reinicio) / (int(restantes) + 1) + 0.2
    if bloqueado:
        reintentar = cabeceras.get("retry-after", "")
        segundos = None
        if reintentar.isdigit():
            segundos = int(reintentar)
        elif reintentar:
            # HTTP tambien permite una fecha, por ejemplo Wed, 10 Dec ... GMT.
            try:
                segundos = max(0, parsedate_to_datetime(reintentar).timestamp() - time.time())
            except (TypeError, ValueError, OverflowError, OSError):
                pass
        if segundos is None:
            segundos = int(reinicio) if reinicio.isdigit() else 60
        espera = max(espera, segundos + 0.2, int(reinicio) + 0.2 if reinicio.isdigit() else 0)
    api["proxima_peticion"] = time.time() + espera


def esperar_peticion(api):
    '''Espera solo lo necesario; una respuesta en memoria no consume cuota.'''
    espera = max(0, api.get("proxima_peticion", 0) - time.time())
    if espera > 0:
        print(f"Esperando {espera:.1f} segundos para respetar la cuota de football-data.org...")
    while espera > 0:
        # Una espera larga nunca se recorta: se divide en tramos de hasta un minuto.
        time.sleep(min(60, espera))
        espera = max(0, api["proxima_peticion"] - time.time())


def consultar_football_data(api, endpoint, parametros=None):
    '''Peticiones de football-data, reutilizadas en memoria durante la ejecucion.'''
    if parametros is None:
        parametros = {}
    identificador = endpoint + "?" + json.dumps(parametros, sort_keys=True)
    if identificador in api["respuestas"]:
        return api["respuestas"][identificador]
    for intento in range(3):
        esperar_peticion(api)
        api["consultas"] += 1
        try:
            respuesta = requests.get("https://api.football-data.org/v4/" + endpoint,
                                     headers=api["headers"], params=parametros, timeout=30)
            actualizar_pausa(api, respuesta.headers, respuesta.status_code == 429)
            if respuesta.status_code == 429:
                if intento < 2:
                    continue
                raise RuntimeError("Limite de football-data.org alcanzado tras tres intentos; se conservan los resultados obtenidos.")
            if respuesta.status_code in [401, 403]:
                raise RuntimeError(f"Acceso denegado a {endpoint}: revisa el token y las temporadas de tu plan.")
            respuesta.raise_for_status()
            contenido = respuesta.json()
        except (requests.RequestException, ValueError):
            api["proxima_peticion"] = max(api.get("proxima_peticion", 0), time.time() + 6.2)
            raise RuntimeError(f"No se pudo consultar football-data.org: {endpoint}.")
        if not isinstance(contenido, dict) or contenido.get("errorCode"):
            raise RuntimeError(f"Respuesta incorrecta de football-data.org: {endpoint}.")
        api["respuestas"][identificador] = contenido
        return contenido


def normalizar_club(nombre):
    '''Compara nombres oficiales y abreviados sin asignar ligas manualmente.'''
    palabras = normalizar(nombre).split()
    quitar = ["fc", "cf", "afc", "ac", "sc", "as", "ss", "ssc", "acf", "cfc",
              "rc", "cd", "ud", "us", "sv", "vfb", "vfl", "osc", "f", "c",
              "club", "football", "calcio", "de", "balompie"]
    clave = " ".join(palabra for palabra in palabras if palabra not in quitar)
    alias = {"atalanta bergamo": "atalanta", "inter": "internazionale milano",
             "internazionale": "internazionale milano", "bayern munich": "bayern munchen",
             "paris sg": "paris saint germain", "psg": "paris saint germain",
             "real sociedad futbol": "real sociedad", "strasbourg alsace": "strasbourg",
             "rennes": "stade rennais", "reims": "stade reims", "estac troyes": "troyes",
             "deportivo alaves": "alaves", "espanyol barcelona": "espanyol",
             "athletic bilbao": "athletic", "athletic club": "athletic",
             "borussia monchengladbach": "borussia monchengladbach"}
    return alias.get(clave, clave)


def registrar_plantilla(equipo, perfiles, selecciones, filas, liga=None):
    '''Adapta un squad al cruce de nombres ya utilizado en el script.'''
    for jugador in equipo.get("squad", []) or []:
        identificador = jugador.get("id")
        if identificador is None or not jugador.get("name"):
            continue
        if identificador not in perfiles:
            perfiles[identificador] = {"player": {}, "selecciones": []}
        registro = perfiles[identificador]
        valores = {"id": identificador, "name": jugador["name"],
                   "firstname": jugador.get("firstName"), "lastname": jugador.get("lastName"),
                   "nationality": jugador.get("nationality"),
                   "birth": {"date": jugador.get("dateOfBirth")}}
        for campo, valor in valores.items():
            if valor is not None and (campo != "birth" or valor["date"]):
                registro["player"][campo] = valor
        registro["pais_normalizado"] = normalizar_pais(registro["player"].get("nationality"))
        if liga is None:
            selecciones[normalizar_pais(equipo["name"])] = equipo["id"]
            if equipo["id"] not in registro["selecciones"]:
                registro["selecciones"].append(equipo["id"])
        else:
            filas.append({"fd_player_id": identificador, "nombre_api": jugador["name"],
                          "club_api": equipo["name"], "liga": liga})


def descargar_football_data(token):
    '''Obtiene clubes y plantillas por grupos; no escribe archivos ni exige varios dias.'''
    api = {"headers": {"X-Auth-Token": token}, "respuestas": {}, "consultas": 0}
    perfiles, selecciones, catalogo, filas, avisos = {}, {}, [], [], []
    ligas_completas = []
    competiciones = list(LIGAS)
    for codigo in competiciones:
        liga = LIGAS.get(codigo, "Otras ligas")
        try:
            print(f"Consultando clubes de {codigo}, temporada {TEMPORADA_LIGAS}...")
            contenido = consultar_football_data(api, f"competitions/{codigo}/teams",
                                               {"season": TEMPORADA_LIGAS})
            temporada = contenido.get("season", {}).get("startDate", "")
            if temporada and int(temporada[:4]) != TEMPORADA_LIGAS:
                raise RuntimeError(f"{codigo}: la respuesta no corresponde a la temporada solicitada.")
            equipos = contenido.get("teams", [])
            if not equipos:
                raise RuntimeError(f"{codigo}: no se han obtenido clubes.")
        except RuntimeError as error:
            avisos.append(str(error))
            continue
        completa = True
        for equipo in equipos:
            # Tambien se conservan shortName y nombre oficial para el cruce de clubes.
            for nombre in [equipo.get("name"), equipo.get("shortName")]:
                if nombre:
                    catalogo.append({"clave_club": normalizar_club(nombre),
                                     "club_api": equipo["name"], "liga": liga})
            try:
                if "squad" not in equipo or equipo["squad"] is None:
                    print(f"Recuperando plantilla de {equipo['name']}...")
                    equipo = consultar_football_data(api, f"teams/{equipo['id']}")
                registrar_plantilla(equipo, perfiles, selecciones, filas, liga)
                if not equipo.get("squad"):
                    completa = False
                    avisos.append(f"Sin plantilla disponible: {equipo.get('name')}.")
            except RuntimeError as error:
                completa = False
                avisos.append(str(error))
        if completa:
            ligas_completas.append(liga)
    try:
        mundial = consultar_football_data(api, "competitions/WC/teams", {"season": 2026})
        temporada = mundial.get("season", {}).get("startDate", "")
        if temporada and int(temporada[:4]) != 2026:
            raise RuntimeError("La lista de selecciones no corresponde al Mundial 2026.")
        if not mundial.get("teams"):
            raise RuntimeError("No se han obtenido las selecciones del Mundial 2026.")
        for equipo in mundial["teams"]:
            try:
                if "squad" not in equipo or equipo["squad"] is None:
                    print(f"Recuperando seleccion {equipo['name']}...")
                    equipo = consultar_football_data(api, f"teams/{equipo['id']}")
                registrar_plantilla(equipo, perfiles, selecciones, filas)
            except RuntimeError as error:
                avisos.append(str(error))
    except RuntimeError as error:
        avisos.append(str(error))
    print(f"Consultas a football-data.org: {api['consultas']}")
    for aviso in avisos:
        print("AVISO:", aviso)
    plantillas = pd.DataFrame(filas, columns=["fd_player_id", "nombre_api", "club_api", "liga"])
    return perfiles, selecciones, catalogo, plantillas, ligas_completas


def completar_football_data(jugadores, perfiles, selecciones):
    '''Completa nacimientos sin confundir los identificadores de las dos APIs.'''
    jugadores["fd_player_id"] = None
    jugadores["fuente_fecha"] = "No disponible"
    jugadores.loc[jugadores["fecha_nacimiento"].notna(), "fuente_fecha"] = "API-FOOTBALL (cache)"
    for indice in jugadores.index:
        fila = jugadores.loc[indice]
        opciones = buscar_candidatos(fila["nombre_jugador"], fila["seleccion_nacional"], perfiles, selecciones)
        if len(opciones) != 1:
            continue
        identificador = opciones[0]
        jugadores.loc[indice, "fd_player_id"] = identificador
        fecha = pd.to_datetime((perfiles[identificador]["player"].get("birth") or {}).get("date"), errors="coerce")
        if pd.isna(fecha) or not pd.to_datetime("1940-01-01") <= fecha <= pd.to_datetime("2012-12-31"):
            continue
        anterior = jugadores.loc[indice, "fecha_nacimiento"]
        if pd.notna(anterior) and anterior != fecha:
            jugadores.loc[indice, "fecha_nacimiento"] = pd.NaT
            jugadores.loc[indice, "fuente_fecha"] = "Conflicto entre APIs: revisar"
        else:
            jugadores.loc[indice, "fecha_nacimiento"] = fecha
            jugadores.loc[indice, "fuente_fecha"] = "football-data.org"
    # Dos personas distintas no pueden recibir automaticamente el mismo ID.
    repetidos = jugadores["fd_player_id"].notna() & jugadores["fd_player_id"].duplicated(keep=False)
    for _, grupo in jugadores.loc[repetidos].groupby("fd_player_id"):
        personas = grupo[["nombre_jugador", "seleccion_nacional"]].drop_duplicates()
        if len(personas) > 1:
            jugadores.loc[grupo.index, "fecha_nacimiento"] = pd.NaT
            jugadores.loc[grupo.index, "fuente_fecha"] = "ID compartido: revisar"
            jugadores.loc[grupo.index, "fd_player_id"] = None
    return jugadores


def asignar_ligas(jugadores, catalogo):
    '''La liga corresponde al club del Excel, no al club actual del perfil.'''
    clubes = {}
    for registro in catalogo:
        clave = registro["clave_club"]
        if clave not in clubes:
            clubes[clave] = []
        if registro["liga"] not in clubes[clave]:
            clubes[clave].append(registro["liga"])
    jugadores["liga"] = "Sin identificar"
    for indice in jugadores.index:
        opciones = clubes.get(normalizar_club(jugadores.loc[indice, "club_jugador"]), [])
        if len(opciones) == 1:
            jugadores.loc[indice, "liga"] = opciones[0]
    return jugadores


def crear_censo_mundial(excel, perfiles, selecciones, plantillas, ligas_completas):
    '''Censo API y cruce por ID: no se descarta a nadie por no coincidir su nombre.'''
    nombres_selecciones = {}
    for seleccion in excel["seleccion_nacional"].dropna().unique():
        nombres_selecciones[normalizar_pais(seleccion)] = seleccion
    filas = []
    for identificador, registro in perfiles.items():
        if not registro["selecciones"]:
            continue  # Jugador de una liga que no esta en las plantillas del Mundial.
        jugador = registro["player"]
        pertenencias = plantillas.loc[plantillas["fd_player_id"].eq(identificador)]
        ligas = pertenencias["liga"].drop_duplicates().tolist()
        liga = "Sin identificar"
        if len(ligas) == 1:
            liga = ligas[0]
        elif not ligas and len(ligas_completas) == len(LIGAS):
            liga = "Otras ligas"
        apoyo = excel.loc[excel["fd_player_id"].eq(identificador)]
        partidos = float("nan")
        if not apoyo.empty:
            valores = pd.to_numeric(apoyo["partidos_jugados"], errors="coerce").dropna().unique()
            if len(valores) == 1:
                partidos = valores[0]
        for seleccion, equipo_id in selecciones.items():
            if equipo_id not in registro["selecciones"]:
                continue
            filas.append({"nombre_jugador": jugador["name"],
                          "seleccion_nacional": nombres_selecciones.get(seleccion, seleccion.title()),
                          "fd_player_id": identificador,
                          "fecha_nacimiento": (jugador.get("birth") or {}).get("date"),
                          "club_jugador": " / ".join(pertenencias["club_api"].drop_duplicates()),
                          "liga": liga, "partidos_jugados": partidos})
    if not filas:
        raise RuntimeError("No hay plantillas del Mundial disponibles; no se puede formar su censo.")
    censo = pd.DataFrame(filas).drop_duplicates(["fd_player_id", "seleccion_nacional"])
    censo["fecha_nacimiento"] = pd.to_datetime(censo["fecha_nacimiento"], errors="coerce")
    print(f"Censo API: {len(censo)} jugadores de {censo['seleccion_nacional'].nunique()} selecciones.")
    if censo["seleccion_nacional"].nunique() != 48:
        print("AVISO: la API no ha proporcionado las 48 selecciones; el censo es parcial.")
    tamanos = censo["seleccion_nacional"].value_counts()
    for seleccion in tamanos[tamanos.ne(26)].index:
        print(f"AVISO: {seleccion} tiene {tamanos[seleccion]} jugadores en la API; se conservan todos, sin eliminar posibles reemplazos.")
    if len(censo) != len(excel.drop_duplicates(["nombre_jugador", "seleccion_nacional"])):
        print("AVISO: el censo de la API difiere del Excel; los denominadores y los graficos usan el censo API.")
    sin_fecha = censo.loc[censo["fecha_nacimiento"].isna(), ["nombre_jugador", "seleccion_nacional"]]
    if not sin_fecha.empty:
        print("Fechas no disponibles en la API:")
        print(sin_fecha.to_string(index=False))
    print("Las pertenencias a ligas corresponden a las plantillas devueltas por la API, no prueban el club en junio de 2026.")
    return censo


def analizar_ligas(jugadores, plantillas):
    '''Punto 4: representacion global, por seleccion y comparacion con 2018/2022.'''
    censo = jugadores.drop_duplicates(["nombre_jugador", "seleccion_nacional"]).copy()
    censo["disputo"] = pd.to_numeric(censo["partidos_jugados"], errors="coerce").gt(0)
    partidos_desconocidos = pd.to_numeric(censo["partidos_jugados"], errors="coerce").isna().sum()
    categorias = CATEGORIAS_LIGAS
    convocados = censo["liga"].value_counts().reindex(categorias, fill_value=0)
    disputaron = censo.loc[censo["disputo"], "liga"].value_counts().reindex(categorias, fill_value=0)
    resumen = pd.DataFrame({"convocados": convocados, "disputaron": disputaron})
    resumen["plantilla_api_actual"] = plantillas.drop_duplicates(["liga", "fd_player_id"])["liga"].value_counts().reindex(categorias, fill_value=0)
    resumen.loc[["Otras ligas", "Sin identificar"], "plantilla_api_actual"] = float("nan")
    # Interseccion explicita entre las plantillas descargadas y el Excel del Mundial.
    resumen["coincidencias_plantilla_actual"] = 0
    resumen["participantes_plantilla_actual"] = 0
    if "fd_player_id" in censo.columns:
        for liga in LIGAS.values():
            identificadores = plantillas.loc[plantillas["liga"].eq(liga), "fd_player_id"].dropna().unique()
            coincidencias = censo["liga"].eq(liga) & censo["fd_player_id"].isin(identificadores)
            resumen.loc[liga, "coincidencias_plantilla_actual"] = coincidencias.sum()
            resumen.loc[liga, "participantes_plantilla_actual"] = (coincidencias & censo["disputo"]).sum()
    por_seleccion = pd.crosstab(censo["seleccion_nacional"], censo["liga"]).reindex(columns=categorias, fill_value=0)
    porcentajes = por_seleccion.div(por_seleccion.sum(axis=1), axis=0).mul(100)
    total = len(censo)
    grandes = int(censo["liga"].isin(list(LIGAS.values())).sum())
    desconocidos = int(censo["liga"].eq("Sin identificar").sum())
    historico = pd.DataFrame({"Mundial": [2018, 2022, 2026],
        "Jugadores totales": [736, 831, total], "Cinco grandes ligas": [385, 417, grandes]})
    historico["Porcentaje"] = historico["Cinco grandes ligas"] / historico["Jugadores totales"] * 100
    print("\nPUNTO 4. Distribucion por liga (convocados y participantes efectivos)")
    if partidos_desconocidos:
        print(f"AVISO: faltan partidos_jugados para {partidos_desconocidos} personas. Los recuentos de participantes efectivos son minimos confirmados.")
    print(resumen.to_string())
    print("\nDistribucion por seleccion (numero de convocados):")
    print(por_seleccion.to_string())
    print("\nDistribucion por seleccion (% de sus convocados):")
    print(porcentajes.round(1).to_string())
    print("\nComparacion historica; 2026 incluye solo pertenencias confirmadas:")
    print(historico.round(2).to_string(index=False))
    print(f"Referencia de clubes: temporada iniciada en {TEMPORADA_LIGAS}; las plantillas API consultadas son actuales.")
    if desconocidos:
        print(f"Quedan {desconocidos} clubes de jugadores sin clasificar. No se incluyen automaticamente en otras ligas.")
    conocidas = resumen.loc[list(LIGAS.values()), "convocados"]
    if conocidas.sum():
        lideres = ", ".join(conocidas[conocidas.eq(conocidas.max())].index)
        print(f"Liga(s) con mas convocados identificados: {lideres}, con {conocidas.max()}.")
    if total:
        minimo, maximo = grandes / total * 100, (grandes + desconocidos) / total * 100
        print(f"Cinco grandes ligas: {grandes}/{total} convocados; porcentaje entre {minimo:.2f}% y {maximo:.2f}%.")
        for anio, porcentaje in [(2018, 385 / 736 * 100), (2022, 417 / 831 * 100)]:
            if maximo < porcentaje:
                resultado = "menor incluso considerando todos los desconocidos"
            elif minimo > porcentaje:
                resultado = "mayor incluso excluyendo todos los desconocidos"
            elif desconocidos:
                resultado = "todavia no comparable de forma concluyente"
            else:
                resultado = "igual"
            print(f"Respecto a {anio} ({porcentaje:.2f}%): la proporcion de 2026 es {resultado}.")
    print("El aumento de selecciones cambia el total: se comparan porcentajes ademas de cantidades.")
    print("Una variacion describe la representacion; no demuestra que la ampliacion sea su causa.")

    figura, ejes = plt.subplots(1, 2, figsize=(15, 6))
    resumen[["convocados", "disputaron"]].plot.bar(ax=ejes[0], color=["steelblue", "darkorange"])
    ejes[0].set(title="Representacion de las ligas en el Mundial 2026", xlabel="Liga", ylabel="Jugadores")
    if partidos_desconocidos:
        ejes[0].legend(["Convocados", "Disputaron: minimo confirmado"])
    ejes[0].tick_params(axis="x", labelrotation=45)
    barras = ejes[1].bar(historico["Mundial"].astype(str), historico["Porcentaje"], color=["gray", "gray", "steelblue"])
    ejes[1].bar_label(barras, labels=[f"{v:.1f}%" for v in historico["Porcentaje"]], padding=3)
    if total and desconocidos:
        ejes[1].errorbar(2, minimo, yerr=[[0], [maximo - minimo]], fmt="none", color="black", capsize=6)
    ejes[1].set(title="Peso de las cinco grandes ligas", xlabel="Mundial", ylabel="% de convocados", ylim=(0, 105))
    figura.text(0.5, 0.01, "2026: barra = minimo confirmado; intervalo = posibles valores si faltan ligas por identificar.", ha="center")
    figura.tight_layout(rect=(0, 0.05, 1, 1))
    if not por_seleccion.empty:
        figura_selecciones, eje = plt.subplots(figsize=(12, max(6, len(por_seleccion) * 0.32)))
        porcentajes.plot.barh(stacked=True, ax=eje, color=["steelblue", "darkorange", "seagreen", "firebrick", "mediumpurple", "silver", "black"])
        eje.set(title="Ligas de los convocados por seleccion · Mundial 2026", xlabel="% de convocados", ylabel="Seleccion", xlim=(0, 100))
        eje.legend(title="Liga", bbox_to_anchor=(1.01, 1), loc="upper left")
        figura_selecciones.tight_layout()
    return resumen, por_seleccion, historico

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

if st.runtime.exists():
    st.set_page_config(page_title="Mundial 2026 - Estadios",page_icon="⚽",layout="wide")
    # PUNTO 6. Extraccion de coordenadas mediante OpenStreetMap

    # Cargamos el Excel de estadios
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
    with st.spinner("Cargando las coordenadas de los estadios..."):
        for i, fila in estadios.iterrows():

            nombre = fila["estadio"]
            ciudad = fila["ciudad"]
            pais = fila["pais"]

            codigo = codigos_paises[pais.strip().lower()]

            nombres = [nombre.split("(")[1].split(")")[0].strip()] if "(" in nombre else [nombre.strip()]

            # Añadimos los nombres alternativos del diccionario
            nombres = nombres_alternativos.get(ciudad.strip().lower(), []) + nombres

            # Eliminamos nombres repetidos
            nombres = list(dict.fromkeys(nombres))

            for nombre in nombres:

                parametros = {
                    "q": f"{nombre}, {ciudad}",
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

    col1, col2, col3 = st.columns(3)

    col1.metric("Estadios", len(datos_mapa))
    col2.metric("Partidos", int(datos_mapa["num_partidos"].sum()))
    col3.metric("Goles", int(datos_mapa["num_goles"].sum()))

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
        size_max=28,
        height=750,
        color_continuous_scale="Viridis",
        labels={"num_partidos": "Partidos disputados","num_goles": "Goles marcados","ciudad": "Ciudad","pais": "Pais"},
        title="Distribucion de partidos y goles por estadio")

    # Mostramos el mapa en Streamlit
    st.plotly_chart(fig, use_container_width=True)

if __name__ == "__main__" and not st.runtime.exists():
    # Ejecutar: python entrega_4.py. Solo se modifican datos en memoria al usar football-data.
    jugadores = pd.read_excel(EXCEL)
    requeridas = {"nombre_jugador", "seleccion_nacional", "club_jugador", "partidos_jugados"}
    if not requeridas.issubset(jugadores.columns) or jugadores.empty:
        raise ValueError("El Excel necesita jugadores, seleccion, club y partidos_jugados.")
    api = preparar_api("")
    jugadores = enriquecer(jugadores, api["cache"])
    print("Opcion recomendada: football-data.org. Su token es distinto al de API-FOOTBALL.")
    token = input("Token football-data.org (Enter para usar API-FOOTBALL/cache): ").strip()
    catalogo = []
    plantillas = pd.DataFrame(columns=["fd_player_id", "nombre_api", "club_api", "liga"])
    if token:
        perfiles, selecciones, catalogo, plantillas, ligas_completas = descargar_football_data(token)
        jugadores = completar_football_data(jugadores, perfiles, selecciones)
        jugadores = crear_censo_mundial(jugadores, perfiles, selecciones, plantillas, ligas_completas)
    else:
        clave = input("API-FOOTBALL key (Enter para analizar solo la cache): ").strip()
        if clave:
            api["headers"]["x-apisports-key"] = clave
            jugadores = extraer_jugadores(jugadores, api)
        print("Sin token de football-data.org no se descarga el catalogo de ligas del punto 4.")
    if not token:
        jugadores = asignar_ligas(jugadores, catalogo)
    print(jugadores[["nombre_jugador", "fecha_nacimiento", "liga"]].to_string(index=False))
    graficar_nacimientos(jugadores)
    analizar_ligas(jugadores, plantillas)
    plt.show()
