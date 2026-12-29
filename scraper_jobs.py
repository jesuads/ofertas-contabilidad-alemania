import os
import re
from datetime import datetime
import requests
from bs4 import BeautifulSoup
import pandas as pd

EXCEL_FILE = "ofertas_contabilidad_alemania.xlsx"
KEYWORDS = [
    "accountant", "accounting", "controller", "controlling",
    "ifrs", "finance manager", "accounts payable", "accounts receivable",
    "bookkeeper", "audit", "tax", "consolidation", "ledger"
]
HEADERS_HTTP = {"User-Agent": "Mozilla/5.0 (compatible; JobTrackerBot/1.0)"}

# Ciudades y regiones habituales en Alemania
DE_LOCATIONS = [
    "germany", "deutschland", "berlin", "munich", "münchen", "hamburg",
    "frankfurt", "cologne", "köln", "stuttgart", "düsseldorf", "dusseldorf",
    "leipzig", "dresden", "hannover", "nuremberg", "nürnberg", "bonn",
    "bremen", "essen", "dortmund", "mannheim", "karlsruhe", "augsburg",
    "wiesbaden", "freiburg", "heidelberg", "potsdam", "lübeck", "luebeck"
]

# Señales claras de otros países / Europa general
NON_DE_LOCATIONS = [
    "europe", "eu", "emea", "remote - eu", "remote europe", "austria", "österreich",
    "switzerland", "schweiz", "france", "spain", "españa", "italy", "italia",
    "netherlands", "nederland", "belgium", "poland", "portugal", "ireland",
    "uk", "united kingdom", "london", "sweden", "norway", "denmark", "czech"
]

# Palabras típicas de ofertas redactadas en alemán (para descartar bilingües/DE)
GERMAN_MARKERS = {
    "und", "für", "mit", "der", "die", "das", "ein", "eine", "bei", "zur",
    "zum", "im", "in", "auf", "als", "sowie", "oder", "deine", "deinen",
    "ihre", "ihren", "buchhaltung", "bilanzbuchhalter", "steuerberater",
    "gehalt", "aufgaben", "profil", "kenntnisse", "erfahrung", "abschluss",
    "deutschkenntnisse", "fließend", "verhandlungssicher", "muttersprache"
}

ENGLISH_MARKERS = {
    "the", "and", "for", "with", "you", "your", "will", "role", "team",
    "accounting", "financial", "reporting", "experience", "requirements",
    "responsibilities", "skills", "month", "year", "company", "work"
}


def es_relevante(titulo: str) -> bool:
    t = (titulo or "").lower()
    return any(k in t for k in KEYWORDS)


def es_alemania(ubicacion: str) -> bool:
    loc = (ubicacion or "").lower().strip()
    if not loc:
        return False
    if any(bad in loc for bad in NON_DE_LOCATIONS) and "germany" not in loc and "deutschland" not in loc:
        return False
    return any(ok in loc for ok in DE_LOCATIONS)


def limpiar_html(texto: str) -> str:
    if not texto:
        return ""
    return BeautifulSoup(texto, "html.parser").get_text(" ", strip=True)


def es_solo_ingles(texto: str) -> bool:
    limpio = limpiar_html(texto).lower()
    if not limpio:
        return False

    # Si exige explícitamente alemán fluido/nativo, descartar
    if re.search(r"\b(fluent german|native german|german c1|german c2|deutsch c1|deutsch c2|verhandlungssicher(es)? deutsch)\b", limpio):
        return False

    # Caracteres típicos del alemán
    if re.search(r"[äöüß]", limpio):
        return False

    tokens = re.findall(r"[a-zA-ZÀ-ÿ]+", limpio)
    if not tokens:
        return False

    de_hits = sum(1 for tok in tokens if tok in GERMAN_MARKERS)
    en_hits = sum(1 for tok in tokens if tok in ENGLISH_MARKERS)

    # Requiere presencia clara de inglés y ausencia/mínimo de marcadores alemanes
    return en_hits >= 2 and de_hits == 0


def obtener_arbeitnow():
    resultados = []
    for page in range(1, 10):
        url = f"https://www.arbeitnow.com/api/job-board-api?page={page}"
        resp = requests.get(url, timeout=15)
        if resp.status_code != 200:
            break
        data = resp.json().get("data", [])
        if not data:
            break

        for job in data:
            titulo = job.get("title", "")
            ubicacion = job.get("location", "")
            descripcion = job.get("description", "")
            tags = " ".join(job.get("tags", []) or [])

            if not es_relevante(titulo):
                continue
            if not es_alemania(ubicacion):
                continue
            if not es_solo_ingles(f"{titulo} {tags} {descripcion}"):
                continue

            resultados.append({
                "Fecha": datetime.now().strftime("%Y-%m-%d"),
                "Header": titulo.strip(),
                "Empresa": job.get("company_name", ""),
                "Ubicacion": ubicacion,
                "Fuente": "Arbeitnow",
                "Link": job.get("url", "")
            })
    return resultados


def obtener_englishjobs():
    resultados = []
    url = "https://englishjobs.de/jobs/accounting"
    resp = requests.get(url, headers=HEADERS_HTTP, timeout=15)
    if resp.status_code != 200:
        return resultados

    soup = BeautifulSoup(resp.text, "html.parser")
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        titulo = a.get_text(" ", strip=True)
        if len(titulo) > 8 and ("/job" in href or "/in/" in href) and es_relevante(titulo):
            if not es_solo_ingles(titulo):
                continue
            link = href if href.startswith("http") else f"https://englishjobs.de{href}"
            resultados.append({
                "Fecha": datetime.now().strftime("%Y-%m-%d"),
                "Header": titulo,
                "Empresa": "",
                "Ubicacion": "Germany",
                "Fuente": "EnglishJobs.de",
                "Link": link
            })
    return resultados


def actualizar_excel(nuevas_ofertas):
    df_nuevo = pd.DataFrame(nuevas_ofertas)
    if df_nuevo.empty:
        print("No se encontraron ofertas nuevas en Alemania y en inglés hoy.")
        return

    if os.path.exists(EXCEL_FILE):
        df_existente = pd.read_excel(EXCEL_FILE)
        antes = len(df_existente)
        df_total = pd.concat([df_existente, df_nuevo], ignore_index=True)
    else:
        antes = 0
        df_total = df_nuevo

    df_total.drop_duplicates(subset=["Link"], keep="first", inplace=True)
    df_total.to_excel(EXCEL_FILE, index=False)
    print(f"Listo. Nuevas: {len(df_total) - antes} | Total: {len(df_total)}")


if __name__ == "__main__":
    ofertas = []
    ofertas.extend(obtener_arbeitnow())
    ofertas.extend(obtener_englishjobs())
    actualizar_excel(ofertas)
