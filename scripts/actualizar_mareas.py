"""Descarga las tablas de pleamar/bajamar del SHN y actualiza data/mareas.json.

Corre solo desde GitHub Actions. Baja el mes actual y los 2 siguientes para cada puerto.
Si el SHN todavía no publicó un mes (por ejemplo el año siguiente), lo saltea sin error.
Falla (y GitHub avisa por mail) solo si no pudo leer NINGÚN mes, o si los datos no pasan los controles.
"""
import json, re, sys, time, datetime as dt
from pathlib import Path
import requests
from bs4 import BeautifulSoup

URL = "https://www.hidro.gov.ar/oceanografia/Tmareas/tabla-mareas.asp"  # formato nuevo del SHN (dic-2026): GET anio, puerto, mes
FORM = "https://www.hidro.gov.ar/oceanografia/Tmareas/tabla-mareas.asp?op=1"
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
    """Lee la tabla 'Pleamares y bajamares' (table.tm-pleas): Día | Sem. | 1.º | 2.º | 3.º | 4.º.
    Cada celda trae 'Pleamar 00:17 11,03' o 'Bajamar 06:58 3,17'."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for tabla in soup.select("table.tm-pleas"):
        for tr in tabla.select("tbody tr"):
            td = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
            if len(td) < 3 or not td[0].isdigit():
                continue
            dia = int(td[0])
            for cel in td[2:]:
                mt = re.search(r"(\d{1,2}):(\d{2})\s+(-?\d+,\d+)", cel)
                if mt:
                    hh, mm, h = int(mt.group(1)), mt.group(2), float(mt.group(3).replace(",", "."))
                    out.append({"t": f"{y:04d}-{m:02d}-{dia:02d}T{hh:02d}:{mm}:00-03:00", "h": h})
    out.sort(key=lambda e: e["t"])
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


API = "https://api.shn.gob.ar/tablas-marea"  # API pública que usa la página del SHN desde el navegador


def desde_api(s, puerto, y, m):
    r = s.get(f"{API}/{puerto}/{y}", params={"mes": m}, timeout=90,
              headers={"Origin": "https://www.hidro.gov.ar", "Referer": FORM, "Accept": "application/json"})
    if r.status_code == 404:
        return []
    r.raise_for_status()
    d = r.json()
    pref = f"{y:04d}-{m:02d}"
    out = []
    for a in d.get("alturas") or []:
        fh, h = a.get("fechaHora"), a.get("altura")
        if fh and h is not None and fh.startswith(pref):
            out.append({"t": fh[:16] + ":00-03:00", "h": round(float(h), 2)})
    out.sort(key=lambda e: e["t"])
    return out


def bajar(s, puerto, y, m):
    ultimo = None
    for intento in range(4):  # el SHN a veces tarda en responder: reintenta con espera creciente
        try:
            ev = desde_api(s, puerto, y, m)
            if ev:
                return ev
            # respaldo: página HTML (por si algún día vuelve a venir armada desde el servidor)
            r = s.get(URL, params={"anio": y, "puerto": puerto, "mes": m}, timeout=90, headers={"Referer": FORM})
            r.raise_for_status()
            r.encoding = "utf-8"
            return parsear(r.text, y, m)
        except (requests.RequestException, ValueError) as ex:
            ultimo = ex
            print(f"  reintento {intento + 1} {puerto} {y}-{m:02d}: {str(ex)[:160]}")
            time.sleep(15 * (intento + 1))
    raise ultimo


def main():
    datos = json.loads(ARCHIVO.read_text(encoding="utf-8")) if ARCHIVO.exists() else {"ports": {}}
    ports = {k: {e["t"]: e for e in datos.get("ports", {}).get(k, [])} for k in PUERTOS}
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (pesca-austral; actualizacion mensual de tablas de marea)"
    try:
        s.get(FORM, timeout=90)
    except requests.RequestException:
        pass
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
