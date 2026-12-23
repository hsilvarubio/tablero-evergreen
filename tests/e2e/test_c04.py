"""C-04 en el navegador: cuentas nuevas sin EDN (E1)."""
from utiles_e2e import BASE_URL, entrar


def test_e1_otros_muestra_las_cuentas_sin_edn_y_su_lista(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["direccion"])
    caja = pagina.locator("#otros-fuentes")
    caja.wait_for(timeout=20000)
    assert "Cuentas nuevas sin EDN" in caja.inner_text()
    caja.locator("a").first.click()
    pagina.get_by_role("tab", name="Sin EDN").or_(pagina.get_by_role("button", name="Sin EDN")).first.wait_for(timeout=20000)
    assert "sin" in pagina.locator("main").inner_text().lower()
    assert not pagina.errores
