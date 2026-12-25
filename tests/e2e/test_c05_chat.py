"""C05-E5: pantalla "Pregúntale al negocio" con Supabase simulado por completo (sin base, sin función y sin costo)."""
import json
import time

import pytest

URL = "http://localhost:8080"
LLAVE = "sb-pjitaqtizaoajezcagwy-auth-token"
UID = "00000000-0000-4000-8000-000000000001"
RESP = {
    "conclusion": "PRUEBA: la venta subió 8%. <img src=x onerror=alert(1)>", "sin_datos": False, "datos_al": "2026-12-21",
    "cifras": [{"etiqueta": "Venta del mes", "valor": 1234567, "formato": "dinero", "nota": "1 al 21 dic"}, {"etiqueta": "Margen", "valor": 24.5, "formato": "porcentaje", "nota": ""}],
    "tabla": {"titulo": "PRUEBA por sucursal", "columnas": [{"titulo": "Sucursal", "formato": "texto"}, {"titulo": "Venta", "formato": "dinero"}], "renglones": [["PRUEBA_SUC1", 800000], ["PRUEBA_SUC2", None]]},
    "grafica": {"tipo": "cascada", "titulo": "PRUEBA: qué movió la venta", "formato": "dinero", "etiquetas": ["Dic 2025", "Volumen", "Precio", "Mezcla", "Dic 2026"], "series": [{"nombre": "Venta", "valores": [1140000, 150000, -90000, 34567, 1234567]}]},
    "como_lo_calcule": "PRUEBA: comparé los mismos días.", "sugerencias": ["¿Y en noviembre?", "¿Por zona?"]}


def abrir(pag, rol="direccion", acceso=True, funcion=None, ancho=1440):
    """Entra con una sesión inventada; todo lo que va a supabase.co se contesta aquí. Devuelve las llamadas a la función."""
    llamadas = []
    conv = [{"id": "c1", "titulo": "PRUEBA conversación anterior", "actualizada": "2026-12-20T12:00:00Z"}]

    def api(ruta):
        r = ruta.request
        cab = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*"}
        if r.method == "OPTIONS":
            return ruta.fulfill(status=204, headers=cab)
        n = r.url.split("?")[0].rsplit("/", 1)[1]
        estado, c = 200, []
        if n == "preguntar":
            llamadas.append(json.loads(r.post_data))
            if funcion == "caida":
                return ruta.abort()
            estado, c = funcion or (200, {"conversacion_id": "c2", "respuesta": RESP})
        elif n == "perfiles":
            c = {"id": UID, "nombre": "PRUEBA_direccion", "correo": "prueba@example.com", "rol": rol, "zona": None, "activo": True, "debe_cambiar_password": False}
        elif n == "user":
            c = {"id": UID, "email": "prueba@example.com"}
        elif n == "chat_acceso":
            c = acceso
        elif n == "chat_lista":
            c = conv
        elif n == "chat_renombrar":
            conv[0]["titulo"] = json.loads(r.post_data)["p_titulo"]
            c = None
        elif n == "chat_leer":
            c = [{"rol": "usuario", "contenido": {"texto": "PRUEBA pregunta vieja"}}, {"rol": "asistente", "contenido": RESP}]
        ruta.fulfill(status=estado, headers=cab, content_type="application/json", body=json.dumps(c))
    pag.set_viewport_size({"width": ancho, "height": 900})
    pag.route("https://*.supabase.co/**", api)
    ses = {"access_token": "a.b.c", "refresh_token": "x", "token_type": "bearer", "expires_in": 9999, "expires_at": int(time.time()) + 9999, "user": {"id": UID, "email": "prueba@example.com"}}
    pag.add_init_script(f"sessionStorage.setItem({json.dumps(LLAVE)}, {json.dumps(json.dumps(ses))})")
    pag.goto(f"{URL}/#/chat")
    return llamadas


def test_pregunta_y_respuesta_completa(pagina):
    ll = abrir(pagina)
    assert pagina.get_by_role("link", name="Pregúntale al negocio").get_attribute("aria-current") == "page"
    pagina.get_by_label("Tu pregunta").fill("PRUEBA ¿cómo vamos?")
    pagina.get_by_label("Tu pregunta").press("Enter")
    r = pagina.locator(".chat-resp")
    r.wait_for()
    assert ll == [{"pregunta": "PRUEBA ¿cómo vamos?", "conversacion_id": None}]
    t = r.inner_text()
    for x in ("$1,234,567", "24.5%", "Datos al 21 dic 2026", "PRUEBA_SUC1", "<img src=x"):
        assert x in t, x
    assert r.locator("img").count() == 0 and not pagina.errores
    assert "PRUEBA: comparé" not in t  # plegado
    r.get_by_text("Cómo lo calculé").click()
    assert r.get_by_text("PRUEBA: comparé los mismos días.").is_visible()
    # La cascada baja en rojo, sube en verde y termina en el total.
    assert [x.get_attribute("fill") for x in r.locator("svg rect").all()] == ["#1F5FAF", "#17603A", "#C8102E", "#17603A", "#1F5FAF"]
    r.get_by_role("button", name="¿Y en noviembre?").click()
    pagina.locator(".chat-resp").nth(1).wait_for()
    assert ll[1] == {"pregunta": "¿Y en noviembre?", "conversacion_id": "c2"}


def test_excel(pagina):
    abrir(pagina)
    pagina.get_by_role("button", name="PRUEBA conversación anterior", exact=False).first.click()
    with pagina.expect_download() as d:
        pagina.get_by_role("button", name="Descargar a Excel").click()
    assert d.value.suggested_filename == "PRUEBA por sucursal.xlsx"


def test_historial_y_renombrar(pagina):
    abrir(pagina)
    pagina.get_by_role("button", name="Renombrar PRUEBA conversación anterior").click()
    pagina.get_by_label("Nombre de la conversación").fill("PRUEBA nuevo nombre")
    pagina.get_by_role("button", name="Guardar").click()
    pagina.locator(".chat-conv", has_text="PRUEBA nuevo nombre").click()
    assert pagina.locator(".chat-preg").inner_text() == "PRUEBA pregunta vieja"


@pytest.mark.parametrize("funcion,texto", [((429, {"error": "Llegaste a tu límite de 40 preguntas de hoy. Mañana puedes seguir."}), "límite de 40"),
                                           ((403, {"error": "No tienes acceso al chat."}), "No tienes acceso"), ((504, {"error": "La pregunta tardó más de 60 segundos."}), "60 segundos"),
                                           ("caida", "El chat no respondió")])
def test_errores_claros_y_la_pregunta_no_se_pierde(pagina, funcion, texto):
    abrir(pagina, funcion=funcion)
    pagina.get_by_label("Tu pregunta").fill("PRUEBA x")
    pagina.get_by_role("button", name="Preguntar", exact=True).click()
    pagina.locator(".chat-hilo .error").wait_for()
    assert texto in pagina.locator(".chat-hilo .error").inner_text()
    assert pagina.get_by_label("Tu pregunta").input_value() == "PRUEBA x"


@pytest.mark.parametrize("rol", ["direccion", "admin"])
def test_sin_acceso_no_hay_pestana(pagina, rol):
    abrir(pagina, rol=rol, acceso=False)
    pagina.get_by_text("No tienes acceso a esta sección.").wait_for()
    assert pagina.get_by_role("link", name="Pregúntale al negocio").count() == 0


def test_celular(pagina):
    abrir(pagina, ancho=390)
    assert not pagina.locator("#chat-historial").is_visible()
    pagina.get_by_role("button", name="Conversaciones").click()
    pagina.locator(".chat-conv").click()
    pagina.locator(".chat-resp").wait_for()
    assert not pagina.locator("#chat-historial").is_visible()
    assert pagina.evaluate("document.documentElement.scrollWidth") <= 390
    chicos = pagina.evaluate("[...document.querySelectorAll('#principal button')].filter(b => b.offsetParent && b.offsetHeight < 44).map(b => b.textContent)")
    assert not chicos, chicos
