# API

La especificación OpenAPI servida por FastAPI está disponible en `/openapi.json`
y la interfaz interactiva en `/docs`.

## Autenticación

Las rutas `/orders` requieren `X-API-Key`. La ruta de Retell valida
`X-Retell-Signature` contra el cuerpo crudo del webhook y `RETELL_API_KEY`, con
una tolerancia de cinco minutos para evitar reenvíos antiguos. Si la clave no
está configurada responde `503`; una firma ausente, inválida o antigua responde
`401`.

## Rutas

| Método | Ruta | Resultado |
| --- | --- | --- |
| `GET` | `/` | Identificación básica del servicio |
| `GET` | `/health` | `200` si PostgreSQL responde; `503` si no está disponible |
| `POST` | `/orders` | Crea un pedido (`201`), requiere `Idempotency-Key` |
| `GET` | `/orders?limit=20` | Lista hasta 100 pedidos |
| `GET` | `/orders/{order_id}` | Devuelve un pedido o `404` |
| `PATCH` | `/orders/{order_id}/status` | Cambia estado permitido; `409` si no procede |
| `POST` | `/integrations/retell/orders` | Verifica firma, luego responde `501` hasta definir el mapeo de eventos a pedidos |

`Idempotency-Key` debe tener entre 1 y 128 caracteres. Repetir clave y cuerpo
devuelve el mismo pedido; repetir clave con otro cuerpo devuelve `409`.

La ruta Retell todavía no crea pedidos: el webhook real incluye eventos de
llamada, no el esquema interno `OrderCreate`. Responde `501` tras verificar una
firma válida para evitar crear pedidos a partir de datos no mapeados. No la
registres en Retell para tráfico de producción hasta acordar y probar el mapeo.

## Crear pedido

```http
POST /orders
X-API-Key: <API_KEY>
Idempotency-Key: call-123-order-1
Content-Type: application/json
```

```json
{
  "customer_name": "Ana Pérez",
  "order_type": "delivery",
  "delivery_address": "Calle Mayor 10",
  "items": [{"name": "Hamburguesa", "quantity": 2}]
}
```

`order_type` admite `pickup` o `delivery`. Los pedidos a domicilio requieren
dirección y los de recogida no deben incluirla. Cada artículo requiere nombre y
cantidad positiva de hasta 100. Los campos de texto recortan espacios al inicio
y al final; si un campo obligatorio queda vacío, la API responde `422`. También
responde `422` ante campos no definidos, incluidos los de cada artículo, para
evitar descartar silenciosamente datos que aún no forman parte del contrato.
Las respuestas incluyen `order_id`, `status`, datos del cliente y artículos.

## Cambiar estado

Envía `{"status":"confirmed"}` a `/orders/{order_id}/status`. Los valores
aceptados son `received`, `confirmed`, `preparing`, `completed` y `cancelled`,
sujetos a las transiciones descritas en [arquitectura](architecture.md).
