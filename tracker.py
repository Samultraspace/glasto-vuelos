"""Rastreador de vuelos Glastonbury 2027.

Consulta Google Flights vía SerpApi, guarda el historial en docs/historial.json
y manda una notificación por Pushover con el resumen del día.

Variables de entorno (secretos de GitHub):
  SERPAPI_KEY      clave de SerpApi
  PUSHOVER_TOKEN   API token de la aplicación en pushover.net
  PUSHOVER_USERS   user keys separadas por coma (Sam, Yara)
  MODO_PRUEBA=1    usa respuestas de ejemplo en vez de SerpApi (para probar)
"""
import datetime as dt
import json
import os
import pathlib
import sys
import urllib.parse
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent
CONFIG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
HISTORIAL = RAIZ / "docs" / "historial.json"
ZONA_MX = dt.timezone(dt.timedelta(hours=-6))


def _get_json(url, params):
    full = url + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(full, timeout=90) as r:
        return json.loads(r.read().decode("utf-8"))


def consultar(b):
    """Regresa la respuesta de SerpApi para una búsqueda del config."""
    if os.environ.get("MODO_PRUEBA") == "1":
        ejemplo = RAIZ / "pruebas" / f"{b['id']}.json"
        return json.loads(ejemplo.read_text(encoding="utf-8"))
    p = {
        "engine": "google_flights",
        "api_key": os.environ["SERPAPI_KEY"],
        "currency": CONFIG.get("moneda", "MXN"),
        "hl": "es",
        "gl": "mx",
        "adults": 1,          # precio por persona
        "travel_class": 1,    # económica
    }
    if b["tipo"] == "redondo":
        p.update(type=1, departure_id=b["origen"], arrival_id=b["destino"],
                 outbound_date=b["ida"], return_date=b["regreso"])
    else:
        p.update(type=3, multi_city_json=json.dumps([
            {"departure_id": t["origen"], "arrival_id": t["destino"], "date": t["fecha"]}
            for t in b["tramos"]]))
    return _get_json("https://serpapi.com/search.json", p)


def resumir(b, data):
    """Saca la opción más barata y los datos útiles de una respuesta."""
    vuelos = (data.get("best_flights") or []) + (data.get("other_flights") or [])
    vuelos = [v for v in vuelos if isinstance(v.get("price"), (int, float))]
    if not vuelos:
        return {"id": b["id"], "nombre": b["nombre"], "precio": None,
                "error": data.get("error", "Sin resultados")}
    mejor = min(vuelos, key=lambda v: v["price"])
    tramos = mejor.get("flights", [])
    aerolineas = sorted({t.get("airline", "?") for t in tramos})
    escalas = max(len(tramos) - 1, 0)
    ins = data.get("price_insights") or {}
    return {
        "id": b["id"],
        "nombre": b["nombre"],
        "precio": int(mejor["price"]),
        "aerolineas": ", ".join(aerolineas),
        "escalas": escalas,
        "duracion_min": mejor.get("total_duration"),
        "llega_a": tramos[-1]["arrival_airport"]["id"] if tramos else None,
        "nivel": ins.get("price_level"),
        "rango_tipico": ins.get("typical_price_range"),
        "link": (data.get("search_metadata") or {}).get("google_flights_url"),
    }


def cargar_historial():
    if HISTORIAL.exists():
        return json.loads(HISTORIAL.read_text(encoding="utf-8"))
    return {"corridas": []}


def mxn(n):
    return f"${n:,.0f}" if n is not None else "—"


def armar_mensaje(resultados, previa, ahora):
    objetivo = CONFIG["precio_objetivo"]
    validos = [r for r in resultados if r["precio"] is not None]
    if not validos:
        return ("⚠️ Vuelos Glasto: sin precios hoy",
                "SerpApi no regresó resultados. Revisa la pestaña Actions en GitHub.", 0, None)
    mejor = min(validos, key=lambda r: r["precio"])
    limite = dt.date.fromisoformat(CONFIG["fecha_limite_compra"])
    dias = (limite - ahora.date()).days

    previo_mejor = None
    if previa:
        ps = [r["precio"] for r in previa["resultados"] if r.get("precio")]
        previo_mejor = min(ps) if ps else None

    if mejor["precio"] <= objetivo:
        titulo = f"🟢 ¡COMPRAR! {mxn(mejor['precio'])} por persona"
        prioridad = 1
    elif previo_mejor and mejor["precio"] > previo_mejor * (1 + CONFIG["alerta_subida_pct"] / 100):
        titulo = f"🔴 Subió: {mxn(mejor['precio'])} (antes {mxn(previo_mejor)})"
        prioridad = 0
    elif dias <= 7:
        titulo = f"⏳ Faltan {dias} días para la fecha límite · mejor {mxn(mejor['precio'])}"
        prioridad = 1
    else:
        titulo = f"☀️ Vuelos Glasto · mejor hoy {mxn(mejor['precio'])}"
        prioridad = -1

    lineas = []
    for r in sorted(validos, key=lambda r: r["precio"]):
        flecha = ""
        if previa:
            ant = next((p for p in previa["resultados"] if p["id"] == r["id"]), None)
            if ant and ant.get("precio"):
                d = r["precio"] - ant["precio"]
                flecha = f" ({'+' if d > 0 else ''}{d:,.0f})" if d else " (=)"
        lineas.append(f"<b>{mxn(r['precio'])}</b>{flecha} · {r['nombre']}\n"
                      f"   {r['aerolineas']} · {r['escalas']} escala(s) · llega {r['llega_a']}")
    nivel = {"low": "BAJO 👍", "typical": "normal", "high": "ALTO 👎"}.get(mejor.get("nivel"), "")
    cuerpo = "\n".join(lineas)
    if nivel:
        cuerpo += f"\n\nGoogle dice que el precio está {nivel} para estas fechas."
    cuerpo += f"\nObjetivo: {mxn(objetivo)} · Fecha límite: {dias} días."
    cuerpo += "\nAntes de pagar, confirma que la tarifa incluya maleta documentada."
    return titulo, cuerpo, prioridad, mejor.get("link")


def notificar(titulo, cuerpo, prioridad, link):
    token = os.environ.get("PUSHOVER_TOKEN")
    users = os.environ.get("PUSHOVER_USERS", "")
    if not token or not users:
        print("(Sin claves de Pushover; no se manda notificación)")
        return
    datos = {"token": token, "user": users.replace(" ", ""), "title": titulo,
             "message": cuerpo, "html": 1, "priority": prioridad}
    if link:
        datos["url"] = link
        datos["url_title"] = "Abrir en Google Flights"
    req = urllib.request.Request("https://api.pushover.net/1/messages.json",
                                 data=urllib.parse.urlencode(datos).encode())
    with urllib.request.urlopen(req, timeout=30) as r:
        print("Pushover:", r.status)


def main():
    ahora = dt.datetime.now(ZONA_MX)
    resultados = []
    for b in CONFIG["busquedas"]:
        try:
            resultados.append(resumir(b, consultar(b)))
        except Exception as e:  # una búsqueda que falla no tumba las demás
            resultados.append({"id": b["id"], "nombre": b["nombre"], "precio": None, "error": str(e)})
        print(resultados[-1])

    hist = cargar_historial()
    previa = hist["corridas"][-1] if hist["corridas"] else None
    titulo, cuerpo, prioridad, link = armar_mensaje(resultados, previa, ahora)
    hist["corridas"].append({"fecha": ahora.isoformat(timespec="minutes"), "resultados": resultados})
    hist["config"] = {k: CONFIG[k] for k in ("precio_objetivo", "fecha_limite_compra")}
    HISTORIAL.parent.mkdir(exist_ok=True)
    HISTORIAL.write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")

    print("\n" + titulo + "\n" + cuerpo)
    if "--sin-aviso" not in sys.argv:
        notificar(titulo, cuerpo, prioridad, link)


if __name__ == "__main__":
    main()
