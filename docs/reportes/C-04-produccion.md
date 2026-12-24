# C-04 — Pasos para producción (`tablero-evergreen`)

Solo el Orquestador. Claude Code nunca toca producción (D-28). Todo lo de abajo ya se aplicó y se probó en desarrollo (ver `C-04.md`).

> Identificadores (D-36): **producción** `tablero-evergreen` = `evxxneqabbykdvcgqled`; desarrollo `crm-beta-dev` = `pjitaqtizaoajezcagwy`. Antes de pegar nada, verifica en el panel que estás en `evxxneqabbykdvcgqled`.
>
> Requisito: C-03 aplicada en producción (0020 a 0025).

**Orden:** 1 foto previa → 2 cuatro migraciones → 3 verificación → 4 merge y push → 5 prueba rápida. No hay cargas ni recálculos que correr.

## Qué pasa mientras el equipo usa el sistema

- **Primero el SQL, después el push.** La página actual sigue funcionando con el SQL nuevo.
- **Entre el SQL y el push:** en el tablero, F2 de diciembre baja y Otros sube de inmediato, pero sin la línea "Cuentas nuevas sin EDN" que lo explica. Avisa a Dirección antes de empezar.
- **Al revés (push sin SQL) sí falla:** la pestaña "Sin EDN" marca error y Admin no puede cargar Clientes (CRM).
- **Después del push:** GitHub Pages tarda unos minutos y los navegadores guardan la versión anterior. Pide recargar la página (en celular, cerrar y volver a abrir).
- Para que la ventana sea corta, deja listo el merge antes de pegar la primera migración.

## Paso 1. Foto previa (solo lectura)

Guarda los resultados; se comparan en el paso 3.

```sql
select m->>'mes' as mes, m->>'F1' as f1, m->>'F2' as f2, m->>'F3' as f3, m->>'OTROS' as otros, m->>'total' as total, m->>'max_fecha' as al
from jsonb_array_elements(public.controles_fuentes()) m
where (m->>'anio')::int = 2026 and (m->>'mes')::int >= 10 order by (m->>'mes')::int;
```

```sql
select a.abreviacion, p.nombre, p.rol, p.activo
from public.edn_abreviacion a join public.perfiles p on p.id = a.perfil_id order by 1;
```

La segunda debe traer las cinco de D-81: `ESOTO`, `DESARROLLONEG`, `DESARROLLONEG2`, `DESARROLLONEG3` y `REGCOMCH`, cada una con su EDN activo. **Si aparece `EDSOTO` (la sembró C-03), la 0026 la quita:** D-81 la trata como inactiva.

## Paso 2. SQL Editor: cada archivo completo, uno por uno y en este orden

Copia siempre como UTF-8, desde la raíz del repositorio:

```powershell
Get-Content -Raw -Encoding UTF8 supabase\migraciones\0026_c04_f2_edn.sql | Set-Clipboard
```

Las cuatro empiezan con la guardia de la ñ: si el texto llegó dañado, se detienen antes de cambiar nada.

| # | Archivo | Qué hace |
|---|---|---|
| 1 | `0026_c04_f2_edn.sql` | E1: desde dic 2026, F2 sin crédito a un EDN pasa a Otros (D-82). Liga D-81 si falta alguna y quita las 5 Abreviaciones inactivas (solo la primera vez) |
| 2 | `0027_c04_hoy_negocio.sql` | E4: "hoy" en la zona horaria del negocio (D-85) |
| 3 | `0028_c04_carga_crm.sql` | E2: cargar Clientes (CRM) desde Admin y marca "No viene en el CRM del…" |
| 4 | `0029_c04_edn_inactivo.sql` | E5: texto "EDN inactivo" |

- Ninguna escribe en `ventas` ni la recorre completa, así que **no hay recálculos por mes que correr**.
- Son idempotentes: si una se corta, pégala completa otra vez.
- **No pegues ningún archivo anterior a 0026.** Regresaría funciones a una versión vieja. Si llega a pasar, avísame con el nombre del archivo.
- 0009 cambió en el repositorio solo para las pruebas de desarrollo. No va a producción.

## Paso 3. Verificación (solo lectura)

**a.** Repite la primera consulta del paso 1 y compara:

| | Esperado |
|---|---|
| Octubre y noviembre | idénticos a la foto |
| Diciembre: F1, F3, total | idénticos a la foto |
| Diciembre: F2 + Otros | la misma suma que en la foto; lo que baja F2 lo sube Otros |

Con ventas al 21 dic, desarrollo da F1 3,385 · F3 122 · total 4,265, y F2 + Otros = 758. En desarrollo F2 queda en 0 porque ahí no hay EDN ligados. **En producción F2 depende de las interacciones que los EDN ya registraron**, así que no tengo una cifra exacta que darte.

**b.** Cuentas nuevas de diciembre, con y sin EDN:

```sql
select count(*) filter (where cuenta) as cumplen, count(*) filter (where cuenta and edn_id is not null) as con_edn,
       count(*) filter (where cuenta and edn_id is null) as sin_edn, coalesce(sum(piezas) filter (where cuenta and edn_id is null), 0) as piezas_sin_edn
from public._cuentas_nuevas_mes(2026, 12);
```

Con ventas al 21 dic, `cumplen` = 11. En desarrollo son 0 con EDN y 11 sin EDN (543 piezas).

**c.** El resto, en una sola consulta:

```sql
select public.hoy_negocio() as hoy_en_mexico,
       (select count(*) from pg_proc p where p.pronamespace = 'public'::regnamespace and p.prosrc ~* '\mcurrent_date\M') as con_fecha_utc,
       (select count(*) from public.edn_abreviacion where abreviacion in ('ESOTO','DESARROLLONEG','DESARROLLONEG2','DESARROLLONEG3','REGCOMCH')) as ligas_d81,
       (select count(*) from public.edn_abreviacion where abreviacion in ('EDSOTO','MVAZQUEZ','AARREDONDO','JFERNANDEZ','FROJAS')) as ligas_inactivas,
       has_function_privilege('anon', 'public.carga_confirmar_clientes(uuid, integer)', 'execute') as anon_puede_cargar;
```

Esperado: la fecha de hoy en México, `0`, `5`, `0`, `false`.

**Si algo no coincide, detente antes del push y mándame el resultado.**

**d.** Antes de la **próxima carga de Evergreen** con el script (no hace falta hoy):

```sql
select count(*) from public.prospectos p where to_jsonb(p)::text like '%x000D%';
```

Esperado: `0`, como en desarrollo. Si da más, no cargues Evergreen y avísame: el script ahora limpia ese texto y esos prospectos cambiarían de identificador.

## Paso 4. Página

Haz merge de `cola/C-04` a `main` y push. No hay librerías nuevas.

## Paso 5. Prueba rápida (5 min), con tu usuario admin

1. **Tablero:** abajo de F1–F3 aparece "Otros" con "Cuentas nuevas sin EDN: N cuentas · P piezas", igual que el paso 3b. Tócalo: abre la lista con el motivo de cada una.
2. **Clientes** en computadora: todas las columnas sin barra horizontal. Cambia a Tarjetas y recarga: se conserva. En celular abre como tarjetas.
3. **Una ficha:** dice "EDN asignado (Abreviacion)" y la zona aparte.
4. **Después de las 18:00:** la Agenda dice la fecha de hoy, no la de mañana.
5. **Admin → Cargas de datos → Clientes (CRM):** elige el archivo, escribe **la fecha del archivo** y pulsa Leer. Revisa el resumen y **cancela** si solo estás probando.
   - Con el mismo CRM ya cargado, casi todo sale en 0.
   - "Más del 5% de los clientes no viene" significa que el archivo parece incompleto: no lo confirmes sin revisarlo.

## Si hay que regresar

- **Página:** `git revert` del merge y push. La página anterior funciona con el SQL nuevo.
- **F2 como antes**, sin tocar funciones: `update public.configuracion set valor = '2099-01' where clave = 'f2_solo_edn_desde';`
