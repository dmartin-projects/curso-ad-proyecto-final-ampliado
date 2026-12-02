# Gastos ampliado — el proyecto final con las ampliaciones del curso

Es Gastos (módulos 70-83) con las ampliaciones de las Partes 6 y 7 encima. **Cada módulo es un commit**, y sus ejercicios resueltos van en el commit siguiente (`git log --oneline`). Para ver qué añade un módulo: `git show <commit> --stat`. Para ver el proyecto tal como queda al terminar un módulo: `git switch --detach <commit>`.

## Resumen de las ampliaciones

| Módulo | Qué añade | Dónde mirar |
|---|---|---|
| **84 · OpenTelemetry y Grafana** | *Observability*: *traces*, *logs* y *metrics* de la web, Celery y la IA (atributos `gen_ai.*`) en Grafana (Tempo, Loki, Prometheus), con un panel y alertas provisionados. Apagado por defecto | `backend/core/telemetria.py`, `compose.observabilidad.yaml`, `infra/observabilidad/` |
| **85 · Kafka y FastAPI** | *Event-driven architecture*: *transactional outbox* en Django, un *relay* que publica en Kafka y un microservicio FastAPI (`estadisticas/`) que consume los *events*, mantiene su propia proyección en PostgreSQL y sirve estadísticas (tendencias, días de la semana). *Dead letter queue* para los mensajes venenosos | `backend/eventos/`, `estadisticas/`, `compose.eventos.yaml` |
| **86 · Despliegue profesional** | El *frontend* en Vercel (una *preview* por *pull request*) y la API en AWS: una EC2 bajo demanda con staging y producción detrás de un único Caddy, Aurora Serverless v2 con IAM (sin contraseñas), S3, Terraform (AWS, Vercel, Hostinger), secretos en SOPS → SSM y despliegues por SSM Run Command con OIDC (sin SSH ni claves) | `frontend/vercel.json`, `compose.prod.yaml`, `compose.edge.yaml`, `infra/`, `.github/workflows/` |
| **86b · SQS + Lambda** | Los tickets, leídos en una Lambda detrás de SQS: un puerto con dos *adapters* (Celery o SQS), la Lambda sin acceso a la base de datos (habla con la API firmando cada petición), *partial batch response*, DLQ con alarma | `backend/tickets/`, `backend/Dockerfile` (`--target lambda`), `infra/terraform/tickets.tf` |
| **87 · Arquitectura hexagonal (finanzas)** | *Hexagonal architecture* con CQRS y estructura explícita en la app `finanzas`, un archivo por clase: `domain/` (`bo/`, `vo/`, `enums/`, `exceptions/`, `events/`, `read_models/`, `repositories/` con las interfaces `I*CommandRepository` e `I*QueryService`), `application/` (un paquete por *use case* con su interfaz `I*UseCase` y sus `dtos/` `*InputDTO`/`*OutputDTO`; `ports/`) e `infrastructure/` (`api/v1/` con *views*, *serializers* y `urls.py`; `database/` con `models/` y `repositories/`; `container.py` como *composition root*); `config/api_v1.py` como router principal; capas vigiladas por import-linter en el CI | `docs/arquitectura.md`, `backend/finanzas/` |
| **88 · Hexagonal en el resto del monolito** | Las mismas convenciones en hogares, usuarios, tickets, importaciones, informes, notificaciones, eventos y *backoffice*; *anti-corruption layer* entre apps; 22 contratos de import-linter | `backend/*/domain`, `backend/*/application`, `backend/pyproject.toml` |
| **89 · Hexagonal en el microservicio FastAPI** | El servicio de estadísticas con **la misma estructura** que las apps del monolito: interfaces ABC, un paquete por *use case* con DTOs de Pydantic, `database/` con modelos y repositorios de SQLAlchemy, `api/v1|v2/` con *routers* y *schemas*, `Depends` sobre `container.py` como *composition root*, API versionada y Alembic comprobado en los tests | `estadisticas/estadisticas/`, `docs/arquitectura.md` §12 |
| **90 · OAuth 2.1 y OpenID Connect** | Gastos como *authorization server* (django-oauth-toolkit): *authorization code* + PKCE, *refresh tokens* con rotación y detección de reutilización, *client credentials*, ID tokens RS256 con JWKS y *discovery*, y el RFC 9700 activado; login y consentimiento en páginas de Django; la API como *resource server* (scope **y** rol en el hogar); `gastos-cli`, un cliente nativo escrito a mano | `backend/oauth/`, `cli/gastos_cli.py`, `docs/arquitectura.md` §1 y §3 |
| **91 · Social login (Google, GitHub, Apple)** | Gastos como **cliente** OIDC (*Relying Party*) con Authlib y el patrón BFF: Django hace la ida y la vuelta (`state`, `nonce`, PKCE), canjea el *code* con su secreto y valida el ID token; los *tokens* del proveedor no llegan al navegador y la SPA recibe los mismos *tokens* que con la contraseña. Google (OIDC), GitHub (OAuth 2.0 + su API, solo emails verificados) y Apple (`form_post` y *client secret* JWT ES256). Identidades por (proveedor, `sub`), sin vincular nunca por email; «Métodos de acceso» para vincular, desvincular (nunca el último) y establecer contraseña | `backend/usuarios/infrastructure/providers/`, `backend/usuarios/application/empezar_login_social_use_case/` y `completar_login_social_use_case/`, `frontend/src/app/features/cuenta/pages/acceso/acceso.ts` |
| **92 · MFA y login moderno** | Verificación en dos pasos con TOTP (secreto cifrado con Fernet, un código una vez, ±30 s) y códigos de recuperación con hash; *passkeys* (WebAuthn con py_webauthn y la API nativa del navegador) como segundo factor y para entrar sin contraseña (también en el autorrelleno); un único `IniciarSesionUseCase` para las cuatro puertas (contraseña y proveedor, en la SPA y en el *authorization server*), con `amr`/`acr` en el ID token; *step-up* (RFC 9470) para las acciones sensibles; sesiones con nombre (dispositivo, red, último uso), «cerrar las demás», caducidad y detección de reutilización del *refresh token* (RFC 9700, sin guardar ningún *token* en la base de datos); aviso por email de un dispositivo nuevo y de los fallos del segundo factor; bloqueo progresivo del segundo factor con techo (NIST SP 800-63B-4) | `backend/usuarios/application/iniciar_sesion_use_case/` (y los demás *use cases* de sesiones, MFA y *passkeys*), `backend/usuarios/infrastructure/mfa/`, `frontend/src/app/features/cuenta/pages/seguridad/seguridad.ts`, `frontend/src/app/core/auth/reautenticacion.ts` |
| **93 · LLMs para developers** | La app `asistente` (Parte 7) con su núcleo hexagonal: el *port* `ILLM` (una petición con instrucciones, historial, *tools*, *structured output* y razonamiento; un turno del modelo con sus *tokens* y su coste) y su *adapter* `OpenAICompatibleLLM` con el SDK `openai` sobre la API Chat Completions de **Groq** (`openai/gpt-oss-120b`; cualquier proveedor compatible cambiando la URL, la clave y el modelo), reintentos con tenacity solo de lo transitorio (el 429 dice cuánto esperar), `LLMFake` con guion para los tests y **cassettes** (pytest-recording) de llamadas reales: los tests no necesitan red ni clave. `manage.py probar_llm` para ver *tokens*, latencia, coste, *temperature*, razonamiento y *structured output* | `backend/asistente/`, `backend/asistente/tests/management/commands/cassettes/` |
| **94 · El *agent loop*** | El bucle del agente escrito a mano (`application/agent/agente.py`), sin *frameworks*: el modelo pide *tools*, se ejecutan y sus resultados (o sus errores, para que se corrija) vuelven al historial hasta que contesta. Guardas: `MAX_ITERATIONS` con la última vuelta sin *tools*, tiempo por pregunta, cuota por *tool*, llamadas repetidas y resultados recortados. `LLMConReserva`: `gpt-oss-20b` si `gpt-oss-120b` no está disponible, con un *circuit breaker* por modelo (un 429 lo abre lo que diga `retry-after`). Las dos primeras *tools* (`resumen_mes`, `gasto_por_categoria`) sobre los *use cases* de consulta de finanzas con un `Actor` limitado a LECTOR, y `manage.py preguntar` | `backend/asistente/application/agent/`, `backend/asistente/application/tools/`, `backend/asistente/infrastructure/llm/llm_con_reserva.py` |
| **95 · Diseño de *tools*** | El catálogo del asistente: 11 *tools* de solo lectura, cada una con un nombre de verbo, una descripción que dice cuándo usarla (y cuándo no), argumentos pequeños validados con pydantic (fechas y meses relativos al hogar, nunca un `hogar_id`) y un resultado compacto pensado para el modelo: `buscar_movimientos` (totales de todos y los más recientes), `tendencia`, `top_comercios`, `estado_presupuestos`, `prevision_fin_de_mes`, `listar_categorias`, `detalle_ticket` (lo leído por la IA, marcado como no fiable), y dos con servicios públicos detrás de *ports*: `tipo_de_cambio` (Frankfurter, tipos del BCE) y `comparar_con_ipc` (Eurostat, el IPC armonizado de España por grupo ECOICOP). Los servicios externos con *timeout*, reintentos, caché y un error que el modelo puede explicar | `backend/asistente/application/tools/`, `backend/asistente/infrastructure/externos/`, `backend/asistente/domain/services/` |
| **96 · *Prompt* y *context engineering*** | El *system prompt* como código: plantilla con versión y huella, un test que impide cambiar el texto sin publicar versión y un *golden file*; la fecha con palabras y los meses sin año calculados en la zona del hogar (el modelo no calcula calendarios); qué va en el *prompt* y qué en las descripciones de las *tools*; presupuesto de contexto (de las preguntas anteriores viaja la conversación, no sus *tools*; si no cabe, fuera las más antiguas); la respuesta también en JSON validado (*structured output* en una llamada más, sin *tools*: Groq no deja combinarlos), con cifras y preguntas de seguimiento; idioma y estilo | `backend/asistente/application/prompts/`, `backend/asistente/application/agent/ventana.py`, `backend/asistente/application/agent/estructurar.py` |
| **97 · El servicio y el chat** | El asistente como chat: conversaciones de cada persona, con carpetas y título automático (el modelo pequeño, `gpt-oss-20b`); la respuesta en *streaming* por **Server-Sent Events** desde una vista de DRF que devuelve un generador asíncrono (latidos cada 15 s; si el navegador corta, el *use case* deja de pedir vueltas al modelo); preguntas de seguimiento; adjuntos (una foto o un PDF: el OCR del módulo 74, marcado como no fiable); las *tools* del canal del chat: `grafico` (vuelve a ejecutar la *tool* de datos en vez de copiar cifras, y se **fija en el dashboard**, que lo recalcula al mirarlo), `exportar` (CSV) y `proponer_movimiento`, que no cambia nada hasta que la persona **confirma** (*human-in-the-loop*: el `RegistrarMovimientoUseCase` de finanzas con el rol de quien confirma); `listar_cuentas` y `listar_miembros`; en Angular, la *feature* `asistente` (SSE con `HttpClient`: sin saltarse los interceptores) | `backend/asistente/application/responder_pregunta_use_case/`, `backend/asistente/infrastructure/api/v1/`, `frontend/src/app/features/asistente/` |
| **98 · Medir el asistente** | Cada pregunta en una traza con las convenciones **GenAI de OpenTelemetry**: `invoke_agent asistente` con un *span* `chat {modelo}` por llamada (modelo, *tokens* de entrada, salida, caché y razonamiento, `finish_reasons`, primer trozo, coste) y `execute_tool {tool}` por *tool*; las métricas `gen_ai.*` (duración, primer trozo, *tokens*) y el coste por modelo, sin el texto de nada y sin hogares en las etiquetas; un **libro de cuentas** (`asistente_consumo`: por pregunta y modelo, también si se cancela) con el coste guardado al apuntarlo; **cuotas por plan** (*tokens* al día por persona y dólares al mes por hogar, en el día del hogar): un 429 con `Retry-After` antes de abrir el *stream*, y lo que queda en el chat; el panel "Gastos · asistente" de Grafana y tres alertas (coste por hora, el principal falla, primer trozo lento); `manage.py coste_asistente` (por hogar y modelo) y `plan_asistente` | `backend/asistente/infrastructure/telemetria/`, `backend/asistente/application/cuotas/`, `infra/observabilidad/grafana/dashboards/asistente.json` |
| **99 · Contexto largo y memoria** | Lo que crece, a raya: dentro de una pregunta, los resultados de *tools* ya usados se **retiran** (un *placeholder* que dice cómo volver a pedirlos) cuando pasan de su presupuesto; entre preguntas, la **compactación**: lo antiguo de una conversación se **resume** con el modelo pequeño en una tarea de Celery (fuera de la respuesta), de forma incremental, conservando los dos últimos intercambios; la **memoria a largo plazo**: la *tool* `recordar` ("recuerda que…") guarda notas de la persona que viajan en todas sus conversaciones, y se ven y se borran en el chat. Recuerdos y resumen van en un mensaje fijo detrás del *system prompt* y las *tools*: el prefijo que Groq **cachea** no cambia entre vueltas (un test lo comprueba) | `backend/asistente/application/agent/aligerar.py`, `backend/asistente/application/compactar_conversacion_use_case/`, `backend/asistente/application/tools/recordar_tool.py` |
| **100 · RAG: la ayuda de la app** | El asistente contesta "¿cómo se hace…?" con la ayuda de Gastos: archivos `.md` versionados en `asistente/ayuda/`, troceados por secciones e indexados **en PostgreSQL** (pgvector con índice HNSW para los vectores, la búsqueda de texto en castellano con índice GIN para las palabras); índice incremental (huella por trozo) y reconstruible; embeddings locales detrás de `IEmbeddings` (fastembed + `paraphrase-multilingual-MiniLM-L12-v2`, en la imagen de Docker: Groq no tiene embeddings); búsqueda **híbrida** fusionada con RRF, la pregunta **reescrita** y los candidatos **reordenados** con el modelo pequeño, y el **fallback por texto** si el modelo de embeddings no está; la *tool* `buscar_ayuda` (en el chat) cita la sección; un conjunto de evaluación (34 preguntas) y `manage.py evaluar_ayuda` (recall@k y MRR de cada paso) | `backend/asistente/ayuda/`, `backend/asistente/application/ayuda/buscador_de_ayuda.py`, `backend/asistente/infrastructure/database/repositories/indice_de_ayuda_pg.py` |
| **100b · RAG sobre los documentos del hogar** | Cada hogar sube sus contratos, facturas y garantías (PDF con texto o **escaneado**, con el OCR de tickets; Word; HTML) y el asistente contesta con ellos **citando documento y página** (`[D12·p3]`, con el fragmento en el chat y las citas inventadas marcadas). El texto se extrae en un *worker* de Celery (cola `ocr`) con las **tablas fila a fila** y un motivo claro para los PDF rotos; se trocea por páginas sin partir tablas; y cada trozo lleva el **permiso** de su documento (hogar, de todos o privado, de quién): toda búsqueda exige un `Lector` de la sesión y filtra **en la misma consulta** que ordena, antes de que nada llegue al modelo (sin HNSW: búsqueda exacta por hogar, sin *post-filtering*), con tests de ataque por la API y en SQL. Índice **incremental** (huella por trozo y modelo) y `manage.py reindexar_documentos` | `backend/asistente/infrastructure/documentos/extractor_de_texto.py`, `backend/asistente/infrastructure/database/repositories/indice_de_documentos_pg.py`, `backend/asistente/application/tools/buscar_en_documentos_tool.py` |
| **101 · Tools o text-to-SQL** | La alternativa a un catálogo de *tools*: una sola, `consultar_sql`, en la que el modelo escribe el SQL (apagada por defecto: `ASISTENTE_TEXT_TO_SQL`). Lo que la hace segura está en PostgreSQL, no en el *prompt*: un **rol de solo lectura** con su propia conexión y `SELECT` solo en algunas columnas, **Row Level Security** por hogar (el hogar lo lee la política de una tabla que el rol no puede ni leer ni escribir, por el pid de su conexión: ni `set_config` lo cambia), vistas pensadas para el modelo, transacción de solo lectura, `statement_timeout` y un tope de filas; cada ataque, con su test contra PostgreSQL. En el chat, **"Ver los datos"**: la consulta y sus filas. `manage.py comparar_sql_y_tools`: las mismas preguntas por los dos caminos (aciertos, vueltas, *tokens*) | `backend/asistente/migrations/0005_consultas_sql.py`, `backend/asistente/infrastructure/sql/consultas_sql_postgres.py`, `backend/asistente/application/tools/consultar_sql_tool.py` |
| **102 · Seguridad del asistente** | El **OWASP Top 10 for LLM Applications 2026** aplicado al chat. Lo que no ha escrito la persona es de terceros: las *tools* que lo traen lo declaran (`lee_terceros`: tickets, conceptos de extractos, comercios, filas del SQL) y su resultado pasa por un clasificador de *prompt injection* (**Llama Prompt Guard 2** en Groq, detrás de `IDetectorDeInyeccion`): si lo parece, el modelo no lo lee y la persona ve un aviso; si el clasificador no está disponible, pasa (*fail open*), porque las demás barreras no dependen de él; si falla por el texto (un 4xx), se retira (*fail closed*). **Procedencia** (*taint tracking*) de la **conversación**: en una conversación que ya ha leído terceros (o con adjunto), las *tools* que guardan sin confirmación (`recordar`, `olvidar`) se niegan; los cambios siguen siendo propuestas que la persona confirma. Lo que escribe el modelo sale **sin imágenes, enlaces ni URLs** (exfiltración), saneado con un parser CommonMark. **Red team** con un modelo falso que obedece todo (`ataques.yaml`: cada ataque y la barrera que lo para) y `manage.py probar_detector` con textos etiquetados | `backend/asistente/application/security/`, `backend/asistente/infrastructure/llm/detector_prompt_guard.py`, `backend/asistente/tests/seguridad/` |
| **103 · Evals** | Medir si el asistente acierta: un **golden set** (7 preguntas, una por categoría, sobre la casa de los tests, con lo que cada respuesta tiene que cumplir), **graders deterministas** (que termine, las cifras como números en castellano, expresiones regulares y la **trayectoria**: qué *tools* llama y cuántas vueltas da), un **juez LLM** de otra familia (Qwen para gpt-oss) con rúbrica, referencia, el razonamiento antes de la nota y temperatura 0; el informe por caso, grader y categoría; una **puerta en el CI** (*cassettes* de Groq + `linea_base.yaml`: ningún caso que aprobaba puede dejar de aprobar), las evals **semanales en vivo** (`evals.yml`, sin *cassettes*) y la comparación de modelos con las mismas preguntas. Y la **señal de producción**: 👍/👎 en cada respuesta del chat (con un comentario opcional; PUT idempotente, una por persona y respuesta, con la versión del *prompt* que la escribió), la proporción de 👎 por versión en Grafana y `manage.py valoraciones`: la cola de 👎 con su trayectoria y el borrador de un caso del golden set (reescrito sobre la casa de los tests: ningún dato de una persona entra en el repositorio) | `backend/asistente/application/evals/`, `backend/asistente/tests/evals/`, `.github/workflows/evals.yml`, `backend/asistente/application/valorar_respuesta_use_case/`, `backend/asistente/management/commands/valoraciones.py` |
| **104 · MCP** | **Model Context Protocol** por los dos lados, con la especificación **2026-07-28** (*stateless*, sin `initialize`) y el SDK oficial `mcp` 2.3. **Servidor** en `/api/mcp` (Streamable HTTP, respuestas JSON): las *tools* de consulta del asistente, con el hogar como argumento comprobado, protegidas con el OAuth 2.1 del módulo 90 como *resource server*: Protected Resource Metadata (RFC 9728) y 401 con `resource_metadata`, tokens emitidos **para este recurso** (`resource`, RFC 8707, pedido al autorizar y comprobado exacto tras normalizarlo: ni los de la API valen aquí ni estos en la API; sin recurso concedido, `invalid_target`), *scope* `gastos:leer` (o uno que lo incluya; 403 `insufficient_scope` con el *scope* en el desafío) y en cada llamada **rol ∩ techo del *scope* ∩ LECTOR**; Host y Origin contra el *DNS rebinding*. **Cliente**: el agente usa las *tools* de otros servidores MCP con un pool (un cliente por servidor, en su propio bucle de asyncio), solo las **aprobadas con su huella** (`manage.py huellas_mcp`; una descripción cambiada se queda fuera), con *circuit breaker*, sus resultados como contenido de terceros (102), ninguna llamada remota en una conversación con terceros (sus argumentos salen de Gastos), el token de cada servidor, nunca el de la persona, y un **presupuesto de tokens** para todas las remotas juntas (`ASISTENTE_MCP_TOKENS_REMOTAS`: cada declaración viaja en cada llamada). El **contrato** del servidor fijado en `contrato_mcp.json` (como `schema.yml`): un test exige que esté al día y `manage.py contrato_mcp --escribir` se niega a publicar un cambio incompatible (quitar o renombrar una tool, un argumento nuevo obligatorio, otro tipo…): eso se hace con una tool nueva | `backend/asistente/infrastructure/api/mcp/`, `backend/asistente/infrastructure/mcp/`, `backend/oauth/infrastructure/api/authentication/token_de_recurso.py`, `backend/config/asgi.py` |
| **105 · Subagentes, Celery y memoria a largo plazo** | El **análisis del mes**: un **orquestador** sin *tools* de datos que reparte encargos a tres **especialistas** (gasto, presupuestos, comercios), cada uno un `Agente` completo con su *prompt* y solo sus *tools* (*agents as tools*: `SubagenteTool`, con `lee_terceros` para no lavar la procedencia del 102), en una **tarea de Celery** (`POST …/asistente/analisis/` → 202) con *time limits* y sin reintentos automáticos; el **progreso por el WebSocket** de la app (evento `asistente.analisis`, con un id de tarea que genera el navegador para escuchar antes de pedir); el informe queda como una conversación; lo gastado, en el libro de cuentas (canal `analisis`) y contra la cuota. **Memoria a largo plazo**: `buscar_en_conversaciones`, lo que la persona habló en otras conversaciones (solo las suyas, solo lo visible) | `backend/asistente/application/subagents/`, `backend/asistente/application/analizar_mes_use_case/`, `backend/asistente/infrastructure/tasks/analizar_mes_task.py`, `frontend/src/app/features/asistente/services/analisis-del-mes.ts` |
| **106 · (Opcional) Claude** | Otro proveedor detrás del mismo *port*: `AnthropicLLM` con el SDK oficial `anthropic` (la Messages API): `system` fuera de los mensajes, bloques `tool_use` / `tool_result` (los resultados de una vuelta en un mensaje del usuario), `stop_reason`, *structured outputs* con `output_config.format` (junto a las *tools*, en la misma llamada), `output_config.effort`, el **razonamiento firmado** que se devuelve tal cual en un turno con *tools* (`Mensaje.opaco`) y **prompt caching** explícito (`cache_control` en el *system prompt* y automático al final), con su uso (`cache_read_input_tokens`, `cache_creation_input_tokens`) y sus precios. El *container* elige el *adapter* por el nombre del modelo (`claude-…`), así que Claude y Groq se mezclan en la misma cadena de reserva; `x-api-key` fuera de los *cassettes*. Tests con el SDK de verdad y un transporte que contesta como la API documentada; el golden set del 103 con Haiku 5.5 y Sonnet 5.5, preparado para grabarse con clave | `backend/asistente/infrastructure/llm/anthropic_llm.py`, `backend/asistente/tests/llm_claude/`, `backend/asistente/tests/evals/test_evals_con_claude.py` |
| **107 · Producción y cierre** | Lo que hace falta para tenerlo encendido: el **interruptor** (`ASISTENTE_ACTIVO`) y la **degradación** cuando ningún modelo responde (los *circuit breakers* del 94): el chat y el análisis contestan 503 antes de gastar nada (con el interruptor, también el servidor MCP), `GET …/asistente/estado/` lo dice y la interfaz deja de ofrecer escribir; el resto de la app, igual. La **retención** (RGPD): las conversaciones que nadie toca en `ASISTENTE_RETENCION_DIAS` se borran cada noche con sus archivos (Celery Beat). Una **cola propia** para el asistente (`worker-asistente` en `compose.prod.yaml`). Y en el documento: el despliegue en la VM del 86 con el modelo de *embeddings* dentro de la imagen, límites y costes con números, observabilidad, privacidad, la lista de comprobación para salir a producción y la batería final de preguntas de entrevista | `backend/asistente/infrastructure/estado/`, `backend/asistente/application/purgar_conversaciones_use_case/`, `compose.prod.yaml` |

Estado comprobado al terminar el módulo 107: 1.825 tests de *backend* (4 se saltan: 1 sin Kafka, con Kafka los 24 de eventos pasan, el de Groq del 100b sin su *cassette* y 2 sin clave de Anthropic), 75 del servicio de estadísticas (sin cambios desde el 89), 94 de *frontend* (Vitest) y 34 de punta a punta (Playwright), todos en verde; `uv run lint-imports` sin violaciones (30 contratos).

## Estructura

```
backend/            Django 6.1 + DRF + Celery + Channels (módulos 71-79)
estadisticas/       microservicio FastAPI que consume los events de Kafka (módulos 85 y 89)
frontend/           Angular 22 (módulos 80-81), Playwright en e2e/ (módulo 82)
cli/                gastos-cli: un cliente OAuth 2.1 + OIDC de la API, en un solo archivo (módulo 90)
infra/              Caddyfile, csp.mjs, desplegar.sh, backup.sh (módulos 83 y 86); entornos/, secretos/, terraform/ (86)
compose.yaml        infraestructura de desarrollo: PostgreSQL, Redis, RabbitMQ, S3 (RustFS), Mailpit, un proveedor OIDC falso (91)
compose.prod.yaml   un entorno de la VM: producción o staging (módulos 83 y 86); compose.edge.yaml: Caddy (86)
docs/               runbook.md (operar producción, módulos 83 y 86), arquitectura.md (estructura hexagonal y convenciones, módulos 87-92)
docs/ejemplos/bff/  un Backend for Frontend pequeño y ejecutable, fuera de Gastos: el navegador sin tokens (módulo 124)
e2e-servicios/      el E2E entre servicios: gRPC, REST M2M y OBO, RabbitMQ y Kafka, con sus trazas (módulo 124)
.github/workflows/  ci.yml (tests, E2E, lint-imports); preview, staging y producción (módulo 86)
.devcontainer/      el entorno de desarrollo: Python, uv, Node, Pango, Tesseract y Playwright en un contenedor (módulo 00)
```

## Plan por fases (módulo 70)

| Fase | Módulo | Resultado |
|---|---|---|
| 1. Base | 71 | Proyecto, usuario, hogares y roles, infraestructura de desarrollo |
| 2. Dominio | 72 | Modelos, migraciones, datos por defecto, *seed* |
| 3. API | 73 | CRUD con permisos por hogar, filtros, paginación, exportación |
| 4. Tickets | 74 | Subida → OCR → IA → gasto, con revisión |
| 5. Extractos | 75 | Importación idempotente |
| 6. Tiempo real | 76 | Notificaciones y alertas de presupuesto |
| 7. Dashboard | 77 | Agregaciones y caché |
| 8. Informes | 78 | PDF mensual, email, tareas programadas |
| 9. *Backoffice* | 79 | API de soporte dentro de la app (sin Django admin) |
| 10. *Frontend* | 80, 81 | App Angular completa |
| 11. Calidad | 82 | Tests de todo el *stack* |
| 12. Producción | 83 | Despliegue gratuito con CI/CD (`docs/runbook.md` para operarlo) |

## El entorno de desarrollo (Dev Containers)

Todo se ejecuta **dentro de un contenedor**, con la misma base y los mismos paquetes de sistema que la imagen de
producción (`backend/Dockerfile`): Python 3.13, `uv`, Node 24, Pango (WeasyPrint), Tesseract en español (OCR) y el
navegador de Playwright. En tu Mac solo hacen falta **Docker Desktop** y **VS Code** con la extensión *Dev
Containers*. Nada de `brew install`: lo que funciona aquí funciona en el servidor.

1. Abre la carpeta del repo en VS Code y elige **Dev Containers: Reopen in Container**. La primera vez construye la
   imagen (`.devcontainer/Dockerfile`, unos minutos) e instala las dependencias (`uv sync` y `npm ci`).
2. Las terminales de VS Code ya son **dentro** del contenedor: los comandos de abajo y los de los módulos se escriben
   igual. PostgreSQL, Redis, RabbitMQ, S3, Mailpit y el OIDC falso arrancan con él (`compose.yaml` +
   `.devcontainer/compose.yaml`). `compose.yaml` no cambia: sus servicios publican sus puertos en tu Mac, como
   siempre, y dentro del contenedor `localhost:5432`, `:6379`… llegan a ellos (los reenvía `socat`). Los
   `docker compose …` (los de abajo y los de los módulos) se lanzan desde una terminal del Mac, en la raíz del repo.
3. Claude Code: la extensión se instala dentro; la primera vez, inicia sesión desde su panel.

Sin VS Code, lo mismo desde una terminal del Mac:

```bash
docker compose -f compose.yaml -f .devcontainer/compose.yaml up -d --build
docker compose -f compose.yaml -f .devcontainer/compose.yaml exec dev bash   # y dentro, lo de abajo
```

El `.venv`, `node_modules` y los `.pyc` del contenedor van en volúmenes, no en tu carpeta: no se mezclan con los de
macOS si algún día ejecutas algo fuera.

## Arrancar en local

Dentro del contenedor (desde la raíz del repo):

```bash
# 1. El bucket "gastos" en el S3 local (o créalo en la consola: http://localhost:9001/rustfs/console/, rustfs / rustfs12345)
(cd backend && uv run python -c "import boto3; boto3.client('s3', endpoint_url='http://localhost:9000', aws_access_key_id='rustfs', aws_secret_access_key='rustfs12345', region_name='us-east-1').create_bucket(Bucket='gastos')")

# 2. Backend
cd backend
cp .env.example .env              # pon tu IA_API_KEY de Gemini si quieres leer tickets con IA
uv run python manage.py generar_clave_jwt >> .env   # la clave que firma los JWT (módulo 85); la pública, para estadisticas/.env, sale en pantalla
uv run python manage.py migrate
uv run python manage.py seed      # demo@example.com / demo12345-demo, con datos de ejemplo
uv run uvicorn config.asgi:application --reload --host 0.0.0.0 --port 8000   # API en http://localhost:8000/api/docs/ (0.0.0.0: que se vea desde el Mac)

# 3. Procesos en segundo plano (cada uno en su terminal, desde backend/)
uv run celery -A config worker -l info -Q default,ocr,asistente
uv run celery -A config beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler
uv run python manage.py db_worker --queue-name "*"

# 4. Frontend
cd ../frontend
npx ng serve --host 0.0.0.0       # http://localhost:4200 (el proxy envía /api y /ws a Django)
```

Personal de soporte (el *backoffice* está dentro de la app, no hay Django admin): regístrate o usa el usuario demo y ejecuta `uv run python manage.py personal demo@example.com`.

## Depurar

Desde el contenedor, con el depurador de VS Code (**Run and Debug**, ⇧⌘D). Las configuraciones están en
`.vscode/launch.json`:

- **Django (uvicorn)**: el servidor con el depurador; se para en tus puntos de parada al usar la app. Para antes el
  uvicorn de la terminal: los dos quieren el puerto 8000. Va sin `--reload`: tras editar, ⇧⌘F5.
- **Django (shell)**: el `shell` de Django en la terminal de VS Code; lo que ejecutes ahí se para en tus puntos de parada.
- **Django (comando)**: cualquier comando de `manage.py` (`seed`, `migrate`…), que te pregunta al lanzarlo.
- **Celery (worker)**: el *worker*, con las tareas en el mismo proceso (`--pool solo`).

Los tests, en el panel **Testing** (el matraz): cada uno con su «Debug Test» (`.vscode/settings.json`). Angular corre en tu
navegador: se depura en sus DevTools (⌥⌘I → **Sources**, ⌘P para buscar el `.ts`).

## Tests

```bash
cd backend && uv run pytest -n 2 --cov                 # 1.825 tests (4 se saltan: Kafka y los de Groq y Claude sin cassette)
cd frontend && npx ng test --watch=false                # 94 tests
# punta a punta (módulo 82): una vez, crea la BD de E2E
PGPASSWORD=gastos createdb -h localhost -U gastos gastos_e2e   # el cliente de PostgreSQL ya está en el contenedor
cd backend && DJANGO_SETTINGS_MODULE=config.settings.e2e uv run python manage.py migrate
cd ../frontend && npx playwright test   # el navegador ya está en el contenedor; arranca también el proveedor OIDC falso (91)
```

## Arrancar las ampliaciones en local

**84 · OpenTelemetry y Grafana.** Apagado por defecto. Para verlo en local:

```bash
docker compose -f compose.yaml -f compose.observabilidad.yaml up -d   # en la terminal del Mac; Grafana en http://localhost:3000
# dentro del contenedor, en backend/.env: OTEL_ENABLED=true, OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318, OTEL_METRIC_EXPORT_INTERVAL=5000
OTEL_SERVICE_NAME=gastos-web uv run uvicorn config.asgi:application --reload --host 0.0.0.0 --port 8000
OTEL_SERVICE_NAME=gastos-worker uv run celery -A config worker -l info -Q ocr,default,asistente
```

En producción, el servicio `collector` de `compose.prod.yaml` envía a Grafana Cloud con las variables `GRAFANA_CLOUD_*` de `.env.example`.

**85 · Kafka y el servicio de estadísticas.**

```bash
docker compose -f compose.yaml -f compose.eventos.yaml up -d   # en la terminal del Mac; Kafka en localhost:9092, panel en http://localhost:8090
# y dentro del contenedor (módulo 121: Kafka con SASL_SSL; la CA y las contraseñas de desarrollo las crea el
# postCreateCommand en infra/local/): los usuarios SCRAM y las ACLs, y luego los topics como admin
uv run infra/kafka/aprovisionar.py aplicar --desde infra/local/kafka
cd backend
uv run python manage.py crear_topics
uv run python manage.py publicar_estado     # una vez: un event por cada movimiento que ya existía
uv run python manage.py publicar_eventos    # el relay del outbox (déjalo en su terminal)
cd ../estadisticas
uv run python -m estadisticas.consumidor    # en otra terminal
uv run uvicorn estadisticas.api:app --host 0.0.0.0 --port 8100 --reload
```

**122 · Comandos por RabbitMQ.** RabbitMQ arranca con `compose.yaml` y solo habla TLS (5671): las definiciones con un
usuario por servicio y la CA las crea el `postCreateCommand` (`infra/local/rabbitmq/`, `infra/local/ca/`). Con
`INFORMES_MAQUETADOR=cola`, el informe se encarga al maquetador por la cola (docs/arquitectura.md, §13):

```bash
cd backend && uv run python manage.py publicar_eventos               # el relay: eventos a Kafka y encargos a RabbitMQ
cd backend && uv run python manage.py escuchar_respuestas_maquetador # las respuestas del maquetador
cd maquetador && uv run python -m maquetador.cola                    # los encargos (sube los PDF al S3 de desarrollo)
# Panel: https://localhost:15671 con el usuario monitor (solo lectura; su contraseña en infra/local/rabbitmq/contrasenas.env)
```

**86 · Despliegue profesional.** El *frontend* en Vercel (una preview por *pull request*) y la API en AWS (eu-west-1): una EC2 que existe solo mientras practicas, con dos entornos (staging y producción) detrás de un único Caddy, Aurora PostgreSQL con IAM, la infraestructura en Terraform y los secretos en SOPS (fuente) y SSM (donde se leen):

```
frontend/vercel.json          rewrite de /api y /estadisticas a la API de cada entorno, cabeceras, CSP y caché
compose.prod.yaml             UN entorno (el .env dice cuál); compose.edge.yaml: Caddy, la puerta de los dos
infra/entornos/*.env          configuración en claro;  infra/secretos/*.env: secretos cifrados (SOPS + age)
infra/terraform/              EC2 bajo demanda, IAM, S3, SQS + Lambda, OIDC (AWS); Vercel; DNS (Hostinger); terraform test
infra/aws/                    crear el estado y Aurora, preparar sus bases de datos, secretos a SSM, desplegar por SSM
infra/local/vercel-local.mjs  un "Vercel" local para ensayar la topología entera en tu máquina
.github/workflows/            preview.yml (PR), staging.yml (main), produccion.yml (etiqueta v*, con aprobación)
```

Los pasos con tus cuentas (AWS, Vercel, Hostinger, GitHub) están en el módulo 86 del curso.

**87-89 · Arquitectura hexagonal.** No hay nada nuevo que arrancar: es el mismo comportamiento con otra organización del código. Las reglas están en `docs/arquitectura.md`, y el CI las comprueba:

```bash
cd backend && uv run lint-imports        # capas y apps del monolito
cd estadisticas && uv run lint-imports   # capas del microservicio
```

**90 · OAuth 2.1 y OpenID Connect.** Gastos es además un *authorization server*: otras aplicaciones (aquí, el CLI) piden acceso en nombre de un usuario. La SPA sigue con su login de siempre.

```bash
cd backend
uv run python manage.py generar_clave_oidc >> .env   # una vez: la clave que firma los ID tokens
uv run python manage.py migrate
uv run python manage.py crear_cliente_oauth "Gastos CLI" --tipo nativa --client-id gastos-cli \
    --scopes "openid email gastos:leer gastos:escribir" --redirect-uri http://127.0.0.1/callback
uv run uvicorn config.asgi:application --reload       # discovery: http://localhost:8000/api/oauth/.well-known/openid-configuration

# en otra terminal, desde la raíz del repositorio
uv run cli/gastos_cli.py login     # abre el navegador: entra (demo@example.com) y pulsa «Permitir»
uv run cli/gastos_cli.py hogares
uv run cli/gastos_cli.py gasto 1 --cuenta 1 --importe -3.20 --concepto Café
uv run cli/gastos_cli.py logout    # revoca el refresh token en el servidor
```

Ejercicios: «Aplicaciones conectadas» en el menú de la cuenta (retirar el acceso a una aplicación), la rotación de la clave de los ID tokens (`docs/runbook.md`) y el *device flow* para una máquina sin navegador:

```bash
uv run python manage.py crear_cliente_oauth "Gastos CLI (dispositivo)" --tipo dispositivo \
    --client-id gastos-cli-dispositivo --scopes "gastos:leer gastos:escribir"
uv run cli/gastos_cli.py login --dispositivo   # te da un código para http://localhost:8000/api/oauth/device/
```

En producción, el emisor es `https://gastos.tudominio.com/api/oauth` (`OAUTH_ISSUER` en `infra/entornos/`, la clave en `infra/secretos/`) y el CLI se apunta allí con `GASTOS_EMISOR`.

**91 · Social login (Google, GitHub, Apple).** Gastos es además **cliente** de otros proveedores: «Continuar con Google» en el login y «Métodos de acceso» en el menú de la cuenta. En local, un proveedor OpenID Connect falso (`compose.yaml`: `oidc`) hace de Google (y de Apple en los E2E): su pantalla de login acepta cualquier usuario y los *claims* que escribas.

```bash
docker compose up -d oidc                            # http://localhost:8089/google/.well-known/openid-configuration
# en backend/.env (están comentadas en .env.example):
#   GOOGLE_CLIENT_ID=gastos-local  GOOGLE_CLIENT_SECRET=gastos-local  GOOGLE_EMISOR=http://localhost:8089/google
cd backend && uv run python manage.py migrate && uv run uvicorn config.asgi:application --reload
cd ../frontend && npx ng serve                       # http://localhost:4200/login → «Continuar con Google»
# en la pantalla del proveedor falso: un usuario cualquiera y, en claims, p. ej.
#   {"email": "ana@gmail.com", "email_verified": true, "given_name": "Ana"}
```

La vuelta es siempre `{FRONTEND_URL}/api/v1/auth/social/<proveedor>/vuelta/` (en local, a través del *proxy* de `ng serve`). GitHub admite `http://localhost:4200/…` como vuelta: crea una OAuth App (o una GitHub App) y pon `GITHUB_CLIENT_ID` y `GITHUB_CLIENT_SECRET`. Apple solo acepta vueltas `https` con dominio: se prueba en staging. Los pasos con tus cuentas de Google, GitHub y Apple están en el módulo 91 del curso; en producción, los `client_id` van en `infra/entornos/` y los secretos (y la clave `.p8` de Apple) en `infra/secretos/`. Las *previews* de Vercel no ofrecen el login social: su URL no está registrada en ningún proveedor.

Ejercicios: Microsoft Entra ID como cuarto proveedor (`MICROSOFT_CLIENT_ID` y `MICROSOFT_CLIENT_SECRET`; vuelta `…/social/microsoft/vuelta/`), un aviso por email al vincular un proveedor (en local llega a Mailpit, http://localhost:8025) y «Continuar con Google» también en el login del *authorization server* del módulo 90, para que una cuenta sin contraseña pueda autorizar el CLI (`uv run cli/gastos_cli.py login` y, en la pantalla de Gastos, «Continuar con Google»).

**92 · MFA, passkeys, step-up y sesiones.** En «Mi cuenta → Seguridad», la verificación en dos pasos (escanea el QR con cualquier app TOTP: Google Authenticator, 1Password, Aegis…) y las *passkeys*; en «Mi cuenta → Sesiones», dónde está abierta la cuenta. En local hace falta la clave que cifra los secretos TOTP (en `.env.example` hay una de desarrollo):

```bash
cd backend
grep -q MFA_CLAVES .env || uv run python manage.py generar_clave_mfa >> .env   # si tu .env es de antes del 92
uv run python manage.py migrate && uv run uvicorn config.asgi:application --reload
cd ../frontend && npx ng serve                       # http://localhost:4200 → Mi cuenta → Seguridad
```

Las *passkeys* funcionan en `http://localhost` (el navegador lo trata como un origen seguro) y quedan atadas a `localhost`: las de staging y producción son de su dominio (el `rp_id` es el host de `FRONTEND_URL`) y en las *previews* de Vercel no se ofrecen. Sin móvil a mano, Chrome tiene un autenticador virtual en DevTools (*More tools → WebAuthn*). Las acciones sensibles (cambiar la contraseña, activar el MFA, añadir una *passkey*, borrar un hogar…) piden confirmar quién eres si entraste hace más de 5 minutos (`REAUTENTICACION_SEGUNDOS`). Los avisos («nuevo inicio de sesión», «has activado…») llegan a Mailpit (http://localhost:8025). En producción, `MFA_CLAVES` va en `infra/secretos/` (rotarla: `docs/runbook.md`); al desplegar, los *refresh tokens* anteriores al 92 no llevan sesión y se vuelve a entrar una vez.

Ejercicios: el *backoffice* exige al personal una sesión de dos factores (`manage.py personal` y, después, activar el MFA en «Seguridad»; una sesión abierta antes se sube de nivel confirmando con la app), códigos de recuperación nuevos desde «Seguridad» y el *step-up* de una cuenta sin contraseña con su proveedor (`max_age=0` y `auth_time` del ID token; con el proveedor falso de `compose.yaml`, escribe `"auth_time"` en los *claims*). En los E2E, `soporte@example.com` tiene el MFA activo con el secreto `JBSWY3DPEHPK3PXP` (`manage.py mfa_e2e`, solo con los ajustes de E2E).

**93 · El LLM del asistente.** Hace falta una clave de Groq (gratis, en https://console.groq.com/keys) en `backend/.env`; los tests no la necesitan: reproducen llamadas reales grabadas (cassettes).

```bash
cd backend
echo "GROQ_API_KEY=gsk_…" >> .env
uv run python manage.py probar_llm "Explica qué es un presupuesto doméstico en una frase"
uv run python manage.py probar_llm "ayer pagué 23,40 en el Mercadona con la tarjeta" --estructurado
uv run python manage.py probar_llm "¿Qué variación hay entre 1.240 € y 1.116 €?" --esfuerzo alto --ver-razonamiento
# volver a grabar un cassette (con la clave en el entorno): uv run pytest asistente -k groq --record-mode=rewrite
```

Otro proveedor compatible con Chat Completions: `ASISTENTE_BASE_URL` y `ASISTENTE_MODELO`, y su clave en `GROQ_API_KEY` (el nombre es el del proveedor por defecto; con Ollama en local, `http://localhost:11434/v1` y la clave `ollama`).

Ejercicios: el *structured output* validado con un modelo de pydantic que además genera el JSON Schema que se pide (`--estructurado`: un importe de 0 €, una fecha del futuro o una cuenta que no existe se rechazan), la misma extracción con tres modelos (`--modelo openai/gpt-oss-20b`, `--modelo qwen/qwen3.8-27b`) y el coste mensual del asistente.

**94 · El agente.** Con la clave de Groq en `.env` y los datos de ejemplo (`manage.py seed`):

```bash
cd backend
uv run python manage.py preguntar "¿Cuánto gastamos en septiembre y en qué categoría se fue más dinero?" --email demo@example.com --hogar 1
uv run python manage.py preguntar "¿En qué categoría gastamos más en septiembre que en agosto?" --email demo@example.com --hogar 1 --resultados
```

Cada vuelta del agente sale en la terminal (el modelo, las *tools* que pide, lo que devuelven) y al final las vueltas, los *tokens* y el coste. La reserva y los límites, en `.env`: `ASISTENTE_MODELOS_RESERVA` (por defecto `openai/gpt-oss-20b`) y `ASISTENTE_SEGUNDOS_POR_PREGUNTA` (60).

Ejercicios: un presupuesto de *tokens* por pregunta (`ASISTENTE_TOKENS_POR_PREGUNTA`, 10.000: pasado, la siguiente vuelta es la última), *tool calls* en paralelo con un modelo que las pide (`--modelo qwen/qwen3.8-27b`) y por qué se ejecutan en serie, y una línea de *log* por pregunta (`asistente.application.agent.agente`: vueltas, *tools*, modelos y *tokens*, sin la pregunta ni la respuesta).

**95 · Las *tools*.** Las 11 del catálogo, con dos servicios públicos sin clave: Frankfurter (tipos de cambio del BCE) y la API de Eurostat (IPC armonizado de España por grupo de gasto). Los tests no salen a la red: reproducen cassettes.

```bash
cd backend
uv run python manage.py preguntar "¿Cuánto llevamos gastado en Mercadona desde agosto?" --email demo@example.com --hogar 1 --resultados
uv run python manage.py preguntar "En Londres pagué 120 libras el 12 de septiembre. ¿Cuánto fue en euros?" --email demo@example.com --hogar 1
uv run python manage.py preguntar "¿Nos ha subido la luz más que el IPC?" --email demo@example.com --hogar 1 --resultados
```

Las URL, en `.env`: `ASISTENTE_FRANKFURTER_URL` y `ASISTENTE_EUROSTAT_URL`.

Ejercicios: `dias_festivos` con Nager.Date (otro servicio externo detrás de su *port*, `ASISTENTE_NAGER_URL`), `comparar_meses` (dos meses por categoría en una sola llamada: una vuelta menos) y un test con el presupuesto de tamaño de todo el catálogo, que viaja en cada llamada.

**96 · El *prompt*.** El *system prompt* está en `backend/asistente/application/prompts/sistema.py`; el de un día concreto, en `asistente/tests/application/prompts/sistema.txt`. Para cambiarlo: sube la versión, registra su huella en `versiones.py`, regenera la referencia (`REGENERAR=1 uv run pytest asistente/tests/application/prompts`) y vuelve a grabar los *cassettes*.

```bash
cd backend
uv run python manage.py preguntar "¿Cuánto gastamos en septiembre y en qué se fue más?" --email demo@example.com --hogar 1 --estructurada
```

Ejercicios: calibrar la estimación de *tokens* con lo que contó Groq en los *cassettes* (nunca por debajo), `manage.py ver_prompt --email … --hogar … [--ahora 2027-01-15T12:00+00:00]` para ver el *prompt* de cualquier día sin llamar al modelo, y descartar de la respuesta estructurada las cifras que no están en el texto.

**97 · El chat.** En la app, «Asistente» en el menú del hogar (`/hogares/1/asistente`). Hace falta la clave de Groq en `backend/.env` y servir el *backend* con ASGI (uvicorn, en desarrollo y en producción): con WSGI, la respuesta llegaría de golpe al final. El modelo pequeño (títulos) se cambia con `ASISTENTE_MODELO_AUXILIAR`. Los E2E usan un LLM falso del propio *backend* de pruebas (`config/urls_e2e.py`), que también contesta en *streaming*.

```bash
# la pregunta en streaming, con curl (-N: sin búfer); el access token, del login de la API
curl -N -X POST localhost:8000/api/v1/hogares/1/asistente/conversaciones/1/preguntar/ \
  -H "Authorization: Bearer $ACCESS" -H 'Content-Type: application/json' -d '{"texto": "¿Cuánto llevamos este mes?"}'
```

Ejercicios: renombrar una carpeta (`PATCH …/asistente/carpetas/{id}/`), buscar en las conversaciones (`?q=`, en el título y en los mensajes, sin tildes ni mayúsculas) y descargar una conversación en Markdown (`GET …/conversaciones/{id}/markdown/`, en el menú de cada conversación).

**98 · Medir.** Con el panel de Grafana del módulo 84 en marcha (`compose.observabilidad.yaml` y `OTEL_ENABLED=true`), el panel "Gastos · asistente" se llena al preguntar en el chat; en Tempo, busca `{ span.gen_ai.operation.name = "invoke_agent" }`. Lo que ha costado cada hogar sale de la base de datos, no de las métricas:

```bash
cd backend
uv run python manage.py coste_asistente --mes 2026-10   # por hogar y modelo
uv run python manage.py plan_asistente --hogar 1 plus   # más cuota (ASISTENTE_PLANES)
```

Ejercicios: `coste_asistente --por-canal` (lo que se ve, el chat, y lo que no, los títulos), los hogares que ya han gastado la cuota del mes como métrica (`gastos.asistente.hogares_sin_cuota`, con su alerta) y las versiones del *prompt* comparadas con datos (vueltas y *tokens* por pregunta, por `gen_ai.prompt.version`, en dos paneles nuevos).

**99 · Contexto largo.** La compactación corre en Celery (`asistente.tasks.compactar_conversacion`, en la cola `asistente` desde el módulo 107) y usa el modelo auxiliar; el umbral, en `ASISTENTE_TOKENS_PARA_RESUMIR`. Para probarla en local sin esperar, baja el umbral (`ASISTENTE_TOKENS_PARA_RESUMIR=200`) y haz tres preguntas en una conversación: en el *admin*, la conversación tiene ya su `resumen`. Los recuerdos de cada persona se ven en el chat, en "Lo que recuerda el asistente".

Ejercicios: la *tool* `olvidar` ("olvida lo de ING": borra uno solo, y si hay dudas pregunta), `manage.py ver_contexto --email … --hogar … --conversacion …` (lo que viajaría detrás del *system prompt*: recuerdos, resumen e historial, con sus *tokens*) y la caché de Groq medida en los *cassettes* (lo cacheado nunca pasa de lo ya enviado; con `-s`, la tabla llamada a llamada).

**100 · La ayuda (RAG).** PostgreSQL necesita la extensión pgvector: el `compose.yaml` usa ya `pgvector/pgvector:pg17` (si tu volumen es de `postgres:17`, vale tal cual: es la misma imagen con la extensión). Tras `migrate`, el índice (en producción lo hace el servicio `migrate`):

```bash
cd backend
uv run python manage.py indexar_ayuda          # la primera vez descarga el modelo de embeddings (≈ 240 MB)
uv run python manage.py evaluar_ayuda          # recall@k y MRR de cada paso (--sin-llm: sin gastar tokens)
```

Ejercicios: lo que gasta `buscar_ayuda` con el modelo pequeño, en el libro de cuentas (canal `ayuda`); las secciones de la ayuda que ha usado cada respuesta, debajo de ella en el chat ("Según la ayuda: …"); y las preguntas que la ayuda no contesta (`tests/rag/preguntas_sin_respuesta.yaml`): la reordenación no devuelve nada y el asistente lo dice, en lugar de citar algo que "se parece".

**100b · Los documentos del hogar.** En el chat, "Documentos del hogar": sube un PDF, un Word o una página HTML (con "Solo para mí", privado). El texto se extrae en el *worker* de la cola `ocr` (el de los tickets, con Tesseract); sin *worker*, la subida queda "leyéndolo". Para volver a indexarlos (otro troceado, otro modelo):

```bash
cd backend
uv run python manage.py reindexar_documentos              # incremental: solo lo que cambia
uv run python manage.py reindexar_documentos --reconstruir  # todo de cero
```

Ejercicios: buscar por tipo de documento ("la **garantía** de la lavadora", sin la factura), un tope de documentos por hogar (`ASISTENTE_MAX_DOCUMENTOS`, 100) y `reindexar_documentos --en-la-cola` (una tarea por documento para los *workers*).

**101 · Text-to-SQL.** Apagado por defecto. Para probarlo, en `backend/.env`: `ASISTENTE_TEXT_TO_SQL=true` y `ASISTENTE_SQL_PASSWORD=…` (la que quieras: es la del rol del asistente). Después:

```bash
cd backend
uv run python manage.py preparar_rol_sql      # LOGIN y contraseña para gastos_asistente_sql (la migración lo crea sin ellos)
uv run python manage.py comparar_sql_y_tools --email demo@example.com --hogar 1
```

Ejercicios: el SQL leído como un árbol con `sqlglot` antes de mandarlo (una lista blanca de vistas y funciones: ni `public.*`, ni `pg_sleep`, `set_config` o `dblink`, ni escrituras escondidas en un `WITH`), el coste que estima el planificador (`EXPLAIN`, sin ejecutar) como límite (`ASISTENTE_SQL_COSTE_MAXIMO`) y una línea de log y una métrica por consulta (`gastos.asistente.consultas_sql{resultado}`: ok, rechazada, timeout o error; en el log, la huella del SQL, nunca el texto).
