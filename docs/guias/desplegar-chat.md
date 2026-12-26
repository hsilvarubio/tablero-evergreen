# Desplegar el chat "Pregúntale al negocio"

Lo hace el Orquestador desde los paneles de Supabase y Anthropic, sin consola (D-96). Primero en **desarrollo** y, cuando la evaluación pase, en **producción**. Las llaves no se pegan en el repositorio, en un chat ni en un correo.

| | Desarrollo | Producción |
|---|---|---|
| Proyecto de Supabase | `crm-beta-dev` (`pjitaqtizaoajezcagwy`) | `tablero-evergreen` (`evxxneqabbykdvcgqled`) |
| Desde dónde se usa | `http://localhost:8080` | la página de GitHub Pages |

## 1. Antes de empezar

- La base debe tener las migraciones `0030` a `0036`. En dev ya están; en producción, sigue `docs/reportes/C-05-produccion.md`.

## 2. Llave y tope de gasto en Anthropic

1. Entra a <https://platform.claude.com> con la cuenta de la empresa.
2. Crea dos espacios de trabajo (*Workspaces*): `crm-chat-dev` y `crm-chat-prod`. Así cada uno tiene su llave y su tope.
3. En los límites de cada espacio pon el gasto mensual máximo. Entre los dos no deben pasar de **USD 150** (D-92); por ejemplo, 30 en dev y 120 en producción.
4. Crea una llave (*API key*) en cada espacio. Solo se muestra una vez: pégala directo en el paso 4.

## 3. Crear la función

1. En Supabase, abre el proyecto y confirma en la dirección del navegador que es el correcto (tabla de arriba).
2. Menú **Edge Functions** → **Deploy a new function** → **Via Editor**.
3. Nombre: `preguntar`, exactamente así.
4. Borra el código de ejemplo y pega completo `supabase/functions/preguntar/index.ts`.
5. **Deploy function**.
6. En los detalles de la función, **apaga** "Verify JWT with legacy secret". No la deja abierta: la función valida la sesión con Supabase Auth en cada llamada y después revisa la lista blanca. Esa opción solo entiende el formato anterior de llaves y puede rechazar sesiones válidas. Revísala otra vez cada que vuelvas a pegar el código.
7. Abre la dirección de la función en el navegador: debe decir "Método no permitido." Eso confirma que existe y que no contesta preguntas sin sesión.

## 4. Poner el secreto

1. **Edge Functions** → **Secrets**.
2. Nombre `ANTHROPIC_API_KEY`, valor: la llave del espacio que corresponde a este proyecto. Guarda.

Es el único secreto que se agrega. La dirección del proyecto y su llave de servicio las pone Supabase.

## 5. Dar acceso a los usuarios

En el **SQL Editor**. Primero revisa que salgan las personas correctas (cambia los correos de ejemplo por los suyos):

```sql
select id, nombre, correo, rol, activo from public.perfiles
where correo in ('correo1@…', 'correo2@…', 'correo3@…', 'correo4@…');
```

Su rol debe ser `admin`, `direccion`, `comercial` o `puente`: con otro rol el chat no contesta aunque estén en la lista, porque da margen y saldos (D-25).

Si son las cuatro de D-88, dales acceso:

```sql
insert into public.chat_usuarios (perfil_id)
select id from public.perfiles
where activo and correo in ('correo1@…', 'correo2@…', 'correo3@…', 'correo4@…')
on conflict (perfil_id) do update set activo = true;
```

Para quitar a alguien: `update public.chat_usuarios set activo = false where perfil_id = '…';`

En dev basta tu usuario y el de prueba que use la evaluación.

## 6. Probar

1. Entra a la página con un usuario de la lista. Debe aparecer la pestaña **Pregúntale al negocio**.
2. Pregunta: *¿Cuánto vendimos este mes y cómo vamos contra el año pasado?* Debe responder en menos de 30 segundos con cifras, "Cómo lo calculé" y "Datos al".
3. Compara la venta con la que ya conoces.
4. Entra con un usuario fuera de la lista: no debe ver la pestaña.

## 7. Si algo falla

| Lo que se ve | Qué revisar |
|---|---|
| "El chat no respondió…" | La función no existe, tiene otro nombre o estás en una dirección no permitida (dev solo acepta `localhost:8080`) |
| "Falta configurar la llave del chat" | Paso 4 |
| "La llave del chat no es válida…" | La llave se copió mal o se borró en Anthropic |
| "…saturado o llegó a su tope de gasto" o "…puede ser el saldo o el modelo" | Saldo y tope en Anthropic; `chat_modelo` en `configuracion` |
| "No tienes acceso al chat" | Paso 5 |

Bitácora: **Edge Functions** → `preguntar` → **Logs** muestra solo el código y el tipo de error. El detalle de cada pregunta está en la base (solo admin):

```sql
select creado, estado, error, duracion_ms, costo_usd, jsonb_array_length(consultas) as consultas, pregunta
from public.chat_bitacora order by creado desc limit 20;
```

Gasto del mes:

```sql
select count(*) as preguntas, round(sum(costo_usd), 2) as usd from public.chat_bitacora where creado >= date_trunc('month', now());
```

**Si se filtra una llave:** borra la de Anthropic en su consola, crea otra y cambia el secreto (paso 4). Si es la de servicio de Supabase, cámbiala en **Project Settings → API Keys**.

## 8. Cambios sin volver a desplegar

Se hacen en la base y valen desde la siguiente pregunta:

| Qué | Dónde |
|---|---|
| Apagar el chat | `configuracion`, clave `chat_activo` = `false` |
| Instrucciones | `configuracion`, clave `chat_instrucciones` |
| Definiciones | tabla `analitica.glosario` |
| Preguntas por día | `chat_limite_diario`, o `chat_usuarios.limite_diario` para una persona |
| Modelo | `chat_modelo`, y sus precios en `chat_precios` |
| Rapidez contra profundidad | `chat_esfuerzo`: `low`, `medium` o `high` |

Solo si cambia `index.ts` hay que pegar otra vez el código (paso 3, sobre la función que ya existe).
