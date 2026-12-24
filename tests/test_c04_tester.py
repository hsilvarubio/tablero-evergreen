"""C04-E2 y E5 — casos adversariales del tester (0028, 0029). Datos sintéticos dentro de `tx`, que siempre se revierte."""
from __future__ import annotations

import pytest

from test_c02_e6 import iniciar, lote
from test_c03_e2 import A, M, _ficha, _inter, _mes, _venta
from test_c04_e2 import FUNCIONES, HOY, _cargar, _cli, _editado, u  # noqa: F401
from utilerias_sql import db  # noqa: F401
from utilerias_sql import INSUF, SUC2, Z2, como_uno, crear_cliente, crear_usuario, crear_venta, falla, rpc_json, uno

RPC = [f.split("(")[0] for f in FUNCIONES]
CONFIRMAR, CONCILIAR, RECALCULAR, CERRAR = (f"select {f}(%s)" for f in RPC[1:])
CTA = "PRUEBA_SQL_CTA_"


def _nueva(cn, adm, filas):
    c = iniciar(cn, adm, "clientes", "PRUEBA_CRM.xlsx", uno(cn, HOY))
    lote(cn, adm, c, filas)
    return c


def _cp(cn, i="A"):
    return uno(cn, "select cp from public.clientes where id_crm = %s", (f"PRUEBA_SQL_{i}",))


def _estado(cn, i="A"):
    return uno(cn, "select estado from public.cambios_crm where id_crm = %s", (f"PRUEBA_SQL_{i}",))


def _renglones(cn, c):
    return uno(cn, "select sum(renglones) from public.cargas where entorno = %s", (f"web:{c}",))


# ---------------------------------------------------------------- permisos
def test_admin_dado_de_baja_y_anonimo_no_usan_ninguna_funcion(tx, u):
    baja = crear_usuario(tx, "admin", nombre="PRUEBA_SQL admin baja")
    c = _nueva(tx, baja, [_cli("A")])                       # la carga es suya; luego lo dan de baja
    tx.execute("update public.perfiles set activo = false where id = %s", (baja,))
    llamadas = [(f"select {f}(%s)", (c,)) for f in RPC]
    llamadas += [("select public.carga_iniciar('clientes', 'x.xlsx', public.hoy_negocio())", None),
                 ("select public.carga_lote(%s, '[]'::jsonb)", (c,))]
    for sql, p in llamadas:
        falla(tx, baja, sql, p, match="Solo el administrador")
        falla(tx, None, sql, p, exc=INSUF, rol_pg="anon")
    assert uno(tx, "select count(*) from public.clientes where id_crm = 'PRUEBA_SQL_A'") == 0


def test_un_admin_no_toca_la_carga_de_otro(tx, u):
    otro = crear_usuario(tx, "admin", nombre="PRUEBA_SQL otro admin")
    c = _nueva(tx, u["admin"], [_cli("A")])
    for f in RPC:
        falla(tx, otro, f"select {f}(%s)", (c,), match="no existe o ya se cerró")
    falla(tx, otro, "select public.carga_lote(%s, '[]'::jsonb)", (c,), match="no existe o ya se cerró")
    como_uno(tx, otro, "select public.carga_cancelar(%s)", (c,))
    assert uno(tx, "select count(*) from public.cargas_staging where carga = %s", (c,)) == 1


# ---------------------------------------------------------------- orden y repeticiones
def test_repetir_cada_paso_no_cambia_nada(tx, u):
    adm = u["admin"]
    _editado(tx, adm, "A", "83000", "83111")
    c = _nueva(tx, adm, [_cli("A", cp="83000"), _cli("D")])
    assert [como_uno(tx, adm, CONFIRMAR, (c,)) for _ in range(2)] == [0, 0]
    assert _renglones(tx, c) == 2
    primera, segunda = (rpc_json(tx, adm, CONCILIAR, (c,)) for _ in range(2))
    assert primera["reaplicados"] == 1
    assert [segunda[k] for k in ("reaplicados", "impactados", "sustituidos", "ausentes_marcados")] == [0, 0, 0, 0]
    assert (_cp(tx), _estado(tx)) == ("83111", "pendiente")
    while como_uno(tx, adm, RECALCULAR, (c,)):
        pass
    assert como_uno(tx, adm, RECALCULAR, (c,)) == 0
    rpc_json(tx, adm, CERRAR, (c,))
    falla(tx, adm, CERRAR, (c,), match="no existe o ya se cerró")


@pytest.mark.parametrize("cierre", ["carga_cerrar_clientes", "carga_cerrar"])
def test_no_cierra_sin_conciliar(tx, u, cierre):
    """Confirmada y recalculada pero sin conciliar: cerrar dejaría lo editado pisado por el archivo y sin marcar ausentes."""
    adm = u["admin"]
    _editado(tx, adm, "A", "83000", "83111")
    c = _nueva(tx, adm, [_cli("A", cp="83000")])
    assert como_uno(tx, adm, CONFIRMAR, (c,)) == 0
    while como_uno(tx, adm, RECALCULAR, (c,)):
        pass
    assert _cp(tx) == "83000"                               # lo editado está pisado hasta conciliar
    falla(tx, adm, f"select public.{cierre}(%s)", (c,), match="CRM:")


def test_edicion_hecha_mientras_se_guarda_su_lote(tx, u):
    """La edición empieza después de que arrancó la confirmación (creado_en > now() de esa llamada), pero se guarda antes de
    que escriba su renglón. Se simula en una sola transacción: clock_timestamp() es posterior a su now()."""
    adm = u["admin"]
    c = _nueva(tx, adm, [_cli("A", cp="83000")])
    crear_cliente(tx, "PRUEBA_SQL_A", CTA + "A")
    tx.execute("update public.clientes set cp = '83111' where id_crm = 'PRUEBA_SQL_A'")
    tx.execute("insert into public.cambios_crm (id_crm, cuenta, entidad, campo, valor_crm, valor_anterior, valor_nuevo, creado_por, creado_en) "
               "values ('PRUEBA_SQL_A', %s, 'cliente', 'cp', '83000', '83000', '83111', %s, clock_timestamp())", (CTA + "A", adm))
    como_uno(tx, adm, CONFIRMAR, (c,))
    como_uno(tx, adm, CONCILIAR, (c,))
    assert (_cp(tx), _estado(tx)) == ("83111", "pendiente")


def test_cortada_antes_de_conciliar_la_siguiente_recupera_lo_editado(tx, u):
    adm = u["admin"]
    _editado(tx, adm, "A", "83000", "83111")
    c = _nueva(tx, adm, [_cli("A", cp="83000")])
    como_uno(tx, adm, CONFIRMAR, (c,))
    _cargar(tx, adm, [_cli("A", cp="83000")])
    assert (_cp(tx), _estado(tx)) == ("83111", "pendiente")


def test_cortada_entre_conciliar_y_recalcular_la_termina_otro_admin(tx, u):
    adm, otro = u["admin"], crear_usuario(tx, "admin", nombre="PRUEBA_SQL otro admin")
    crear_cliente(tx, "PRUEBA_SQL_B", CTA + "B")
    crear_venta(tx, CTA + "B", 3)
    tx.execute("select public._recalcular_zona_cuenta(%s)", (CTA + "B",))
    c = _nueva(tx, adm, [_cli("B", SUC2, 60)])
    como_uno(tx, adm, CONFIRMAR, (c,))
    assert rpc_json(tx, adm, CONCILIAR, (c,))["por_recalcular"] >= 2
    falla(tx, adm, CERRAR, (c,), match="no ha terminado")
    _cargar(tx, otro, [_cli("B", SUC2, 60)])                # mismo archivo: ya no hay diferencias
    assert uno(tx, "select zona from public.ventas where idcliente = %s", (CTA + "B",)) == Z2
    assert float(uno(tx, "select potencial_llantas_mes from public.clientes where id_crm = 'PRUEBA_SQL_B'")) == 50


# ---------------------------------------------------------------- renglones raros
@pytest.mark.parametrize("limite", [1, 3000])
def test_id_repetido_da_lo_mismo_sin_importar_el_lote(tx, u, limite):
    """La página y el script se quedan con el primero; que caigan en lotes distintos no debe cambiar el resultado."""
    adm = u["admin"]
    c = _nueva(tx, adm, [_cli("A", cp="11111"), _cli("A", cp="22222")])
    r = rpc_json(tx, adm, "select public.carga_resumen_clientes(%s)", (c,))
    while como_uno(tx, adm, "select public.carga_confirmar_clientes(%s, %s)", (c, limite)):
        pass
    assert (_cp(tx), _renglones(tx, c), r["en_archivo"], r["nuevos"]) == ("11111", 1, 1, 1)


@pytest.mark.parametrize("vacio", ["", None])
def test_id_crm_vacio_se_ignora(tx, u, vacio):
    adm = u["admin"]
    c = _nueva(tx, adm, [_cli("A"), _cli("B", id_crm=vacio)])
    assert como_uno(tx, adm, CONFIRMAR, (c,)) == 0
    assert _renglones(tx, c) == 1
    c = _nueva(tx, adm, [_cli("A"), _cli("B", id_crm=vacio)])
    assert rpc_json(tx, adm, "select public.carga_resumen_clientes(%s)", (c,))["en_archivo"] == 1


def test_solo_id_vacios_no_marca_ausentes(tx, u):
    adm = u["admin"]
    marcados = "select count(*) from public.clientes where no_viene_crm is not null"
    antes = uno(tx, marcados)
    c = _nueva(tx, adm, [_cli("A", id_crm="")])
    como_uno(tx, adm, CONFIRMAR, (c,))
    falla(tx, adm, CONCILIAR, (c,), match="no tiene clientes guardados")
    assert uno(tx, marcados) == antes


def test_parque_no_numerico_no_escribe_nada(tx, u):
    adm = u["admin"]
    crear_cliente(tx, "PRUEBA_SQL_A", CTA + "A")
    c = _nueva(tx, adm, [_cli("A", cp="99999"), _cli("B", parque="doce")])
    falla(tx, adm, "select public.carga_resumen_clientes(%s)", (c,))
    falla(tx, adm, CONFIRMAR, (c,))
    assert _cp(tx) is None and _renglones(tx, c) is None
    assert uno(tx, "select count(*) from public.cargas_staging where carga = %s", (c,)) == 2


# ---------------------------------------------------------------- _x000D_ en CP y contactos, carga completa
def test_contacto_y_cp_con_retorno_de_carro(tx, u):
    adm = u["admin"]
    _editado(tx, adm, "A", "83000_x000D_", "83111")
    for f, tel in (("1", "6621234567_x000D_"), ("2", "6627654321_x000D_"), ("3", "6620000000_x000D_")):
        tx.execute("insert into public.contactos_crm (sisflota_folio, cont_folio, cuenta, contacto, puesto, telefono) "
                   "values ('PRUEBASF', %s, %s, %s, 'COMPRAS_x000D_ SUR', %s)", (f, CTA + "A", f"PRUEBA_SQL contacto {f}", tel))
        como_uno(tx, adm, "select public.guardar_contacto('PRUEBA_SQL_A', %s, '{\"telefono\": \"6629999999\"}'::jsonb)",
                 (f"crm:PRUEBASF:{f}",))
    # El CRM llega limpio: 1 trae el valor viejo, 2 ya el editado (sucio), 3 otro distinto.
    tx.execute("update public.contactos_crm set puesto = 'COMPRAS SUR', telefono = case cont_folio when '1' then '662 123 4567' "
               "when '2' then '6629999999_x000D_' else '6625555555' end where sisflota_folio = 'PRUEBASF'")
    res, con, *_ = _cargar(tx, adm, [_cli("A", cp="83000")])
    est = dict(tx.execute("select contacto_id, estado from public.cambios_crm where id_crm = 'PRUEBA_SQL_A' and entidad = 'contacto'").fetchall())
    assert est == {"crm:PRUEBASF:1": "pendiente", "crm:PRUEBASF:2": "impactado", "crm:PRUEBASF:3": "sustituido"}
    tel = dict(tx.execute("select id, telefono from public._contactos_cliente(%s)", (CTA + "A",)).fetchall())
    assert tel == {"crm:PRUEBASF:1": "6629999999", "crm:PRUEBASF:2": "6629999999_x000D_", "crm:PRUEBASF:3": "6625555555"}
    assert _cp(tx) == "83111" and con["reaplicados"] == res["conciliacion"]["reaplicados"] >= 1
    assert uno(tx, "select estado from public.cambios_crm where id_crm = 'PRUEBA_SQL_A' and campo = 'cp'") == "pendiente"


# ---------------------------------------------------------------- E5
def _config(cn, valor):
    cn.execute("update public.configuracion set valor = %s where clave = 'abreviaciones_inactivas'", (valor,))


def _baja(cn, abrev):
    p = crear_usuario(cn, "edn", nombre="PRUEBA_SQL baja")
    cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values (%s, %s)", (abrev, p))
    cn.execute("update public.perfiles set activo = false where id = %s", (p,))


@pytest.mark.parametrize("valor", ["", "   ", " , ,, ", "sin renglón"])
def test_configuracion_vacia_solo_deja_las_dadas_de_baja(tx, u, valor):
    if valor == "sin renglón":
        tx.execute("delete from public.configuracion where clave = 'abreviaciones_inactivas'")
    else:
        _config(tx, valor)
    _baja(tx, "PRUEBA_BAJA")
    r = como_uno(tx, u["direccion"], "select public.abreviaciones_inactivas()")
    assert "PRUEBA_BAJA" in r and "" not in r and None not in r and "EDSOTO" not in r


def test_en_configuracion_y_dada_de_baja_sale_una_vez(tx, u):
    _config(tx, " prueba_doble ,PRUEBA_DOBLE, PRUEBA_SOLA ")
    _baja(tx, "PRUEBA_DOBLE")
    r = como_uno(tx, u["comercial"], "select public.abreviaciones_inactivas()")
    assert r.count("PRUEBA_DOBLE") == 1 and r.count("PRUEBA_SOLA") == 1


def test_motivo_por_configuracion_por_baja_y_sin_edn(tx, u):
    _config(tx, "PRUEBA_CONF, PRUEBA_LIGADA")
    _baja(tx, "PRUEBA_BAJA")
    activo = crear_usuario(tx, "edn", nombre="PRUEBA_SQL activo")
    tx.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_LIGADA', %s)", (activo,))
    casos = {"CONF": " prueba_conf ", "BAJA": "PRUEBA_BAJA", "OTRA": "PRUEBA_OTRA", "LIGADA": "PRUEBA_LIGADA", "VACIA": " "}
    for k, abrev in casos.items():
        cta = _ficha(tx, f"PRUEBA_SQL_MOT_{k}", abrev)
        _venta(tx, f"PRUEBA_SQL_MOT_{k}", f"{A}-06-10")
        if k == "LIGADA":
            _inter(tx, cta, activo, f"{A}-06-01")
    # La función es interna: se llama con la sesión de Dirección puesta, como lo hace el tablero.
    tx.execute("select set_config('request.jwt.claims', %s, true)", (f'{{"role": "authenticated", "sub": "{u["direccion"]}"}}',))
    m = {k: v for k, v in _mes(tx, A, M).items() if k.startswith("PRUEBA_SQL_MOT_")}
    assert {k[15:]: v["motivo_edn"] for k, v in m.items()} == {
        "CONF": "EDN inactivo (Abreviacion PRUEBA_CONF)", "BAJA": "EDN inactivo (Abreviacion PRUEBA_BAJA)",
        "OTRA": "Sin EDN asignado (Abreviacion PRUEBA_OTRA sin EDN)", "LIGADA": None, "VACIA": "Sin EDN asignado"}
    assert {k[15:]: v["edn_id"] for k, v in m.items() if v["edn_id"]} == {"LIGADA": activo}
