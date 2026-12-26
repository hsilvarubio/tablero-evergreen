# C-05 — Pasos para producción (`tablero-evergreen`)

Solo el Orquestador. Claude Code nunca toca producción (D-28) ni despliega la función (D-96).

> Identificadores (D-36): **producción** `tablero-evergreen` = `evxxneqabbykdvcgqled`; desarrollo `crm-beta-dev` = `pjitaqtizaoajezcagwy`. Antes de pegar nada, verifica en el panel que estás en `evxxneqabbykdvcgqled`.
>
> Requisito: C-04 aplicada en producción (0026 a 0029).

**Orden:** 1 sacar pendientes y foto previa → 2 cuatro migraciones → 3 verificación → 4 merge y push → 5 prueba rápida → 6 chat, solo cuando la evaluación en desarrollo pase. No hay cargas ni recálculos que correr.

## Qué pasa mientras el equipo usa el sistema

- **Primero el SQL, después el push.** Entre los dos, la página anterior ya no muestra los botones de editar, y "+ Nuevo prospecto" contesta con un mensaje de error. Lo demás sigue igual.
- **Al revés (push sin SQL) falla:** el cierre de mes en Admin y las cargas de ventas dependen de 0031.
- Avisa al equipo: **los datos de clientes y contactos se corrigen en el CRM Llyasa**; el CRM beta solo los muestra (D-87).
- Después del push, pide recargar la página (en celular, cerrar y volver a abrir).

## Paso 1. Antes de aplicar

**a. Saca los cambios que TI no haya capturado.** Al publicar desaparece la pantalla "Cambios por impactar", y la siguiente carga del CRM pisa lo editado en la beta con lo que traiga el archivo.

```sql
select estado, count(*) from public.cambios_crm where estado in ('pendiente', 'enviado') group by 1;
```

Si hay alguno, descarga el Excel desde Admin → "Cambios por impactar en CRM" **antes** del paso 2, con el filtro Estado en "Todos" (abre en "Pendiente" y el archivo solo trae lo filtrado), y mándalo a TI. Trae datos de clientes: no lo guardes en el repositorio. La historia se conserva en la base (`cambios_crm`, `contactos_beta`).

**b. Foto de las cifras** (se compara en el paso 3):

```sql
select m->>'anio' as anio, m->>'mes' as mes, m->>'F1' as f1, m->>'F2' as f2, m->>'F3' as f3, m->>'OTROS' as otros, m->>'total' as total
from jsonb_array_elements(public.controles_fuentes()) m order by (m->>'anio')::int, (m->>'mes')::int;
```

## Paso 2. SQL Editor: cada archivo completo, uno por uno y en este orden

```powershell
Get-Content -Raw -Encoding UTF8 supabase\migraciones\0030_c05_solo_lectura.sql | Set-Clipboard
```

| # | Archivo | Qué hace |
|---|---|---|
| 1 | `0030_c05_solo_lectura.sql` | E2: nadie edita clientes ni contactos, ni da de alta prospectos (D-87) |
| 2 | `0031_c05_cerrar_mes.sql` | E3: cerrar y reabrir un mes (D-86). No cierra ninguno |
| 3 | `0032_c05_analitica.sql` | E4: esquema `analitica`, rol `analista_ia` y `chat_consultar` |
| 4 | `0033_c05_chat.sql` | E5: tablas y funciones del chat. Nadie tiene acceso todavía |

- Las cuatro empiezan con la guardia de la ñ: si el texto llegó dañado, se detienen antes de cambiar nada.
- Son idempotentes: si una se corta, pégala completa otra vez.
- **No pegues ningún archivo anterior a 0030.** Varios reabren la edición o regresan funciones a una versión vieja.
- Ninguna escribe en `ventas`.
- `0023_c03_cuentas_nuevas.sql` y `0029_c04_edn_inactivo.sql` cambiaron en el repositorio solo para poder reaplicarlas en desarrollo. **No** se vuelven a pegar en producción.

## Paso 3. Verificación (solo lectura)

**a.** Repite la consulta 1b: debe salir **idéntica** a la foto. Aplicar no cambia ninguna cifra.

**b.** Permisos y estado inicial:

```sql
select has_function_privilege('authenticated', 'public.chat_consultar(text)', 'execute') as chat_directo,
       has_function_privilege('anon', 'public.cerrar_mes(integer, integer)', 'execute') as anon_cierra,
       has_table_privilege('analista_ia', 'public.contactos_crm', 'select') as ia_ve_contactos,
       has_table_privilege('analista_ia', 'public.clientes', 'select') as ia_ve_clientes,
       (select count(*) from public.cierres_mes) as cierres,
       (select count(*) from public.chat_usuarios) as con_chat,
       (select count(*) from analitica.glosario) as glosario;
```

Esperado: `false`, `false`, `false`, `false`, `0`, `0`, `25`.

## Paso 4. Publicar

Merge de `cola/C-05` a `main` y push.

## Paso 5. Prueba rápida

1. Ficha de un cliente: sin botones de editar y con el aviso de que los datos se corrigen en el CRM Llyasa.
2. Admin → **Cierre de mes**: diciembre aparece y no deja cerrarlo hasta que termine.
3. La pestaña **Pregúntale al negocio** no le aparece a nadie: falta el paso 6.

**Cerrar diciembre:** en enero, después de cargar las ventas completas del mes. El sistema no deja cerrar un mes que no ha terminado. No lo cierres mientras corre una carga. Al cerrar, la excepción de diciembre (interacción posterior a la compra) deja de aceptar capturas nuevas. Reabrir pide un motivo y queda registrado.

## Paso 6. Chat

Solo después de que la evaluación en desarrollo pase (`docs/reportes/C-05-chat-evaluacion.md`). Sigue `docs/guias/desplegar-chat.md` con el proyecto de producción: llave y tope de gasto, función `preguntar`, secreto `ANTHROPIC_API_KEY`, alta de los cuatro usuarios de D-88 y prueba.

**Primero, las migraciones `0034_c05b_ajustes_chat.sql`, `0035_c05b_dimensiones_por_separado.sql` y `0036_c05b_lineas_de_negocio.sql`** (cola C-05b), en ese orden y completas en el SQL Editor, como las demás. Solo cambian textos del glosario y de las instrucciones del chat, y no pisan lo que alguien ya haya editado. Verifica:

```sql
select (select como_se_calcula like '%linea_negocio%' from analitica.glosario where termino = 'Concentración') as glosario,
       (select valor like '%renglones vacíos%' from public.configuracion where clave = 'chat_instrucciones') as instrucciones,
       (select valor like '%cada dimensión por separado%' from public.configuracion where clave = 'chat_instrucciones') as dimensiones,
       (select valor like '%"Llantas" sin aclarar es Llanta Camión más Llanta AyC%' from public.configuracion where clave = 'chat_instrucciones') as lineas,
       (select valor like '%se dice solo del cierre de mes del sistema%' from public.configuracion where clave = 'chat_instrucciones') as cerrado,
       (select count(*) = 3 from analitica.glosario where termino in ('Llantas', 'Llanta de camión', 'Líneas de negocio')) as terminos;
```

Esperado: las seis columnas en `true`. Después despliega la función con el `index.ts` de C-05b; si ya la habías pegado en producción, vuelve a pegarla.

Para confirmar que lo desplegado es lo del repositorio (sirve en dev y en producción): abre `index.ts` en el editor de la función en el panel, selecciona todo, copia y corre esto en PowerShell desde la carpeta del repositorio. Debe decir `True`:

```powershell
$n = { param($t) ($t -replace "`r`n", "`n").Trim() }
(& $n (Get-Clipboard -Raw)) -ceq (& $n (Get-Content -Raw -Encoding UTF8 supabase\functions\preguntar\index.ts))
```

Antes de dar de alta, confirma dos cosas:

- La base no guarda el secreto de sesiones como ajuste (algunos proyectos viejos sí). Debe dar **0**; si no, avísame antes de abrir el chat:

  ```sql
  select count(*) from pg_db_role_setting where array_to_string(setconfig, ',') like '%jwt_secret%';
  ```


- Los cuatro tienen rol `admin`, `direccion`, `comercial` o `puente`. Con otro rol el chat no les contesta, porque da margen y saldos (D-25).

A Anthropic también viajan los **nombres de los EDN** (asignado, acreditado y su actividad). Ya está autorizado (D-98); no hay nada que confirmar.
