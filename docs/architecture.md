# Arquitectura

## Componentes

- `app/main.py` crea la aplicación FastAPI, registra los routers y expone una
  comprobación de salud que verifica PostgreSQL.
- `app/api/orders.py` ofrece creación, consulta y transición de estado protegidas
  por `X-API-Key`.
- `app/api/retell.py` recibe pedidos de Retell mediante `X-Retell-Token`.
- `RequestContextMiddleware` asigna un ID a cada petición y registra método,
  ruta, estado y duración sin guardar cuerpos ni credenciales.
- `app/schemas/` valida las entradas y salidas con Pydantic.
- `app/services/orders.py` persiste pedidos, calcula el hash canónico del
  contenido y aplica la idempotencia dentro de la restricción única de la base.
- `app/models/` define el modelo SQLAlchemy. `migrations/` contiene el historial
  de Alembic.
- `docker-compose.yml` ejecuta PostgreSQL localmente; la API se ejecuta en el
  entorno Python del host.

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

Los módulos `app/integrations/bdp.py` y `mock_bdp.py` aún no implementan la
integración con el sistema BDP. No hay cola de trabajos, separación por
restaurante ni mecanismos de auditoría operativa. La API y PostgreSQL se
despliegan por separado y este repositorio no define un despliegue de producción.
