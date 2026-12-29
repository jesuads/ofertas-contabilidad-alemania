import os
import re
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit
import requests
from bs4 import BeautifulSoup
import pandas as pd

EXCEL_FILE = "ofertas_contabilidad_alemania.xlsx"

KEYWORDS = [
    "accountant", "accounting", "controller", "controlling",
    "ifrs", "finance manager", "accounts payable", "accounts receivable",
    "bookkeeper", "audit", "tax", "consolidation", "ledger"
]
KEYWORD_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(k) for k in sorted(KEYWORDS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

HEADERS_HTTP = {"User-Agent": "Mozilla/5.0 (compatible; JobTrackerBot/1.0)"}

DE_LOCATIONS = [
    "germany", "deutschland", "berlin", "munich", "münchen", "hamburg",
    "frankfurt", "cologne", "köln", "stuttgart", "düsseldorf", "dusseldorf",
    "leipzig", "dresden", "hannover", "nuremberg", "nürnberg", "bonn",
    "bremen", "essen", "dortmund", "mannheim", "karlsruhe", "augsburg",
    "wiesbaden", "freiburg", "heidelberg", "potsdam", "lübeck", "luebeck",
]
DE_LOC_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(x) for x in sorted(DE_LOCATIONS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

NON_DE_LOCATIONS = [
    "europe", "eu", "emea", "remote - eu", "remote europe", "austria", "österreich",
    "switzerland", "schweiz", "france", "spain", "españa", "italy", "italia",
    "netherlands", "nederland", "belgium", "poland", "portugal", "ireland",
    "uk", "united kingdom", "london", "sweden", "norway", "denmark", "czech",
    "amsterdam", "zurich", "vienna", "madrid", "paris",
]
NON_DE_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(x) for x in sorted(NON_DE_LOCATIONS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

STRICT_GERMAN_REQ = re.compile(
    r"\b(?:"
    r"fluent\s+german|native\s+german|german\s+(?:c1|c2)|deutsch\s+(?:c1|c2)|"
    r"verhandlungssicher(?:es)?\s+deutsch|muttersprache\s+deutsch|flie(?:ß|ss)end\s+deutsch"
    r")\b",
    re.IGNORECASE,
)

GERMAN_MARKERS = {
    "und", "für", "mit", "der", "die", "das", "ein", "eine", "bei", "zur",
    "zum", "sowie", "oder", "deine", "deinen", "ihre", "ihren", "buchhaltung",
    "bilanzbuchhalter", "steuerberater", "gehalt", "aufgaben", "profil",
    "kenntnisse", "erfahrung", "abschluss", "deutschkenntnisse",
}

ENGLISH_MARKERS = {
    "the", "and", "for", "with", "you", "your", "will", "role", "team",
    "accounting", "financial", "reporting", "experience", "requirements",
    "responsibilities", "skills", "month", "year", "company", "work",
}

TOKEN_RE = re.compile(r"[a-zA-ZÀ-ÿ]+")
TAG_RE = re.compile(r"<[^>]+>")


def normalizar_link(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    try:
        parts = urlsplit(url)
        scheme = (parts.scheme or "https").lower()
        netloc = parts.netloc.lower()
        path = parts.path.rstrip("/") or "/"
        return urlunsplit((scheme, netloc, path, "", ""))
    except Exception:
        return url


def fetch_con_reintentos(url: str, intentos: int = 3, timeout: int = 15):
    for i in range(intentos):
        try:
            resp = requests.get(url, headers=HEADERS_HTTP, timeout=timeout)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            if i == intentos - 1:
                print(f"[WARN] Fallo al pedir {url}: {exc}")
                return None
    return None


def es_relevante(titulo: str) -> bool:
    return bool(KEYWORD_PATTERN.search(titulo or ""))


def es_alemania(ubicacion: str) -> bool:
    loc = (ubicacion or "").strip()
    if not loc:
        return False
    has_de = bool(DE_LOC_PATTERN.search(loc))
    has_non_de = bool(NON_DE_PATTERN.search(loc))
    if has_non_de and not re.search(r"\b(?:germany|deutschland)\b", loc, re.IGNORECASE):
        return False
    return has_de


def limpiar_html_rapido(texto: str) -> str:
    if not texto:
        return ""
    sin_tags = TAG_RE.sub(" ", texto)
    return re.sub(r"\s+", " ", sin_tags).strip()


def es_solo_ingles(texto: str, exigir_umbral_largo: bool = True) -> bool:
    limpio = limpiar_html_rapido(texto).lower()
    if not limpio:
        return False

    if STRICT_GERMAN_REQ.search(limpio):
        return False

    tokens = TOKEN_RE.findall(limpio)
    if not tokens:
        return False

    de_hits = sum(1 for tok in tokens if tok in GERMAN_MARKERS)
    en_hits = sum(1 for tok in tokens if tok in ENGLISH_MARKERS)

    if not exigir_umbral_largo:
        return en_hits >= 1 and de_hits == 0

    # Permite algún marcador alemán aislado si el inglés domina claramente
    if en_hits < 2:
        return False
    return de_hits == 0 or (en_hits >= de_hits * 3 and de_hits <= 2)


def obtener_arbeitnow():
    resultados = []
    for page in range(1, 10):
        url = f"https://www.arbeitnow.com/api/job-board-api?page={page}"
        resp = fetch_con_reintentos(url)
        if resp is None:
            break
        try:
            data = resp.json().get("data", [])
        except ValueError:
            break
        if not data:
            break

        for job in data:
            titulo = (job.get("title") or "").strip()
            ubicacion = (job.get("location") or "").strip()
            descripcion = job.get("description") or ""
            tags = " ".join(job.get("tags") or [])

            if not es_relevante(titulo):
                continue
            if not es_alemania(ubicacion):
                continue
            if not es_solo_ingles(f"{titulo} {tags} {descripcion}", exigir_umbral_largo=True):
                continue

            link = normalizar_link(job.get("url") or "")
            if not link:
                continue

            resultados.append({
                "Fecha": datetime.now().strftime("%Y-%m-%d"),
                "Header": titulo,
                "Empresa": (job.get("company_name") or "").strip(),
                "Ubicacion": ubicacion,
                "Fuente": "Arbeitnow",
                "Link": link,
            })
    return resultados


def obtener_englishjobs():
    resultados = []
    url = "https://englishjobs.de/jobs/accounting"
    resp = fetch_con_reintentos(url)
    if resp is None:
        return resultados

    soup = BeautifulSoup(resp.text, "html.parser")
    vistos = set()
    for a in soup.select("a[href]"):
        href = (a.get("href") or "").strip()
        titulo = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if len(titulo) <= 8:
            continue
        if not ("/job" in href or "/in/" in href):
            continue
        if not es_relevante(titulo):
            continue
        if not es_solo_ingles(titulo, exigir_umbral_largo=False):
            continue

        link = href if href.startswith("http") else f"https://englishjobs.de{href}"
        link = normalizar_link(link)
        if not link or link in vistos:
            continue
        vistos.add(link)

        resultados.append({
            "Fecha": datetime.now().strftime("%Y-%m-%d"),
            "Header": titulo,
            "Empresa": "",
            "Ubicacion": "Germany (check listing)",
            "Fuente": "EnglishJobs.de",
            "Link": link,
        })
    return resultados


def actualizar_excel(nuevas_ofertas):
    df_nuevo = pd.DataFrame(nuevas_ofertas)
    if df_nuevo.empty:
        print("No se encontraron ofertas nuevas en Alemania y en inglés hoy.")
        return

    df_nuevo["_link_norm"] = df_nuevo["Link"].map(normalizar_link)

    if os.path.exists(EXCEL_FILE):
        try:
            df_existente = pd.read_excel(EXCEL_FILE)
            antes = len(df_existente)
            df_existente["_link_norm"] = df_existente["Link"].map(normalizar_link)
            df_total = pd.concat([df_existente, df_nuevo], ignore_index=True)
        except Exception as exc:
            print(f"[WARN] No se pudo leer {EXCEL_FILE} ({exc}); se crea uno nuevo.")
            antes = 0
            df_total = df_nuevo
    else:
        antes = 0
        df_total = df_nuevo

    df_total.drop_duplicates(subset=["_link_norm"], keep="first", inplace=True)
    df_total.drop(columns=["_link_norm"], inplace=True)
    df_total.to_excel(EXCEL_FILE, index=False)
    print(f"Listo. Nuevas: {len(df_total) - antes} | Total: {len(df_total)}")


if __name__ == "__main__":
    ofertas = []
    ofertas.extend(obtener_arbeitnow())
    ofertas.extend(obtener_englishjobs())
    actualizar_excel(ofertas)
