"""Descarga las tablas de pleamar/bajamar del SHN y actualiza data/mareas.json.

Corre solo desde GitHub Actions. Baja el mes actual y los 2 siguientes para cada puerto.
Si el SHN todavía no publicó un mes (por ejemplo el año siguiente), lo saltea sin error.
Falla (y GitHub avisa por mail) solo si no pudo leer NINGÚN mes, o si los datos no pasan los controles.
"""
import json, re, sys, datetime as dt
from pathlib import Path
import requests
from bs4 import BeautifulSoup

URL = "https://www.hidro.gov.ar/oceanografia/Tmareas/RE_TablasDeMarea.asp"
FORM = "https://www.hidro.gov.ar/oceanografia/Tmareas/Form_TMareas.asp?op=1"
PUERTOS = {"LOYO": "PUNTA LOYOLA (Muelle Presidente Illia)", "TURB": "MUELLE EL TURBIO (Puerto Río Gallegos)"}
ARCHIVO = Path(__file__).resolve().parent.parent / "data" / "mareas.json"
HOY = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).date()  # hora Argentina


def meses(n=3):
    y, m = HOY.year, HOY.month
    for _ in range(n):
        yield y, m
        m += 1
        if m > 12:
            y, m = y + 1, 1


def parsear(html, y, m):
    """Lee las tablas DIA | HORA:MIN | ALTURA (m). El día solo aparece en la primera fila de cada fecha."""
    soup = BeautifulSoup(html, "html.parser")
    out, dia = [], None
    for tabla in soup.find_all("table"):
        heads = [th.get_text(strip=True).upper() for th in tabla.find_all("th")]
        if not heads or "DIA" not in heads[0] or not any("ALTURA" in h for h in heads):
            continue
        for tr in tabla.find_all("tr"):
            td = [c.get_text(strip=True) for c in tr.find_all("td")]
            if len(td) < 3:
                continue
            if td[0]:
                dia = int(td[0])
            if dia is None or not re.fullmatch(r"\d{1,2}:\d{2}", td[1]):
                continue
            h = float(td[2].replace(",", "."))
            hh, mm = td[1].split(":")
            out.append({"t": f"{y:04d}-{m:02d}-{dia:02d}T{int(hh):02d}:{mm}:00-03:00", "h": h})
    return out


def controlar(ev, y, m):
    """Controles mínimos: cantidad razonable, alturas posibles y pleamar/bajamar alternadas."""
    if len(ev) < 50:
        raise ValueError(f"{y}-{m:02d}: solo {len(ev)} eventos")
    if any(not (-2 < e["h"] < 16) for e in ev):
        raise ValueError(f"{y}-{m:02d}: altura fuera de rango")
    for i in range(1, len(ev) - 1):
        a, b, c = ev[i - 1]["h"], ev[i]["h"], ev[i + 1]["h"]
        if (b > a) != (b > c):
            raise ValueError(f"{y}-{m:02d}: pleamar/bajamar no alternan en {ev[i]['t']}")


def bajar(s, puerto, y, m):
    r = s.post(URL, data={"FAnio": str(y), "FMes": f"{m:02d}", "Localidad": puerto}, timeout=60,
               headers={"Referer": FORM})
    r.raise_for_status()
    r.encoding = r.apparent_encoding or "utf-8"
    return parsear(r.text, y, m)


def main():
    datos = json.loads(ARCHIVO.read_text(encoding="utf-8")) if ARCHIVO.exists() else {"ports": {}}
    ports = {k: {e["t"]: e for e in datos.get("ports", {}).get(k, [])} for k in PUERTOS}
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (pesca-austral; actualizacion mensual de tablas de marea)"
    s.get(FORM, timeout=60)
    leidos, errores = [], []
    for y, m in meses():
        for p in PUERTOS:
            try:
                ev = bajar(s, p, y, m)
                if not ev:
                    print(f"{p} {y}-{m:02d}: el SHN todavía no lo publicó")
                    continue
                controlar(ev, y, m)
                pref = f"{y:04d}-{m:02d}"
                ports[p] = {t: e for t, e in ports[p].items() if not t.startswith(pref)}
                ports[p].update({e["t"]: e for e in ev})
                leidos.append(f"{p} {pref} ({len(ev)})")
            except Exception as ex:  # noqa: BLE001
                errores.append(f"{p} {y}-{m:02d}: {ex}")
    for e in errores:
        print("ERROR", e)
    print("Leídos:", ", ".join(leidos) or "ninguno")
    if not leidos:
        sys.exit("No se pudo leer ningún mes del SHN: revisar si cambió la página.")
    # se conservan desde el mes anterior en adelante
    corte = (HOY.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    final = {p: sorted((e for t, e in ev.items() if t[:7] >= corte), key=lambda e: e["t"]) for p, ev in ports.items()}
    out = {
        "fuente": "Servicio de Hidrografía Naval (SHN) – Tablas de marea",
        "actualizado": HOY.isoformat(),
        "puertos": PUERTOS,
        "meses": sorted({e["t"][:7] for ev in final.values() for e in ev}),
        "ports": final,
    }
    ARCHIVO.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if errores and len(errores) > len(leidos):
        sys.exit("Hubo más errores que meses leídos: revisar el log.")


if __name__ == "__main__":
    main()
