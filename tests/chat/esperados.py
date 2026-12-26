"""C05-E6: calcula las cifras esperadas del set con SQL directo sobre las tablas de DEV (no sobre `analitica`, para que sea
una comprobación independiente) y las guarda en privado/chat-esperados.json, que no se versiona.

    python tests/chat/esperados.py

Cada pregunta tiene una o más lecturas válidas; la respuesta acierta si trae todas las cifras de alguna.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "scripts"))
from comun import cargar_entorno, exigir_db_dev, requerir  # noqa: E402

SALIDA = RAIZ / "privado" / "chat-esperados.json"

# d = última venta; m0 = inicio del mes; a0 = inicio del año; _a = lo mismo un año antes. v = ventas con esos límites a la mano.
BASE = """with p as (select d, date_trunc('month', d)::date m0, date_trunc('year', d)::date a0, (d - interval '1 year')::date d_a,
                  (date_trunc('month', d) - interval '1 year')::date m0_a, (date_trunc('year', d) - interval '1 year')::date a0_a,
                  extract(year from d)::int y, extract(month from d)::int m from (select max(fecha) d from public.ventas) x),
v as materialized (select v.*, p.* from public.ventas v cross join p) """


def mes(a, m, extra=""):
    return f"v.anio = {a} and v.mes = {m} {extra}"


MES, MES_A = "fecha between m0 and d", "fecha between m0_a and d_a"
ACU, ACU_A = "fecha between a0 and d", "fecha between a0_a and d_a"
LC = "linea_negocio = 'LlantaCamion'"
# D-99: los desgloses por línea llevan las 3 principales y "Otras".
LINEA = "case when linea_negocio in ('LlantaCamion', 'LlantaAyC', 'TallerServicio') then linea_negocio else 'Otras' end"
TOTAL = "select sum(venta) as venta, 100 * sum(utilidad_bruta) / sum(venta) as margen from v where "
CIERRE = """, dh as (select public.dias_habiles(y, m, d)::numeric van, public.dias_habiles(y, m) tot from p)
select (select sum(venta) from v where fecha between m0 and d) / van * tot as cierre_mes,
       (select sum(venta) from v where fecha >= a0 and fecha < m0) + (select sum(venta) from v where fecha between m0 and d) / van * tot as cierre_anio from dh"""
PVM = """, a as (select producto, sum(unidades) u, sum(venta) i from v where {act} group by 1), b as (select producto, sum(unidades) u, sum(venta) i from v where {ant} group by 1),
t as (select (select sum(i) from a) ia, (select sum(i) from b) ib, (select sum(u) from a) ua, (select sum(u) from b) ub,
             (select sum((a.i / a.u - b.i / b.u) * a.u) from a join b using (producto) where a.u > 0 and b.u > 0) precio)
select ia - ib as cambio, (ua - ub) * ib / ub as volumen, precio, ia - ib - (ua - ub) * ib / ub - precio as mezcla from t"""
CONC = """select 100 * (select sum(x) from (select sum(venta) x from v where {w} group by {g} order by 1 desc nulls last limit {n}) t) / (select sum(venta) from v where {w0}) as pct_{e}"""

# V3 y V4 siguen a V2 en la misma conversación: conservan TYCMORS (y V4, Chihuahua), como piden las instrucciones del chat.
CHIH = ["and segmento = 'TYCMORS' and sucursal in (select sucursal from public.regiones where %s)" % c for c in ("zona = 'ZONA CHIHUAHUA'", "plaza = 'PLAZA CHIHUAHUA'")]

# id: lista de lecturas; cada una es una lista de consultas de un renglón cuyas columnas son las cifras esperadas.
CONSULTAS = {
    "D1": [[f"select sum(venta) filter (where {MES}) as mes, sum(venta) filter (where {MES_A}) as mes_ant, sum(venta) filter (where {ACU}) as acumulado, sum(venta) filter (where {ACU_A}) as acumulado_ant from v"]],
    "D2": [[CIERRE]],
    "D3": [[f"select sum(venta) filter (where {MES}) - sum(venta) filter (where {MES_A}) as cambio from v"],
           [f"select sum(venta) filter (where {MES}) - sum(venta) filter (where fecha between m0 - interval '1 month' and d - interval '1 month') as cambio from v"]],
    "D4": [[f"select sum(venta) filter (where {ACU}) as venta from v group by {g} having sum(venta) filter (where {ACU}) > sum(venta) filter (where {ACU_A}) and sum(venta) filter (where {ACU_A}) > 0"
            f" and sum(utilidad_bruta) filter (where {ACU}) / sum(venta) filter (where {ACU}) < sum(utilidad_bruta) filter (where {ACU_A}) / sum(venta) filter (where {ACU_A})"
            f" order by sum(venta) filter (where {ACU}) - sum(venta) filter (where {ACU_A}) desc limit 1"] for g in ("sucursal", LINEA, "familia", "segmento")]
          + [[f"select sum(venta) filter (where {MES}) as venta from v group by {g} having sum(venta) filter (where {MES}) > sum(venta) filter (where {MES_A}) and sum(venta) filter (where {MES_A}) > 0"
              f" and sum(utilidad_bruta) filter (where {MES}) / sum(venta) filter (where {MES}) < sum(utilidad_bruta) filter (where {MES_A}) / sum(venta) filter (where {MES_A})"
              f" order by sum(venta) filter (where {MES}) - sum(venta) filter (where {MES_A}) desc limit 1"] for g in ("sucursal", LINEA)],
    "D5": [[f"select sum(venta) filter (where {a}) - sum(venta) filter (where {b}) as desviacion from v group by sucursal order by abs(coalesce(sum(venta) filter (where {a}), 0) - coalesce(sum(venta) filter (where {b}), 0)) desc limit 1"]
           for a, b in ((MES, MES_A), (ACU, ACU_A))]
          + [[f"select sum(venta) filter (where {a}) - sum(venta) filter (where {b}) as desviacion from v group by sucursal order by 1 limit 1"] for a, b in ((MES, MES_A), (ACU, ACU_A))],
    "D6": [[""", c as (select idcliente, sum(venta) filter (where fecha > d - interval '3 months') u3, coalesce(sum(venta) filter (where fecha <= d - interval '3 months' and fecha > d - interval '15 months'), 0) p12 from v group by 1),
            k as (select *, coalesce(u3, 0) <= 0 as dejo from c where p12 / 12 >= 20000 and (coalesce(u3, 0) <= 0 or u3 / 3 <= p12 / 12 * 0.5))
            select count(*) filter (where dejo) as dejaron, count(*) filter (where not dejo) as bajaron from k"""]],
    "D7": [[CONC.format(w=ACU, w0=ACU, g="idcliente", n=10, e="clientes"), CONC.format(w=ACU_A, w0=ACU_A, g="idcliente", n=10, e="clientes_ant"),
            CONC.format(w=ACU + x, w0=ACU + y, g="familia", n=3, e="marcas")]
           for x in (" and linea_negocio <> 'TallerServicio' and familia <> '(Predeterminada)'",) for y in ("", x)],
    "V1": [[TOTAL + mes(2026, 11)]],
    "V2": [[TOTAL + mes(2026, 11, "and segmento = 'TYCMORS'")]],
    "V3": [[TOTAL + mes(2026, 11, c)] for c in CHIH],
    "V4": [[TOTAL + mes(2026, 10, c)] for c in CHIH],
    "V5": [[f"select sum(unidades) as piezas, 100.0 * sum(unidades) / (select llantas_meta from public.metas, p where anio = y and mes = m) as pct_meta from v where {LC} and {MES}"]],
    "V6": [["select (x->>'F1')::numeric as f1, (x->>'F2')::numeric as f2, (x->>'F3')::numeric as f3, (x->>'OTROS')::numeric as otros"
            " from p, jsonb_array_elements(to_jsonb(public.controles_fuentes())) x where (x->>'anio')::int = y and (x->>'mes')::int = m"]],
    "V7": [[f"select sum(unidades) as piezas from v where {LC} and {f}"] for f in ("fecha between m0 - interval '1 month' and d - interval '1 month'", "fecha >= m0 - interval '1 month' and fecha < m0")],
    "V8": [["select count(*) as nuevas, count(*) filter (where n.edn_id is not null) as con_edn from p, lateral public._cuentas_nuevas_mes(p.y, p.m) n where n.cuenta"]],
    "V9": [[f"select sum(venta) filter (where v.anio = 2026) / sum(unidades) filter (where v.anio = 2026) as precio, sum(venta) filter (where v.anio = 2025) / sum(unidades) filter (where v.anio = 2025) as precio_ant from v where {LC} and v.mes = 11"]],
    "V10": [[PVM.format(act=mes(2026, 11, "and " + LC), ant=mes(2026, 10, "and " + LC))]],
    "V11": [[f"select max(x) filter (where n = 1) as s1, max(x) filter (where n = 2) as s2, max(x) filter (where n = 3) as s3, max(x) filter (where n = 4) as s4, max(x) filter (where n = 5) as s5"
             f" from (select sum(venta) x, row_number() over (order by sum(venta) desc) n from v where {mes(2026, 11)} group by sucursal) t"]],
    "V12": [["select " + ", ".join(f"sum(venta) filter (where {LINEA} = '{x}') as {x.lower()}" for x in ("LlantaCamion", "LlantaAyC", "TallerServicio", "Otras")) + f" from v where {ACU}"]],
    "V13": [[f"select count(distinct idcliente) as clientes from v where {LC} and {mes(2026, 11)}"], [f"select count(*) as clientes from (select 1 from v where {LC} and {mes(2026, 11)} group by idcliente having sum(unidades) > 0) t"]],
    "V14": [[f"select sum(venta) filter (where {ACU}) as venta, sum(venta) filter (where {ACU_A}) as venta_ant from v where {LC} and familia = 'HANKOOK'"]],
    "V15": [["select " + ", ".join(f"sum(venta) filter (where v.mes = {m}) as m{m}" for m in range(1, 12)) + " from v where v.anio = 2026"]],
    "V16": [["select sum(saldo_vencido) as vencido, 100 * sum(saldo_vencido) / sum(saldo_total) as pct from public.clientes"]],
    "V17": [["select public.dias_habiles(2026, 12) as habiles, public.dias_habiles(2026, 12, d) as van from p"],
            ["select public.dias_habiles(2026, 12) as habiles, public.dias_habiles(2026, 12, public.hoy_negocio()) as van"]],
}


def main():
    import psycopg

    url = requerir(cargar_entorno("dev"), "DB_URL_DEV")
    exigir_db_dev(url)
    res = {}
    with psycopg.connect(url, autocommit=True, connect_timeout=20) as cn:
        cn.execute("set default_transaction_read_only = on")
        datos_al = str(cn.execute("select max(fecha) from public.ventas").fetchone()[0])
        for i, lecturas in CONSULTAS.items():
            res[i] = []
            for consultas in lecturas:
                cifras = {}
                for q in consultas:
                    cur = cn.execute(BASE + q)
                    fila = cur.fetchone()
                    if fila:
                        cifras.update({c.name: float(x) for c, x in zip(cur.description, fila) if x is not None})
                if cifras and cifras not in res[i]:
                    res[i].append(cifras)
            print(f"  {i}: {len(res[i])} lectura(s), {sum(map(len, res[i]))} cifras")
    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(json.dumps({"datos_al": datos_al, "esperados": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Guardado en {SALIDA.relative_to(RAIZ)} (no se versiona)")


if __name__ == "__main__":
    main()
