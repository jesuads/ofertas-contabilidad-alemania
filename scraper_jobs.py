import os
from datetime import datetime
import requests
from bs4 import BeautifulSoup
import pandas as pd

EXCEL_FILE = "ofertas_contabilidad_alemania.xlsx"
KEYWORDS = [
    "accountant", "accounting", "controller", "controlling",
    "ifrs", "finance manager", "accounts payable", "accounts receivable", "bookkeeper"
]
HEADERS_HTTP = {"User-Agent": "Mozilla/5.0 (compatible; JobTrackerBot/1.0)"}

def es_relevante(titulo: str) -> bool:
    t = titulo.lower()
    return any(k in t for k in KEYWORDS)

def obtener_arbeitnow():
    """API publica y gratuita con muchas ofertas en Alemania en ingles."""
    resultados = []
    for page in range(1, 6):  # Revisa las 5 primeras paginas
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
            if es_relevante(titulo):
                resultados.append({
                    "Fecha": datetime.now().strftime("%Y-%m-%d"),
                    "Header": titulo,
                    "Empresa": job.get("company_name", ""),
                    "Ubicacion": ubicacion,
                    "Fuente": "Arbeitnow",
                    "Link": job.get("url", "")
                })
    return resultados

def obtener_englishjobs():
    """Scraping ligero del listado de contabilidad en EnglishJobs.de."""
    resultados = []
    url = "https://englishjobs.de/jobs/accounting"
    resp = requests.get(url, headers=HEADERS_HTTP, timeout=15)
    if resp.status_code != 200:
        return resultados

    soup = BeautifulSoup(resp.text, "html.parser")
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        titulo = a.get_text(strip=True)
        if len(titulo) > 8 and ("/job" in href or "/in/" in href) and es_relevante(titulo):
            link = href if href.startswith("http") else f"https://englishjobs.de{href}"
            resultados.append({
                "Fecha": datetime.now().strftime("%Y-%m-%d"),
                "Header": titulo,
                "Empresa": "",
                "Ubicacion": "Alemania",
                "Fuente": "EnglishJobs.de",
                "Link": link
            })
    return resultados

def actualizar_excel(nuevas_ofertas):
    df_nuevo = pd.DataFrame(nuevas_ofertas)
    if df_nuevo.empty:
        print("No se encontraron ofertas nuevas hoy.")
        return

    if os.path.exists(EXCEL_FILE):
        df_existente = pd.read_excel(EXCEL_FILE)
        df_total = pd.concat([df_existente, df_nuevo], ignore_index=True)
        antes = len(df_existente)
    else:
        df_total = df_nuevo
        antes = 0

    df_total.drop_duplicates(subset=["Link"], keep="first", inplace=True)
    df_total.to_excel(EXCEL_FILE, index=False)

    print(f"Listo. Ofertas nuevas anadidas: {len(df_total) - antes} | Total en Excel: {len(df_total)}")

if __name__ == "__main__":
    ofertas = []
    ofertas.extend(obtener_arbeitnow())
    ofertas.extend(obtener_englishjobs())
    actualizar_excel(ofertas)
