# Arquitectura

## Componentes

- `app/main.py` crea la aplicación FastAPI, registra los routers y expone una
  comprobación de salud que verifica PostgreSQL.
- `app/api/orders.py` ofrece creación, consulta y transición de estado protegidas
  por `X-API-Key`.
- `app/api/retell.py` valida `X-Retell-Signature` con el cuerpo crudo y la
  `RETELL_API_KEY`; tras validar responde `501` hasta definir el mapeo de
  eventos a pedidos.
- `RequestContextMiddleware` asigna un ID a cada petición y registra método,
  ruta, estado y duración sin guardar cuerpos ni credenciales.
- `app/schemas/` valida las entradas y salidas con Pydantic.
- `app/services/orders.py` persiste pedidos, calcula el hash canónico del
  contenido y aplica la idempotencia dentro de la restricción única de la base.
- `app/models/` define el modelo SQLAlchemy. `migrations/` contiene el historial
  de Alembic.
- `docker-compose.yml` ejecuta PostgreSQL localmente; la API se ejecuta en el
  entorno Python del host.
- `docker-compose.server.yml` ejecuta PostgreSQL, la API y Caddy para un
  despliegue de un solo servidor. Caddy termina TLS y es el único servicio que
  publica puertos; el procedimiento está en [`server.md`](server.md).

## Flujo de creación

El router valida el cuerpo y las credenciales; el servicio inserta el pedido en
una transacción. Si se repite la clave con el mismo contenido se devuelve el
pedido existente. Si la clave corresponde a otro contenido, la API responde
`409 Conflict`. La base garantiza unicidad incluso con solicitudes concurrentes.

## Estados

`received` puede pasar a `confirmed` o `cancelled`; `confirmed` a `preparing` o
`cancelled`; `preparing` a `completed` o `cancelled`. Los estados finales no
admiten transiciones. La actualización incluye el estado anterior en el `UPDATE`
para detectar cambios concurrentes.

## Límites actuales

`app/integrations/bdp.py` aún no implementa la integración con el sistema BDP.
No hay cola de trabajos, separación por restaurante ni mecanismos de auditoría
operativa. La configuración de un solo servidor no sustituye un despliegue de
producción aprobado: siguen pendientes el entorno, el rollback, la gestión de
secretos, la operación de backups offsite y los controles de acceso por
restaurante.
