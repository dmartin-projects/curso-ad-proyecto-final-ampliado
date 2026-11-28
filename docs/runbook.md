# Runbook de Gastos (producción y staging)

AWS, eu-west-1 (módulo 86). La EC2 existe solo mientras se usa (`encendida` en Terraform); los datos están en
Aurora y S3. Se entra **sin SSH**, con Session Manager (`terraform output consola`):

```bash
aws ssm start-session --region eu-west-1 --target i-0…    # y dentro: sudo -iu ubuntu
```

En la máquina, `/opt/gastos` con un directorio por entorno:

```
/opt/gastos/produccion   compose.prod.yaml, infra/, .env (lo genera el despliegue), VERSION, .version-actual
/opt/gastos/staging      lo mismo, con su .env: otro proyecto de Compose (gastos-staging), otra BD en Aurora
/opt/gastos/edge         Caddy: la única puerta (80/443) para api.gastos.… y api.staging.gastos.…
```

Todo se hace desde el directorio del entorno. Su `.env` dice qué archivo y qué proyecto de Compose usar:

```bash
cd /opt/gastos/produccion     # o /opt/gastos/staging
alias dc='docker compose'     # COMPOSE_FILE, COMPOSE_PROJECT_NAME y VERSION, del .env
```

El `.env` del servidor **no se edita a mano**: lo regenera cada despliegue (`infra/aws/desplegar-desde-ssm.sh`) a partir de `infra/entornos/<entorno>.env` (en claro) y los secretos de SSM `/gastos/<entorno>/` (que salen de `infra/secretos/<entorno>.env`, cifrado con SOPS, con `infra/aws/subir-secretos.sh`). Un cambio a mano se pierde en el siguiente despliegue.

**Encender y apagar** (desde tu ordenador, en `infra/terraform`): `terraform apply -var encendida=true` crea la máquina y levanta sola la última versión desplegada de cada entorno; `-var encendida=false` la destruye (Aurora se pausa sola a los 5 minutos sin conexiones). La IP y el DNS no cambian.

## Ver el estado

```bash
dc ps                                   # todo "Up"; web, worker y worker-ocr "(healthy)"
curl -fsS https://api.gastos.tudominio.com/health/ready/   # 200 = BD y Redis bien
dc logs --since 15m web | grep '"levelname": "ERROR"'
docker stats --no-stream && df -h /
```

## Desplegar una versión

Lo normal (módulo 86): cada *merge* a `main` que pasa el CI va solo a **staging** (`staging.yml`). Para **producción**, una etiqueta en un commit que ya está en staging: `git tag v1.4.0 && git push --tags`; `produccion.yml` espera tu aprobación en GitHub (*environment* `produccion`) y despliega las mismas imágenes (y la misma imagen de la Lambda). Los dos lo hacen con `infra/aws/desplegar-por-ssm.sh`: paquete a S3 y SSM Run Command en la máquina. Con la máquina apagada, la versión queda como la que se levantará al encenderla. A mano, en la máquina (con el `.env` ya generado):

```bash
cd /opt/gastos/produccion && VERSION=v1.4.0 ./infra/desplegar.sh
```

El script registra el entorno en Caddy, descarga las imágenes, ejecuta las migraciones con el código nuevo, levanta los servicios y comprueba `https://<API_HOST>/health/ready/` a través de Caddy durante 60 s. Si no responde, **vuelve solo** a la versión anterior (`.version-actual`) y termina con error.

## Volver atrás

```bash
cat .version-actual                    # la que está desplegada
VERSION=v1.3.2 ./infra/desplegar.sh    # cualquier versión anterior publicada en GHCR
```

Las migraciones **no** se deshacen: el código anterior debe tolerar el esquema nuevo (migraciones compatibles hacia atrás, módulo 10). Si una migración no lo era, restaura la copia de antes del despliegue (siguiente apartado) con la web parada.

## Restaurar una copia de la base de datos

Aurora guarda **copias continuas de 7 días** (`infra/aws/crear-aurora.sh`): se puede volver a cualquier segundo de esa semana (*point-in-time recovery*). La restauración crea un clúster **nuevo**; el roto se queda como estaba (por si hay que mirar qué pasó).

```bash
aws rds restore-db-cluster-to-point-in-time --region eu-west-1 --source-db-cluster-identifier gastos \
  --db-cluster-identifier gastos-restaurado --restore-to-time 2026-10-18T03:15:00Z
# (o --use-latest-restorable-time en vez de --restore-to-time: lo más reciente que haya)
# Free Plan: el restaurado cuenta para el límite de 2 clústeres por cuenta. Pruébalo en el ensayo trimestral
```

Luego, en `infra/entornos/<entorno>.env`, `DB_HOST` y `DATABASE_URL` al endpoint nuevo; `aurora_cluster = "gastos-restaurado"` en `terraform.tfvars` y `terraform apply` (los permisos `rds-db:connect` van por el *resource id* del clúster, que es otro); y desplegar. Cuando todo funciona, se borra el viejo.

**Kafka y el servicio de estadísticas van por delante de la copia** (módulo 85): la secuencia del *outbox* vuelve a su valor de entonces, así que los cambios nuevos nacerían con versiones **más bajas** que las que ya tiene el *consumer* (y las ignoraría), y los movimientos creados después de la copia seguirían en sus totales. Se rehacen desde lo restaurado, como en *staging* (`infra/staging-desde-produccion.sh`):

```bash
APP="web worker worker-ocr worker-asistente beat tasks-worker relay estadisticas-api estadisticas-consumidor"
K="docker compose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9094 --command-config /opt/kafka/config/tls/operador.properties"  # (un alias no vale dentro de una variable; módulo 121: por BROKER, con el certificado del broker)
for topic in gastos.movimientos gastos.membresias; do $K --delete --if-exists --topic "$topic"; done
until ! $K --list | grep -qx 'gastos.movimientos\|gastos.membresias'; do sleep 1; done   # el borrado es asíncrono
dc run --rm kafka-admin
dc run --rm estadisticas-api python -m estadisticas.reconstruir --si
dc up -d --no-deps $APP
dc exec -T web python manage.py publicar_estado      # un evento por cada movimiento y membresía que hay ahora
```

Los roles de PostgreSQL (los de la app, el del *text-to-SQL*, el de estadísticas) **viajan con el clúster** en una restauración de Aurora: no hace falta `rehacer_rol_sql`. Sí en un PostgreSQL vacío (con `pg_dump`/`pg_restore`, como en `staging-desde-produccion.sh`): antes del `pg_restore`, `dc run --rm --no-deps migrate python manage.py rehacer_rol_sql`.

Ensayo (una vez al trimestre, fuera de producción): restaurar a un punto de ayer en un clúster aparte y comparar recuentos (`select count(*) from finanzas_movimiento`) con producción.

## Rotar `DJANGO_SECRET_KEY`

Si se ha filtrado o toca rotarla. Sin cortes para los usuarios:

1. Generar la nueva: `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`.
2. En tu máquina, `sops edit infra/secretos/produccion.env`: la nueva en `DJANGO_SECRET_KEY` y la **vieja** en `DJANGO_SECRET_KEY_FALLBACKS`. Commit y PR.
3. Desplegar (nueva versión, o volver a lanzar el job de producción): el `.env` se regenera y `desplegar.sh` recrea los contenedores con el entorno nuevo.
4. Pasados unos días (lo que duran los enlaces de recuperación y las sesiones), vaciar `DJANGO_SECRET_KEY_FALLBACKS` y repetir los pasos 2 y 3.

Con la vieja en *fallbacks*, lo firmado antes (enlaces de recuperación de contraseña, valores firmados) sigue valiendo; sin ella, deja de valer (comprobado). **Si la clave se filtró**, sáltate el periodo de gracia: vacía *fallbacks* desde el principio.

Los JWT de la SPA se firman con `JWT_PRIVATE_KEY` (RS256, módulo 85), no con `SECRET_KEY`: rotar esta no cierra las sesiones de la app. Para cerrarlas todas (filtración de `JWT_PRIVATE_KEY`), genera otra (`manage.py generar_clave_jwt`) y despliega: todos los usuarios tendrán que volver a entrar. El servicio de estadísticas no necesita nada: ve un `kid` nuevo y vuelve a pedir el JWKS (módulo 90).

## Rotar la clave de los ID tokens (módulo 90, ejercicio 2)

Los ID tokens del *authorization server* van firmados con `OIDC_RSA_PRIVATE_KEY`; las aplicaciones los verifican con la clave pública del JWKS (`/api/oauth/.well-known/jwks.json`), que eligen por el `kid` de la cabecera y guardan en caché hasta una hora (`Cache-Control: max-age=3600`). Para cambiarla sin que ningún cliente rechace un token bueno, en tres despliegues:

1. **Publicar la nueva sin usarla.** `uv run python manage.py generar_clave_oidc` (en tu máquina) y `sops edit infra/secretos/produccion.env`: la nueva en `OIDC_RSA_PRIVATE_KEYS_INACTIVE`. Desplegar. El JWKS tiene dos claves; se sigue firmando con la vieja.
2. **Firmar con la nueva**, pasada al menos una hora (que todas las cachés del JWKS la tengan): la nueva en `OIDC_RSA_PRIVATE_KEY` y la vieja en `OIDC_RSA_PRIVATE_KEYS_INACTIVE`. Desplegar. Los ID tokens ya emitidos (con el `kid` viejo) siguen verificándose.
3. **Retirar la vieja**, pasado lo que dura un ID token (10 minutos): `OIDC_RSA_PRIVATE_KEYS_INACTIVE` vacío. Desplegar.

Los access y refresh tokens no cambian: son opacos (no van firmados). **Si la clave se filtró**, ve directo al paso 3 con una clave nueva. Eso no anula la vieja al instante en todas partes: un cliente que guarda el JWKS en caché deja de aceptarla cuando vuelve a pedirlo (al ver un token con el `kid` nuevo o al caducar su caché). Hasta entonces, como mucho una hora (`max-age=3600`), aceptaría un ID token firmado con la clave filtrada; si no puedes asumirlo, reinicia tus propios clientes y avisa a los de terceros. `gastos-cli` no guarda el JWKS: lo pide en cada `login`.

## Rotar la clave de gastos-backend (módulo 119, ejercicio 2)

Django llama al maquetador y a estadísticas como el cliente `gastos-backend`, con `private_key_jwt`: firma sus aserciones con `GASTOS_BACKEND_CLAVE_OAUTH` (la privada, en SSM) y el *authorization server* guarda solo las públicas, varias a la vez (cada una con su `kid`). Para cambiarla sin que ninguna petición de token falle, en tres pasos:

1. **Publicar la nueva.** `uv run python manage.py generar_clave_de_servicio --jwks nueva.jwks.json` (en tu máquina: la línea `GASTOS_BACKEND_CLAVE_OAUTH=…` que escribe, aparte) y, en el entorno, `docker compose exec web python manage.py claves_de_cliente gastos-backend --anadir nueva.jwks.json`. El servidor acepta las dos; Django sigue firmando con la vieja.
2. **Firmar con la nueva.** `sops edit infra/secretos/produccion.env` (la nueva en `GASTOS_BACKEND_CLAVE_OAUTH`), `infra/aws/subir-secretos.sh produccion` y desplegar. Mientras los procesos se reinician, unos firman con la vieja y otros con la nueva: las dos valen.
3. **Retirar la vieja**, cuando ya no quede ningún proceso con ella: `manage.py claves_de_cliente gastos-backend --retirar=<kid viejo>` (sin argumentos, lista los `kid`; el de cada clave, en la cabecera de sus aserciones). Con `=`: un `kid` puede empezar por `-`, y argparse lo tomaría por otra opción. No deja retirar la última.

Los tokens ya emitidos no cambian: los firma el servidor (con la clave de OIDC), no el cliente. **Si la privada se filtró**, añade la nueva y retira la vieja en el acto (paso 3 justo después del 1, y despliega): mientras, quien la tenga podría pedir tokens de servicio (de 5 minutos).

## La vista previa en nombre de la persona: token exchange (módulo 123)

La vista previa del informe pide la sección de estadísticas **en nombre de la persona que la mira**: Django cambia su token (el JWT de la SPA; el `gst_at_` de una aplicación, con el ejercicio 3: sin él, la vista previa no acepta tokens de aplicación) por uno para estadísticas (RFC 8693). El *authorization server* solo lo hace para los clientes con política, y `gastos-backend` se registró en el 119 sin ella (denegado por defecto). Una vez por entorno, después de desplegar:

```bash
docker compose exec web python manage.py intercambios_de_cliente gastos-backend \
  --poner https://estadisticas.gastos.internal=gastos:leer
```

Sin ese paso, la vista previa sale igual, sin la sección y con la nota («no estaban disponibles»), y la auditoría lo dice: `docker compose exec web python manage.py shell -c "from oauth.models import IntercambioDeToken as I; print(list(I.objects.order_by('-id').values('creado', 'actor', 'usuario_id', 'resultado', 'motivo')[:20]))"` (resultado `unauthorized_client`). En los logs de `web`, cada decisión sale en `oauth.auditoria` (`token-exchange gastos-backend por usuario=7 → …: concedido`), y en los de `estadisticas-interno`, cada lectura con la cadena de `act`. Para cortarlo (un fallo en la vista previa, un incidente): `--quitar https://estadisticas.gastos.internal`; el informe del día 1 no cambia (sigue con *client credentials*).

**Nunca** un token de persona en una cola (Celery, RabbitMQ, Kafka): caducaría antes de procesarse y quedaría guardado en el *broker*. Lo que se encola lleva la identidad como datos (el hogar, quién lo pidió), y el trabajo se hace en nombre del servicio.

## Los certificados de mTLS (módulo 120)

Cada servicio tiene su certificado de la CA interna del entorno (`gastos-backend`, `maquetador`, `estadisticas-interno`), de 90 días. La clave de la CA está cifrada con SOPS en `infra/secretos/ca-<entorno>.key` (solo con tu clave de age) y su certificado, público, en `infra/ca/<entorno>.crt`. La EC2 nunca tiene la clave de la CA.

**La primera vez**, en este orden (primero *staging*, después producción; las órdenes, para producción). Los pasos 1 a 4, en tu Mac:

1. **La CA del entorno**: `uv run infra/ca/crear.py ca --nombre "Gastos CA interna (produccion)" --salida /tmp/ca-produccion`; después, `cp /tmp/ca-produccion/ca.crt infra/ca/produccion.crt` y `sops encrypt --filename-override infra/secretos/ca-produccion.key --input-type binary --output-type binary /tmp/ca-produccion/ca.key > infra/secretos/ca-produccion.key` (el override, para que se aplique la regla de `.sops.yaml` de ese nombre), y `rm -rf /tmp/ca-produccion`. Commitea los dos.
2. **`infra/aws/subir-secretos.sh produccion`**: los secretos, a `/gastos/produccion/<servicio>/` («Secretos por servicio», abajo). Si el entorno viene del módulo 86, los parámetros planos siguen ahí y lo desplegado no se entera.
3. **`infra/aws/subir-certificados.sh produccion`**: emite los certificados y los sube a `/gastos/produccion/<servicio>/TLS_*`.
4. **`terraform apply`** (en `infra/terraform`): la Lambda de los tickets pasa a leer `/gastos/produccion/backend`, que ya tiene sus secretos desde el paso 2.
5. **Desplegar** (*staging*, con el *merge* a `main`; producción, con su etiqueta).
6. **Comprobar** (`dc ps` con `maquetador` y `estadisticas-interno` *healthy*; un informe con la sección de estadísticas y su PDF) y, solo entonces, **borrar los parámetros planos** del 86 con las dos órdenes de `aws ssm` de «Secretos por servicio». Antes del paso 4, la Lambda se quedaría sin secretos.

Si el despliegue llega antes de los pasos 2 y 3, `desplegar-desde-ssm.sh` se para sin tocar el `.env` («no tiene DJANGO_SECRET_KEY» o «Falta …/TLS_CA») y lo desplegado sigue funcionando: se hacen los pasos que faltan y se vuelve a desplegar.

**Rotar** (la alerta «Un certificado de mTLS caduca en menos de 14 días» avisa; también si se filtra una clave de servicio): `infra/aws/subir-certificados.sh produccion` y desplegar. Emite certificados y claves nuevos para todos; `desplegar-desde-ssm.sh` los escribe en `tls/<servicio>/` y, como cambia la huella de cada `.env`, `docker compose up -d` recrea los contenedores afectados. Durante esos segundos, un proceso con el certificado viejo y otro con el nuevo se entienden: los dos son de la misma CA. Comprobar, en la máquina: `for c in tls/*/tls.crt; do openssl x509 -in "$c" -noout -subject -enddate; done` (en tu Mac, `uv run infra/ca/crear.py caducidad …`).

**Secretos por servicio:** `subir-secretos.sh` sube a `/gastos/<entorno>/<servicio>/` (`backend`, `maquetador`, `estadisticas`) y `desplegar-desde-ssm.sh` escribe `.env`, `.env.maquetador` y `.env.estadisticas`. Si el entorno viene del módulo 86 (parámetros en `/gastos/<entorno>/CLAVE`, sin servicio), sube los secretos con el script nuevo y borra los planos: `aws ssm get-parameters-by-path --path /gastos/<entorno>/ --query 'Parameters[].Name' --output text` (sin `--recursive`: solo los del primer nivel) y `aws ssm delete-parameters --names …`. La Lambda de los tickets ya los lee de `/gastos/<entorno>/backend` (Terraform: `apply`).

### Cambiar de CA sin cortes (módulo 120, ejercicio 2)

Antes de que caduque la CA (5 años; la misma alerta, con `tipo=ca`), o si se filtrara su clave. La CA que firma es la **primera** de `infra/ca/<entorno>.crt`; las que van detrás también son de confianza. Cada paso es `infra/aws/subir-certificados.sh <entorno>` y desplegar:

1. **Confiar en las dos.** `uv run infra/ca/crear.py ca --nombre "Gastos CA interna (produccion, 2031)" --salida /tmp/ca-nueva` (y su clave, cifrada aparte: `sops encrypt --filename-override infra/secretos/ca-produccion-nueva.key --input-type binary --output-type binary /tmp/ca-nueva/ca.key > infra/secretos/ca-produccion-nueva.key`, con la regla de `.sops.yaml` de las claves de la CA). `infra/ca/produccion.crt` = la vieja **y después** la nueva. Sigue firmando la vieja, pero todos los servicios ya aceptan certificados de las dos.
2. **Firmar con la nueva.** `infra/ca/produccion.crt` = la nueva y después la vieja; `infra/secretos/ca-produccion.key` = la clave nueva. Mientras se recrean los contenedores, unos tienen certificado de la nueva y otros de la vieja: se entienden, porque todos confían en las dos.
3. **Retirar la vieja**, cuando todos los certificados sean de la nueva (`openssl x509 -in tls/<servicio>/tls.crt -noout -issuer` en la máquina): `infra/ca/produccion.crt` = solo la nueva. Borra la clave vieja.

Lo prueba `maquetador/tests/infrastructure/grpc/test_ejercicio_120_rotacion.py`, paso a paso. Si la clave de la CA se filtró, no hay rotación tranquila: los tres pasos seguidos, y el paso 3 cuanto antes (mientras la vieja esté en el ca.crt, quien tenga su clave puede emitir certificados que los servicios aceptan).

## Kafka: usuarios, ACLs y certificado (módulo 121)

Kafka habla **solo SASL_SSL**: TLS 1.3 con el certificado `kafka` de la CA interna (en `tls/kafka/`, lo emite `subir-certificados.sh` con los demás) y SCRAM-SHA-512 con un usuario por servicio. Las ACLs y los usuarios son los de `infra/kafka/aprovisionar.py` (el catálogo): `gastos-relay` solo escribe los eventos, `estadisticas` los lee con su grupo y usa su DLQ, y `admin` (super user, como el propio broker) solo lo usa el contenedor `kafka-admin` de cada despliegue (`aprovisionar.py aplicar` + `crear_topics`). No hay `kafka-ui` en producción.

- **Contraseñas** (SOPS): `KAFKA__ADMIN_CONTRASENA`, `RELAY__KAFKA_CONTRASENA` y `ESTADISTICAS__KAFKA_CONTRASENA` (`plantilla.env`). `desplegar-desde-ssm.sh` las reparte: cada una a su `.env.<servicio>` y todas a `.env.kafka-admin`.
- **El primer despliegue** con el 121 empieza con el volumen de Kafka **vacío** (`docker compose down kafka && docker volume rm <proyecto>_kafkadata`): el broker formatea con el usuario `admin` (`infra/kafka/arrancar.sh`) y `kafka-admin` crea el resto. El relay vuelve a publicar todo lo pendiente del *outbox*; para lo ya publicado, lo de «Restaurar» de arriba (`publicar_estado` y `reconstruir`).
- **Operar a mano**, desde dentro del broker y con su certificado (sin contraseñas): `dc exec kafka /opt/kafka/bin/kafka-acls.sh --bootstrap-server kafka:9094 --command-config /opt/kafka/config/tls/operador.properties --list` (igual con `kafka-topics.sh`, `kafka-consumer-groups.sh`, `kafka-configs.sh --describe --entity-type users`).
- **¿Una ACL de más?** `dc run --rm kafka-admin python /opt/gastos/aprovisionar.py comprobar` la muestra (exit 1); el siguiente despliegue la quita. `--podar` borra también usuarios y ACLs que no son del catálogo.
- **Un servicio no conecta**: en su log, `Kafka rechaza las credenciales` (contraseña o usuario: ¿se desplegó `kafka-admin` después de cambiarla?), `TOPIC_AUTHORIZATION_FAILED`/`GROUP_AUTHORIZATION_FAILED` (falta una ACL en el catálogo) o `certificate verify failed` (la CA o el nombre: `kafka`).
- **El certificado del broker** caduca como los demás: lo mide Beat en el handshake (`gastos_tls_dias_restantes{certificado="kafka"}`, la misma alerta). Rotar = `subir-certificados.sh` y desplegar: cambia la huella de `.env.kafka` y el broker se recrea (unos segundos sin Kafka; el relay reintenta y el *outbox* no pierde nada).
- **La contraseña del admin**: el broker solo la usa al formatear. Para cambiarla, desde dentro del broker: `dc exec kafka /opt/kafka/bin/kafka-configs.sh --bootstrap-server kafka:9094 --command-config /opt/kafka/config/tls/operador.properties --alter --entity-type users --entity-name admin --add-config 'SCRAM-SHA-512=[iterations=8192,password=…]'` (la contraseña queda en el historial del shell de la máquina: bórralo), y después SOPS, `subir-secretos.sh` y desplegar.

### Kafka: rotar una contraseña sin cortes (módulo 121, ejercicio 2)

Cambiar la contraseña de un usuario no corta las conexiones abiertas, pero sí las nuevas: un relay que se reinicia entre el cambio y su despliegue no entra. Por eso cada servicio tiene una **pareja** con los mismos permisos (`gastos-relay` ↔ `gastos-relay-b`, `estadisticas` ↔ `estadisticas-b`) y se turnan. Para el relay (igual con `ESTADISTICAS__`):

1. `sops edit infra/secretos/<entorno>.env`: `RELAY__KAFKA_USUARIO=gastos-relay-b` (la pareja del que se usa ahora), `RELAY__KAFKA_CONTRASENA=<nueva>` y `RELAY__KAFKA_CONTRASENA_ANTERIOR=<la de ahora>`. `subir-secretos.sh` y desplegar: `kafka-admin` crea `gastos-relay-b` con las ACLs del relay y deja el viejo como estaba; luego el relay se recrea con el nuevo. Mientras, el viejo sigue escribiendo.
2. Comprobar que nadie usa el viejo (`dc ps relay`, sus logs) y quitar la anterior: `RELAY__KAFKA_CONTRASENA_ANTERIOR` fuera de SOPS **y** de SSM (`aws ssm delete-parameter --name /gastos/<entorno>/relay/KAFKA_CONTRASENA_ANTERIOR`: `subir-secretos.sh` no borra). Desplegar: `kafka-admin` borra `gastos-relay` y sus ACLs (`usuario gastos-relay: se borra`). No antes: las ACLs se comprueban en cada petición, y una conexión vieja abierta dejaría de poder escribir.

La siguiente rotación vuelve de `-b` al nombre sin sufijo. Lo prueba `eventos/tests/infrastructure/kafka/test_ejercicio_121_rotacion.py`.

### Kafka: cuotas (módulo 121, ejercicio 3)

`infra/kafka/cuotas.sh` (lo lanza `desplegar.sh` después de `kafka-admin`) deja una cuota por usuario: estadísticas lee a 2 MiB/s como mucho, el relay escribe a 2 MiB/s, y cualquier otro principal a 4 MiB/s; ninguno ocupa más del 25 % (50 % el de por defecto) de los hilos del broker. Quien se pasa no recibe un error: el broker le retrasa las respuestas. Si una reconstrucción de estadísticas va lenta, es la cuota (`dc exec kafka … kafka-configs.sh … --describe --entity-type users`); subirla un rato: `infra/kafka/cuotas.sh estadisticas consumer_byte_rate=8388608` (el siguiente despliegue la devuelve a la de la tabla).

## RabbitMQ: usuarios, colas y DLQ (módulo 122)

RabbitMQ habla **solo TLS** (5671, el certificado `rabbitmq` de la CA interna, en `tls/rabbitmq/`): el 5672 no existe, no hay usuario `guest`, ni panel, ni endpoint de Prometheus. Un usuario por proceso, con los permisos de `infra/rabbitmq/definitions.json`: `gastos-celery` (vhost `/`, solo las colas de Celery), `gastos-comandos` (el relay: publica en `maquetador.encargos`), `gastos-respuestas` (`informes-respuestas`: lee `gastos.informes.respuestas`) y `maquetador` (`maquetador-cola`: lee los encargos y contesta). Ninguno puede crear, borrar ni cambiar colas.

- **Contraseñas** (SOPS): `CELERY_RABBITMQ_CONTRASENA`, `RELAY__RABBITMQ_COMANDOS_CONTRASENA`, `RESPUESTAS__RABBITMQ_RESPUESTAS_CONTRASENA` y `MAQUETADOR__MAQUETADOR_RABBITMQ_CONTRASENA` (`plantilla.env`). `desplegar-desde-ssm.sh` las reparte a su `.env` y escribe `rabbitmq/definitions.json` con sus hashes (falta una → no despliega). `desplegar.sh` vuelve a importar las definiciones en cada despliegue: una contraseña nueva vale en el acto para las conexiones **nuevas**; las abiertas siguen hasta que su proceso se recrea en el mismo despliegue.
- **El primer despliegue** con el 122 empieza con el volumen de RabbitMQ **vacío** (`dc down rabbitmq && docker volume rm <proyecto>_rabbitdata`): el volumen guarda el usuario que creó el broker anterior (`RABBITMQ_USER`, administrador, con acceso a todo `/`), y las definiciones añaden usuarios pero no borran los que ya hay. Con el volumen vacío solo existen los de `definitions.json`, y las colas de Celery se vuelven a crear al arrancar los workers. Las tareas que estuvieran en la cola vieja se pierden (Beat las vuelve a programar; un informe pedido, se pide otra vez). `RABBITMQ_USER` y `RABBITMQ_PASSWORD` sobran: bórralos de SSM si los tienes.
- **Operar a mano**, desde dentro (sin contraseñas: la cookie de Erlang, solo en 127.0.0.1 del contenedor): `dc exec rabbitmq rabbitmqctl list_queues -p /servicios name messages consumers`, `… list_connections user peer_host ssl`, `… list_permissions -p /servicios`.
- **Un servicio no conecta**: en su log, `ACCESS_REFUSED` al conectar (contraseña: ¿se desplegó con la nueva?), `access to vhost … refused` (vhost equivocado), `write/read access … refused` (falta un permiso en `definitions.json`), `PRECONDITION_FAILED … user_id` (publica con un `user_id` que no es el suyo: un error de código) o `certificate verify failed` (la CA o el nombre: `rabbitmq`).
- **La alerta «Hay mensajes en una DLQ de RabbitMQ»**: el motivo está en el log de quien lo apartó (`… a la DLQ: …`, en `maquetador-cola` o en `informes-respuestas`). Un encargo apartado no se pierde para el informe: el maquetador ya contestó `MaquetacionFallida` o el barrido lo reenvía o lo da por fallido (la persona recibe el aviso). Cuántos hay: `dc exec rabbitmq rabbitmqctl list_queues -p /servicios name messages`. Cuando se haya entendido (y arreglado) el motivo, se vacía: `dc exec rabbitmq rabbitmqctl purge_queue -p /servicios maquetador.encargos.dlq`. Reencolar a mano un encargo viejo no sirve: caduca (`x-caduca`); si hace falta, se pide el informe otra vez. Si el maquetador ha estado parado más que `INFORMES_ENCARGO_TIMEOUT`, la DLQ tendrá los encargos que caducaron en la cola en ese rato (`x-death` con `reason: expired`): no hay nada que investigar (el barrido ya los reenvió), se vacía.
- **Informes colgados**: `INFORMES_ENCARGO_TIMEOUT` (10 min) e `INFORMES_ENCARGO_INTENTOS` (2). En PENDIENTE mucho rato: el relay o RabbitMQ (la alerta del outbox); en ENCARGADO: el maquetador (`dc logs maquetador-cola`) o `informes-respuestas`.
- **Saga de los encargos (ejercicio 2)**: con `INFORMES_ENCARGO_FACTOR` > 1 cada reintento espera más (10 min, 20, 40…) y `INFORMES_ENCARGO_PLAZO` (6 h) corta la saga entera; un informe FALLIDO «Fuera de plazo» se vuelve a pedir a mano.
- **Firmar los encargos (ejercicio 1)**: `INFORMES_FIRMAR_ENCARGOS=true` en Django y, en el maquetador, `MAQUETADOR_FIRMANTES` (el `gastos-backend.jwks.json` del 119, montado de solo lectura) y `MAQUETADOR_EXIGIR_FIRMA=true`. Primero el maquetador (que compruebe sin exigir), después Django (que firme) y por último exigir. Rotar la clave de gastos-backend (más arriba) obliga a poner también la nueva en ese JWKS antes de firmar con ella.
- **El certificado del broker** caduca como los demás: lo mide Beat en el handshake (`gastos_tls_dias_restantes{certificado="rabbitmq"}`, la misma alerta). Rotar = `subir-certificados.sh` y desplegar: cambia la huella de `.env.rabbitmq` y el broker se recrea (unos segundos sin RabbitMQ: los encargos esperan en el outbox, Celery y los consumidores reconectan).

## Parte 9: el primer despliegue con los servicios (módulos 118-124)

Lo que hay que hacer una vez por entorno, en este orden, la primera vez que se despliega una versión con la Parte 9 (cada paso tiene su apartado arriba; aquí solo el orden y la comprobación):

1. **La CA y los certificados** («Los certificados de mTLS», «La primera vez»): `infra/ca/<entorno>.crt` y `infra/secretos/ca-<entorno>.key` commiteados y `infra/aws/subir-certificados.sh <entorno>`.
2. **Los secretos por servicio en SSM.** `infra/aws/subir-secretos.sh <entorno>` sube a `/gastos/<entorno>/<servicio>/` (`backend`, `maquetador`, `estadisticas`, `relay`, `respuestas` y `kafka`). Si el entorno viene del módulo 86, quedan los planos (`/gastos/<entorno>/CLAVE`, sin servicio): `aws ssm get-parameters-by-path --path /gastos/<entorno>/ --query 'Parameters[].Name' --output text` (sin `--recursive`: solo el primer nivel), compáralos con `infra/secretos/plantilla.env` y bórralos con `aws ssm delete-parameters --names …`; después, `terraform apply` (la Lambda de los tickets lee de `/gastos/<entorno>/backend`). Hasta borrarlos no pasa nada: `desplegar-desde-ssm.sh` ya no los lee, pero un secreto viejo olvidado en SSM es un secreto de más.
3. **La clave de gastos-backend** (módulo 119): `uv run python manage.py generar_clave_de_servicio --jwks gastos-backend.jwks.json` en tu máquina; la línea `GASTOS_BACKEND_CLAVE_OAUTH=…`, con `sops edit infra/secretos/<entorno>.env`, y `subir-secretos.sh` otra vez.
4. **Kafka y RabbitMQ con los volúmenes vacíos** («Kafka: usuarios, ACLs y certificado» y «RabbitMQ: usuarios, colas y DLQ», «El primer despliegue»).
5. **Desplegar** (`git tag` o, a mano, `VERSION=… ./infra/desplegar.sh`).
6. **Registrar gastos-backend en el authorization server** (una vez; la base de datos lo guarda):

   ```bash
   dc cp gastos-backend.jwks.json web:/tmp/gastos-backend.jwks.json
   dc exec web python manage.py crear_cliente_oauth "Gastos (backend)" --tipo servicio --client-id gastos-backend \
     --scopes "maquetador:maquetar estadisticas:informes" \
     --audiencia https://maquetador.gastos.internal=maquetador:maquetar \
     --audiencia https://estadisticas.gastos.internal=estadisticas:informes \
     --intercambio https://estadisticas.gastos.internal=gastos:leer --jwks /tmp/gastos-backend.jwks.json
   ```

   (si ya existía del 119, solo la política: «La vista previa en nombre de la persona»). Hasta este paso, Django no consigue sus tokens de servicio (el authorization server no conoce a gastos-backend: lo dice el log de `web`), así que la vista previa falla (el maquetador no se llama sin token) y los informes salen por la cola, pero sin la sección de estadísticas.
7. **Comprobar**: `dc ps` (todo `Up`; `maquetador`, `maquetador-cola`, `estadisticas-interno`, `relay` e `informes-respuestas` incluidos); una vista previa desde la web (con la sección «El día de la semana con más gasto»); pedir un informe y que llegue; en Grafana, el panel «Gastos · servicios» con tráfico en los cinco caminos (`grpc`, `rest-obo`, `rest-m2m`, `amqp`, `kafka`) y las alertas de `gastos-caminos` en verde.

## Parte 9: las rotaciones

Cada una tiene su apartado arriba (cuatro, de los ejercicios 2 del 90, 119, 120 y 121: si no los hiciste, ese apartado no está); todas se hacen sin cortes, en dos o tres despliegues:

| Qué | Cuándo | Dónde |
|---|---|---|
| La clave de gastos-backend (`private_key_jwt`) | Una vez al año, o si se filtra | «Rotar la clave de gastos-backend» (ejercicio 2 del 119) |
| La clave de los ID tokens y de los tokens de servicio (el JWKS) | Una vez al año, o si se filtra | «Rotar la clave de los ID tokens» (ejercicio 2 del 90; la misma clave firma los JWT de servicio y los del token exchange) |
| Los certificados de mTLS | 90 días (la alerta avisa a 14) | «Los certificados de mTLS», «Rotar» |
| La CA interna | 5 años, o si se filtra su clave | «Cambiar de CA sin cortes» (ejercicio 2 del 120) |
| Las contraseñas de Kafka | Si se filtran, o con la persona que las conocía | «Kafka: rotar una contraseña sin cortes» (ejercicio 2 del 121) |
| Las contraseñas de RabbitMQ | Ídem | «RabbitMQ: usuarios, colas y DLQ» (las definiciones se reimportan en cada despliegue) |

## Parte 9: cuando algo falla entre servicios

**Seguir una petición o un informe.** Cada respuesta de Django lleva su `trace_id` en la cabecera `traceresponse` (y su `X-Request-ID`). En Grafana, Tempo con ese `trace_id` enseña la traza entera, con los tres servicios: la vista previa (Django → maquetador por gRPC, Django → estadísticas en nombre de la persona), el informe (la tarea → estadísticas en nombre de gastos-backend → el relay → `maquetador.encargos` → el maquetador → `gastos.informes.respuestas` → Django) y un movimiento (Django → el relay → Kafka → estadísticas). Un informe puede cruzar varias trazas (un reintento del barrido es otra ejecución): lo que las une es el `trabajo_id`, que va en los logs de Django y del maquetador. En el panel «Gastos · servicios», «Un trabajo de punta a punta»; en Loki, `{service_name=~".+"} | trabajo_id = "<trabajo>"`. En la máquina, los logs son JSON con los mismos campos: `dc logs maquetador-cola | grep '"trabajo_id": "<trabajo>"'`.

### Un circuit breaker abierto

La alerta «Un circuit breaker lleva abierto más de 5 minutos» (`gastos_circuito_abierto{circuito}`): Django ha dejado de llamar a ese destino porque falló cinco veces seguidas, y pasados 30 segundos la llamada siguiente hace de prueba (la métrica vale 1 hasta que una sale bien: sin llamadas, el circuito sigue sin cerrar). Mientras, con `circuito="maquetador"` la vista previa contesta 503 (pedir el informe sigue funcionando: va por la cola) y con `circuito="estadisticas"` los informes salen sin la sección, con la nota. No hay que cerrarlo a mano: se cierra solo con la primera llamada de prueba que sale bien. Lo que hay que mirar es el destino:

- `dc ps maquetador estadisticas-interno` y sus logs: ¿arrancado? ¿sin memoria (`OOMKilled` en `docker inspect`)?
- El motivo exacto de los fallos, en el panel «Errores por tipo (cliente)»: `UNAVAILABLE` (no contesta, o el handshake de mTLS no termina: el certificado), `DEADLINE_EXCEEDED` o `RESOURCE_EXHAUSTED` (no da abasto: la ráfaga del día 1 o un proceso atascado), `502`/`503`/`504` o `ConnectError` en estadísticas.
- Si es el certificado («Los certificados de mTLS»): `openssl x509 -in tls/<servicio>/tls.crt -noout -enddate` en la máquina.
- Para forzar que Django lo pruebe ya (después de arreglarlo): `dc exec web python manage.py shell -c "from django.core.cache import cache; cache.delete_many(['cb:maquetador:maquetador:50051:abierto'])"` (el nombre, `cb:<circuito>:<destino>:abierto`; en estadísticas, `cb:estadisticas:<INFORMES_ESTADISTICAS_URL>:abierto`).

### Un servicio rechaza la identidad de otro

La alerta «Un servicio rechaza la identidad de otro» (`401`/`403` en estadísticas, `UNAUTHENTICATED`/`PERMISSION_DENIED` en el maquetador): entre servicios propios, el primero ya es un incidente o una mala configuración. El motivo está en el log del que rechaza (por `trace_id`): un token de otra audiencia o de otro emisor (`OAUTH_ISSUER` distinto en Django y en el servicio), un `kid` que el JWKS ya no publica (una rotación con un paso saltado), un certificado de otro servicio (el SAN), o un scope que la política del cliente no da (`crear_cliente_oauth`, `intercambios_de_cliente`). Si nadie ha cambiado nada, puede ser alguien probando desde dentro de la red: guarda los logs antes de que roten.

### Un camino con errores o lento

«Falla más del 5 % de las llamadas de un camino» y «La maquetación va lenta»: en «Gastos · servicios», qué camino, qué servicio y qué código. Para la maquetación lenta, `docker stats` del maquetador (CPU: cada PDF son 1-2 s de un núcleo; memoria: el tope es 512 MB) y, el día 1, la cola de encargos (`dc exec rabbitmq rabbitmqctl list_queues -p /servicios name messages consumers`): con la ráfaga, los encargos esperan; no se pierden.

### Eventos aparcados en Kafka

«Estadísticas ha aparcado eventos de Kafka»: un evento que estadísticas no puede aplicar (mal formado, de un esquema que no entiende) está en `estadisticas.aparcados`, con el motivo en sus cabeceras; los demás siguen. Arreglado el motivo (normalmente, una versión de estadísticas), `dc run --rm estadisticas-consumidor python -m estadisticas.reintentar`. Los de RabbitMQ, en «RabbitMQ: usuarios, colas y DLQ».

## Parte 9: memoria y coste

Medido en el E2E entre servicios (`e2e-servicios/`, módulo 124), con un proceso de cada, en marcha y después de los tres caminos. Los procesos de Python, con los ajustes de desarrollo; los brokers y la observabilidad, en Docker:

| Proceso | RSS | Tope en `compose.prod.yaml` |
|---|---|---|
| `web` (gunicorn + 1 worker de uvicorn) | 380 MB | 1 GB (con 3 workers) |
| `worker` (Celery, 1 hijo) | 627 MB | — |
| `relay`, `informes-respuestas` | 324 MB, 331 MB | 512 MB cada uno |
| `maquetador` (gRPC), `maquetador-cola`, con 1 proceso de PDF | 246 MB, 229 MB | 512 MB cada uno |
| `estadisticas-interno`, `-api`, `-consumidor` | 126 MB, 131 MB, 118 MB | 192 MB, 256 MB, 256 MB |
| RabbitMQ | 112 MB | 512 MB |
| Kafka (heap de 512 MB; en producción, 384) | 688 MB | 1 GB |

**Lo que el E2E no mide igual que producción:**

- **El maquetador, con un proceso de PDF.** En producción son dos (`MAQUETADOR_PROCESOS`, 2 por defecto): el servidor (o el consumidor) y los dos procesos, maquetando a la vez, ocupan 250-300 MiB, y 310-360 con un mes de 500 movimientos (medido como `docker stats`: la memoria del cgroup sin la caché inactiva).
- **La web, con un worker.** Cada worker de uvicorn es un Django entero (unos 260 MB de PSS en reposo con `prod.py`, más al atender), y en producción son tres: unos 0,8 GB en reposo, cerca de su tope de 1 GB con carga.
- **Los ajustes de desarrollo.** `relay` e `informes-respuestas` cargan Django entero, con el asistente y todas las apps: unos 280 MB de RSS solo al arrancar con `prod.py`.

En el primer despliegue, `docker stats --no-stream` con todo en marcha y después de un informe: un proceso que choca con su tope muere (`OOMKilled` en `docker inspect`) y Docker lo reinicia en bucle (el *outbox* no pierde nada, pero no publica).

**Coste en AWS: 0 $ más.** Ni ALB, ni NAT, ni MSK, ni Private CA, ni Secrets Manager: todo va en la EC2 y en el clúster de Aurora que ya existen, y SSM Parameter Store estándar no cobra. Lo que sube es la memoria de la `m7i-flex.large` (8 GB, a 0,107 $/h mientras existe): los procesos nuevos de la Parte 9 (`maquetador`, `maquetador-cola`, `informes-respuestas` y `estadisticas-interno`) suman unos 0,93 GB medidos por entorno (algo más de 1 GB con los dos procesos de PDF de cada maquetador; 1,7 GB con sus topes), el doble con staging. Antes de encender staging con la Parte 9, `free -m` en la máquina con producción en marcha: si no quedan 1,2 GB libres, no cabe.

## Rotar la clave de los secretos TOTP (módulo 92)

Los secretos de la verificación en dos pasos están cifrados en la base de datos con `MFA_CLAVES` (Fernet: cifra la primera, descifran todas). Una copia de la base de datos sin la clave no sirve para generar códigos. Para cambiarla, sin que nadie se quede fuera:

1. `uv run python manage.py generar_clave_mfa` (en tu máquina) y `sops edit infra/secretos/produccion.env`: `MFA_CLAVES=nueva,vieja`; `infra/aws/subir-secretos.sh produccion`. Desplegar. Lo nuevo se cifra con la nueva; lo viejo se sigue leyendo.
2. `docker compose exec web python manage.py rotar_clave_mfa`: vuelve a cifrar todos los secretos con la nueva.
3. `MFA_CLAVES=nueva` (`sops edit` y `subir-secretos.sh`). Desplegar.

**Si la clave se filtró junto con una copia de la base de datos**, rotar no basta (con las dos, el atacante ya tiene los secretos): hay que desactivar el MFA de todas las cuentas y pedir a cada persona que lo active de nuevo (otro QR).

## Rotar una clave de age (módulo 86, ejercicio 3)

Cuando alguien deja el equipo o una clave pudo filtrarse. La clave de un entorno solo la tienen las personas que editan sus secretos: ni GitHub ni la máquina (que los lee de SSM).

```bash
age-keygen -o staging-nueva.txt                       # la clave nueva del entorno (pública en la 2ª línea)
# .sops.yaml: la pública vieja de staging → la nueva
sops updatekeys -y infra/secretos/staging.env         # quién puede descifrar (con tu clave personal)
sops rotate -i infra/secretos/staging.env             # y una clave de datos nueva
# la privada nueva, al gestor de contraseñas; luego bórrala del disco
```

La clave vieja ya no descifra el archivo nuevo, **pero sí todas sus versiones anteriores en git**. Si se filtró, rota también los secretos que contiene (los valores), no solo la clave.

## Staging con los datos de producción (módulo 86, ejercicio 2)

```bash
/opt/gastos/staging/infra/staging-desde-produccion.sh   # copia, restaura, anonimiza y reconstruye Kafka y estadísticas
```

Todos los usuarios de staging quedan con la contraseña `STAGING_PASSWORD` (en `infra/secretos/staging.env`).

## La cola de OCR crece sin parar

Los tickets, desde el 86b, los lee la Lambda (`TICKETS_COLA=sqs`); `worker-ocr` sigue leyendo los documentos del asistente (módulo 100b).

```bash
aws sqs get-queue-attributes --region eu-west-1 --attribute-names ApproximateNumberOfMessages \
  --queue-url "$(aws sqs get-queue-url --queue-name gastos-tickets-produccion --query QueueUrl --output text)"
aws logs tail /aws/lambda/gastos-tickets-produccion --since 30m          # ¿errores de la IA (cuota, clave)? ¿la API?
dc exec rabbitmq rabbitmqctl list_queues name messages consumers        # la cola ocr de los documentos
```

**La alarma de la DLQ** (un email de SNS): hay tickets que fallaron 3 veces. Mira por qué en los logs de la Lambda; arreglado, devuélvelos a la cola (consola de SQS → la DLQ → *Start DLQ redrive*). Mientras tanto siguen en "procesando", y el barrido de *beat* los reencola cada hora (a `error` tras 8 intentos).

Si la IA está caída o sin cuota, los tickets se reintentan solos y acaban en "Revisar" en el *backoffice* (Soporte → Tickets atascados), desde donde se reprocesan.

## El disco se llena

```bash
df -h / && docker system df
docker image prune -a -f --filter "until=168h"   # imágenes de versiones de hace más de una semana
docker builder prune -f
```

Los logs de los contenedores rotan solos (10 MB × 3 por servicio). La base de datos no está en este disco (Aurora): su límite es 1 GB por clúster en el Free Plan, `select pg_size_pretty(pg_database_size(current_database()))` con `dc exec web python manage.py dbshell`.

## El asistente (módulos 93-107)

Lo primero, siempre: cómo está. El panel "Gastos · asistente" de Grafana, y desde el servidor:

```bash
dc exec web python manage.py interruptor_asistente estado
curl -fsS -H "Authorization: Bearer …" https://api.gastos.tudominio.com/api/v1/hogares/1/asistente/estado/   # activo, motivo
```

### El proveedor cae (Groq o Anthropic)

Síntoma: la alerta "El asistente no está disponible" con motivo `sin_modelos`, o el panel "Llamadas al modelo que fallan" en rojo. No hay que hacer nada para que la app siga: el asistente contesta 503 y el resto de Gastos funciona igual (módulo 107). Los circuitos (módulo 94) vuelven a probar cada 2 minutos.

1. Mira la página de estado del proveedor (status.groq.com, status.anthropic.com) y los errores: `dc logs --since 15m worker-asistente web | grep -i "llm\|circuito"`.
2. Si va para largo y hay clave del otro proveedor: un modelo suyo de reserva (`ASISTENTE_MODELOS_RESERVA` en `infra/entornos/produccion.env`, por ejemplo `claude-haiku-5-5`), commit y desplegar. Ojo: el auxiliar y el clasificador de inyecciones siguen en Groq (módulo 106 §7).
3. Al volver, nada: los circuitos se cierran solos con la primera llamada que va bien.

### El coste se dispara

Síntoma: la alerta "El asistente gasta más de lo previsto" (más de lo normal en una hora).

```bash
dc exec web python manage.py coste_asistente --por-canal        # el mes, por hogar y por canal: ¿un hogar en bucle?
dc exec web python manage.py plan_asistente --hogar 42 basico   # ese hogar, a la cuota más baja, si abusa
dc exec web python manage.py interruptor_asistente apagar --motivo "Coste disparado"   # si no se sabe de dónde viene
```

Las cuotas (módulo 98) ya cortan a cada persona y a cada hogar; un gasto que se dispara con las cuotas en su sitio suele ser un modelo sin precio (el *system check* `asistente.E001` no deja arrancar) o un cambio de precios del proveedor: revisa `ASISTENTE_PRECIOS` contra su página.

### Una inyección nueva (un concepto o un ticket con instrucciones que pasan)

1. **Apagar ya**, sin reiniciar: `dc exec web python manage.py interruptor_asistente apagar --motivo "Inyección: …"`. No caduca: sigue apagado hasta que alguien lo encienda (la alerta lo recuerda mientras tanto). Apaga también el servidor MCP y los análisis que esperaban en la cola.
2. Buscar el texto: los 👎 de la cola (`dc exec web python manage.py valoraciones`) y los avisos del clasificador en el log (`"Posible prompt injection"`, sin el texto: el origen y la puntuación dicen qué *tool*).
3. Convertirlo en un caso del golden set (módulo 103, reescrito sobre la casa de los tests) y en un caso de `probar_detector` (módulo 102); arreglar (el *prompt*, la *tool*, el umbral); desplegar.
4. `dc exec web python manage.py interruptor_asistente encender`.

### Rotar la clave de Groq o de Anthropic

Si se ha filtrado o toca rotarla. Sin cortes: los dos proveedores admiten dos claves activas a la vez.

1. Crear la nueva en la consola del proveedor (con su límite de gasto). No borrar aún la vieja.
2. En tu máquina, `sops edit infra/secretos/produccion.env`: la nueva en `GROQ_API_KEY` (o `ANTHROPIC_API_KEY`), y `infra/aws/subir-secretos.sh produccion`. Commit y PR. Nunca en un *commit* en claro, en un *log* ni en un *cassette*.
3. Desplegar: el `.env` se regenera y `desplegar.sh` recrea `web`, `worker-asistente` y los demás con la nueva.
4. Comprobar que contesta (`interruptor_asistente estado`, una pregunta en el chat) y **revocar la vieja** en la consola. Si se filtró, revócala ya en el paso 1: unos minutos de 503 son mejores que una clave ajena gastando a tu nombre.

Staging tiene su propia clave (`infra/secretos/staging.env`), con su límite de gasto: se rota igual y por separado.

## Contactos y accesos

- Errores: Sentry (proyecto `gastos`). Disponibilidad: UptimeRobot. Copias y tareas: Healthchecks.io.
- Secretos: cifrados en el repositorio (`infra/secretos/`, SOPS + age) y, para que los lean la máquina y la Lambda, en SSM Parameter Store (`/gastos/<entorno>/`, con `infra/aws/subir-secretos.sh`). Las claves age, solo en el gestor de contraseñas ("Gastos — clave age personal" y la de cada entorno): GitHub no tiene ninguna.
- AWS: tu usuario de IAM Identity Center (`aws configure sso`, perfil `gastos`); GitHub entra con OIDC (rol `gastos-despliegue`), sin claves. Alarmas y costes: el email de `alertas_email`.
- Rotar el secreto entre Vercel y Caddy (`ORIGEN_SECRETO`): `sops edit` → `terraform apply` con `version_secretos` + 1 (Vercel) → desplegar el entorno (Caddy). Entre los dos pasos, la web de ese entorno recibe 403 de la API: hazlo seguido.
