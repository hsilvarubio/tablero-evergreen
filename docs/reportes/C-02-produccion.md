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

Son idempotentes. 0013, 0014 y 0015 hacen `drop function` de firmas de C-01 que cambiaron (`desempeno_edn`, `buscar_clientes`, `kanban_expedientes`), así que **después de 0015 ya no se pueden volver a pegar 0007, 0009 ni 0011** (regresarían la firma vieja). Si alguno marca error, detente y avísame con el mensaje exacto.

No hay cambios fuera del esquema `public` en esta cola.

Al terminar, ejecuta `notify pgrst, 'reload schema';` y revisa Advisors → Security Advisor: no debe quedar ninguna tabla sin RLS.

## 2. Carga de datos (PowerShell, en la raíz del repositorio)

Con todos los archivos en `C:\Datos\CRM-beta`: los 20 `VENTAS_AAAA_MM.xlsx` (ene 2025 a ago 2026 y dic 2026), los CSV de sep, oct y nov 2026, `REGIONES*.xlsx`, `CRedito_Express_DDMMAAAA.xlsx` y lo de C-01.

```powershell
python scripts/cargar_datos.py --entorno dev --en-seco --carpeta "C:\Datos\CRM-beta"   # opcional: conteos y controles sin conectarse
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta"
```

Te pide escribir `CARGAR PRODUCCION`.

- **Tiempo.** Las ventas viajan en lotes de 1,000 renglones, una llamada por lote, así que ninguna llamada se acerca al límite de 3 min del `service_role`. En desarrollo, 63,208 renglones (sep–nov) tardaron 53 s, y la carga completa 1 min 11 s. A ese ritmo, ~370,000 renglones son ~5–6 min solo de ventas. Ver `C-02.md` §6 para la medición con la serie completa.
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

- **Cuentas base y metas.** Si `cuentas_base` está vacía, la primera carga congela la base sola (D-46) y genera las metas. Con la serie completa cargada desde el principio, la base sale con dic 2025–nov 2026 completos y la marca "Base provisional" no aparece. Si la base ya se había congelado con meses incompletos, córrelo a mano en el SQL Editor:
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
2. **Factor de 10 llantas por camión al año (D-50).** Con la serie completa cargada, en el SQL Editor:
   ```sql
   select public.validar_factor_camion();
   ```
   Devuelve cuántos clientes TYCMORS con camiones registrados compraron Llanta Camión en al menos 9 de los 12 meses previos al corte, y los percentiles de llantas por camión al año. En desarrollo dio n = 94, p10 1.3, p25 2.6, **mediana 5.8**, p75 12.0, p90 74.4, contra el factor configurado de 10 (detalle en `C-02.md` §6). Si la mediana de producción se parece, el factor 10 sobrestima el potencial; ajustarlo es una decisión de negocio (`update public.configuracion set valor = '…' where clave = 'llantas_por_camion_anio';` y luego `select public.recalcular_potencial();`).
3. **Revisar SUCURSAL LOPEZ MATEOS (T-13):** está en el catálogo de sucursales pero no en REGIONES. Mientras no se agregue, sus ventas no tienen plaza.

## 4. Página

Haz merge de `cola/C-02` a `main` y push. La librería nueva `vendor/xlsx-0.20.3.js` (SheetJS CE, solo se descarga al abrir Admin → Cargas de datos) va en el repositorio; su SHA-256 está en `vendor/LEEME.md`.
