import os
from datetime import datetime, timedelta, timezone
import scraper_jobs


def obtener_arbeitnow_seed(lookback_days: int, max_pages: int):
    resultados = []
    cutoff_ts = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).timestamp()

    for page in range(1, max_pages + 1):
        url = f"https://www.arbeitnow.com/api/job-board-api?page={page}"
        resp = scraper_jobs.fetch_con_reintentos(url)
        if resp is None:
            break
        try:
            data = resp.json().get("data", [])
        except ValueError:
            break
        if not data:
            break

        stop_paging = False
        for job in data:
            created_at = job.get("created_at")
            if isinstance(created_at, (int, float)) and created_at < cutoff_ts:
                stop_paging = True
                continue

            titulo = (job.get("title") or "").strip()
            ubicacion = (job.get("location") or "").strip()
            descripcion = job.get("description") or ""
            tags = " ".join(job.get("tags") or [])

            if not scraper_jobs.es_relevante(titulo):
                continue
            if not scraper_jobs.es_alemania(ubicacion):
                continue
            if not scraper_jobs.es_solo_ingles(f"{titulo} {tags} {descripcion}", exigir_umbral_largo=True):
                continue

            link = scraper_jobs.normalizar_link(job.get("url") or "")
            if not link:
                continue

            fecha = (
                datetime.fromtimestamp(created_at, tz=timezone.utc).strftime("%Y-%m-%d")
                if isinstance(created_at, (int, float))
                else datetime.now(timezone.utc).strftime("%Y-%m-%d")
            )

            resultados.append({
                "Fecha": fecha,
                "Header": titulo,
                "Empresa": (job.get("company_name") or "").strip(),
                "Ubicacion": ubicacion,
                "Fuente": "Arbeitnow",
                "Link": link,
            })
        if stop_paging:
            break
    return resultados


if __name__ == "__main__":
    lookback_days = int(os.getenv("LOOKBACK_DAYS", "21") or "21")
    max_pages = int(os.getenv("MAX_PAGES", "25") or "25")

    ofertas = []
    ofertas.extend(obtener_arbeitnow_seed(lookback_days, max_pages))
    ofertas.extend(scraper_jobs.obtener_englishjobs())
    scraper_jobs.actualizar_excel(ofertas)
