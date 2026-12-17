"""C01-E0: la página de login se muestra con el estilo y sin depender de CDN (salvo Google Fonts)."""
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

PERMITIDOS = {"localhost", "127.0.0.1", "fonts.googleapis.com", "fonts.gstatic.com",
              "evxxneqabbykdvcgqled.supabase.co"}


def test_login_vacio_sin_errores_ni_cdn(servidor):
    errores, hosts = [], set()
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errores.append(str(e)))
        pg.on("request", lambda r: hosts.add(urlparse(r.url).hostname))
        pg.goto(servidor + "/")
        pg.wait_for_selector("form input#correo")
        assert pg.locator("h1").inner_text() == "Entrar"
        assert pg.locator("text=Regístrate").count() == 0
        fondo = pg.eval_on_selector(".login-fondo", "e => getComputedStyle(e).backgroundColor")
        assert fondo == "rgb(15, 27, 45)"  # azul marino #0F1B2D
        b.close()
    errores = [e for e in errores if "fonts.g" not in e]
    assert errores == [], errores
    assert hosts <= PERMITIDOS, hosts - PERMITIDOS


def test_ui_sin_innerhtml():
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[2] / "js"
    for f in raiz.rglob("*.js"):
        assert "innerHTML" not in f.read_text(encoding="utf-8"), f
