# C-02 — Pasos para producción (`tablero-evergreen`)

Solo el Orquestador. Claude Code nunca toca producción (D-28).

> Identificadores (D-36): **producción** `tablero-evergreen` = `evxxneqabbykdvcgqled`; desarrollo `crm-beta-dev` = `pjitaqtizaoajezcagwy`. Antes de pegar nada, verifica en el panel que estás en `evxxneqabbykdvcgqled`.
>
> Requisito: C-01 ya aplicada en producción (0001 a 0011, ver `C-01-produccion.md`). Los archivos de abajo ya se aplicaron y se repitieron en desarrollo (ver `C-02.md`).

## 1. SQL Editor: pega y ejecuta cada archivo completo, uno por uno y en este orden

| # | Archivo | Qué hace |
|---|---|---|
| 1 | `supabase/migraciones/0012_c02_fuentes_metas.sql` | Regiones/plazas (D-61), configuración, cuentas base (D-46), las 3 fuentes (D-45), metas por mes, fuente y EDN (D-47, D-48), potencial y participación (D-50), Crédito Express (D-57), `validar_factor_camion()` |
| 2 | `supabase/migraciones/0013_c02_tablero.sql` | Tablero v2 contra la meta (D-41 a D-49, D-59): `tablero_resumen`, `cierre_estimado`, desempeño de EDN |
| 3 | `supabase/migraciones/0014_c02_edn.sql` | Pantallas del EDN (E3): interacción v2 y expediente automático (D-54), semana de campo, tripartitas y ejecutivas de negociación, clientes con caída/potencial/Crédito Express, agenda del EDN v2 |
| 4 | `supabase/migraciones/0015_c02_incorporacion.sql` | Incorporación (E4): estatus comercial de 8 columnas (D-56), competencia, datos comerciales, kanban v2 |
| 5 | `supabase/migraciones/0016_c02_agendas.sql` | Agendas (E5): avisos, tripartitas, prioridades 11–13 de Héctor Real, agenda de Comercial y Negociación |
| 6 | `supabase/migraciones/0017_c02_cargas.sql` | Cargas desde Admin (E6): staging privado y funciones solo-admin |
| 7 | `supabase/migraciones/0018_c02_rendimiento.sql` | Rendimiento con la serie completa: índice parcial cubriente de Llanta Camión, `mezcla_familia` en línea, `periodo_datos` por índices, `analyze` de ventas |

Son idempotentes. 0013, 0014 y 0015 hacen `drop function` de firmas de C-01 que cambiaron (`desempeno_edn`, `buscar_clientes`, `kanban_expedientes`), así que **después de 0015 ya no se pueden volver a pegar 0007, 0009 ni 0011** (regresarían la firma vieja). Si alguno marca error, detente y avísame con el mensaje exacto.

No hay cambios fuera del esquema `public` en esta cola.

Al terminar, ejecuta `notify pgrst, 'reload schema';` y revisa Advisors → Security Advisor: no debe quedar ninguna tabla sin RLS.

**Aviso esperado del Security Advisor:** "Function Search Path Mutable" en `public.fuente_venta` y `public.mezcla_familia`. Es a propósito (0012 y 0018): son funciones SQL immutable, no son SECURITY DEFINER y no leen tablas. Sin `search_path`, Postgres las mete dentro del plan, y eso fue parte de lo que devolvió el tablero a ~1 s. No es una falla: sigue con el procedimiento.

## 2. Carga de datos (PowerShell, en la raíz del repositorio)

Con todos los archivos en `C:\Datos\CRM-beta`:
- los 21 `VENTAS_AAAA_MM.xlsx` (ene 2025 a ago 2026, y dic 2026 al 19);
- los CSV `VENTAS_SEP_2026.csv`, `VENTAS_OCT_2026.csv` y `VENTAS_NOV_2026.csv`;
- `REGIONES*.xlsx` y `CRedito_Express_DDMMAAAA.xlsx`;
- lo de C-01.

**La carga completa tardó 7 min 31 s en desarrollo** (417,596 renglones de ventas). Pasa de 5 min, así que en producción va **por año, en tres corridas**. Cada corrida pide escribir `CARGAR PRODUCCION`.

```powershell
python scripts/cargar_datos.py --entorno dev --en-seco --carpeta "C:\Datos\CRM-beta"   # opcional: conteos y controles sin conectarse

# 1) Ventas 2025: 12 archivos, 190,477 renglones, ~4.5 min
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo ventas --anio 2025
# 2) Ventas 2026: 12 archivos (9 Excel y 3 CSV), 227,119 renglones, ~5 min
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo ventas --anio 2026
# 3) Lo demás (catálogos, regiones, clientes, contactos, histórico, prospectos, Crédito Express): congela la base y genera las metas
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo sucursales,zonas,regiones,productos,clientes,contactos,hist,prospectos,credito
```

- **El orden importa.** Las corridas 1 y 2 son parciales (`--anio`) y no congelan la base; lo avisan al terminar. La corrida 3 ya encuentra toda la venta cargada, así que congela la base (D-46) con dic 2025–nov 2026 completos y genera las metas.
- **Tiempo por corrida.** En desarrollo, las ventas entraron a ~1,190 renglones por segundo, en lotes de 1,000 y una llamada por lote. Cada corrida termina recalculando zonas, potencial e incorporación (~1 min 40 s). Ninguna llamada se acerca a los 3 min del `service_role`.
- **Controles** (piezas de Llanta Camión, total / Pilar 1). La carga los imprime por mes y deben coincidir con estos. La misma tabla está en `tests/test_c02_controles_ventas.py`.

| Mes | 2025 | 2026 |
|---|---|---|
| ene | 5,670 / 2,983 | 5,401 / 3,214 |
| feb | 5,550 / 2,881 | 4,624 / 2,634 |
| mar | 5,986 / 3,329 | 5,470 / 3,037 |
| abr | 6,267 / 3,577 | 5,484 / 2,934 |
| may | 7,445 / 3,933 | 5,302 / 2,772 |
| jun | 6,713 / 3,876 | 5,337 / 2,904 |
| jul | 6,990 / 3,707 | 5,500 / 2,928 |
| ago | 6,355 / 3,536 | 5,312 / 2,834 |
| sep | 6,468 / 3,640 | 5,078 / 2,771 |
| oct | 7,310 / 4,281 | 5,594 / 3,144 |
| nov | 5,402 / 3,061 | 5,026 / 2,976 |
| dic | 6,364 / 3,871 | al 19: 4,019 / 2,485 |

- **Después de las tres corridas**, en el SQL Editor, ejecútalo solo, fuera de una transacción:
  ```sql
  vacuum (analyze) public.ventas;
  ```
  La carga borra y reinserta meses completos. Sin este paso, el planificador estima mal y el índice cubriente de 0018 tiene que revisar la tabla. En desarrollo, el tablero pasó de más de 8 s (la API lo cortaba) a ~1 s (§ rendimiento de `C-02.md`).
- **Cuentas base y metas.** Comprueba al final de la corrida 3 que la base quedó con 12 meses. En desarrollo dio **2,771 cuentas**, `lista_meses` 2025-12 a 2026-11, y metas para 13 meses:
  ```sql
  select valor from public.configuracion where clave = 'base_meses';   -- deben ser 12 meses: 2025-12,…,2026-11
  ```
  Si quedó con menos meses (por ejemplo, si la corrida 3 se hizo antes que las de ventas), córrelo a mano en el SQL Editor. La marca "Base provisional" desaparece sola cuando hay 12 meses.
  ```sql
  select public.congelar_base();          -- devuelve cuentas y meses usados; deben ser 12 meses
  select public.generar_metas(true);       -- T-14: recalcula metas por fuente y EDN; sobrescribe ediciones manuales
  ```
  Desde la pantalla, Admin → Cargas de datos → "Congelar cuentas base" (escribiendo CONGELAR) hace lo mismo que la primera línea.

## 3. Pasos manuales

1. **Ejecutivas de negociación (T-17).** La tabla `ejecutivas_negociacion` nace con EJECUTIVO6 (Ilse R.) y EJECUTIVO7 (Gladys A.) sin usuario. Cuando existan sus usuarios con rol `negociacion`, ligalos para que vean sus tripartitas:
   ```sql
   update public.ejecutivas_negociacion set perfil_id = (select id from public.perfiles where correo = '<correo de Ilse>')   where clave = 'EJECUTIVO6';
   update public.ejecutivas_negociacion set perfil_id = (select id from public.perfiles where correo = '<correo de Gladys>') where clave = 'EJECUTIVO7';
   ```
2. **Factor de 10 llantas por camión al año (D-50): se queda en 10** (ARIA, 21 dic). No hay que cambiar nada. Para revisar el hallazgo con los datos de producción, en el SQL Editor:
   ```sql
   select public.validar_factor_camion();
   ```
   Devuelve cuántos clientes TYCMORS con camiones registrados compraron Llanta Camión en al menos 9 de los 12 meses previos al corte, y los percentiles de llantas que **nos compran** por camión al año. En desarrollo, con la serie completa: n = 111, p10 1.5, p25 2.8, **mediana 7.0**, p75 14.9, p90 73.0. La mediana no mide su consumo: esos clientes son candidatos a ganar más participación (`C-02.md` §6).
3. **Revisar SUCURSAL LOPEZ MATEOS (T-13):** está en el catálogo de sucursales pero no en REGIONES. Mientras no se agregue, sus ventas no tienen plaza.

## 4. Página

Haz merge de `cola/C-02` a `main` y push. La librería nueva `vendor/xlsx-0.20.3.js` (SheetJS CE, solo se descarga al abrir Admin → Cargas de datos) va en el repositorio; su SHA-256 está en `vendor/LEEME.md`.
