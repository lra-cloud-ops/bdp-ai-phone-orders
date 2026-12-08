# Descubrimiento de la integración con BDP

## Evidencia disponible

El repositorio no incluye un cliente BDP ni una especificación técnica: los
módulos `app/integrations/bdp.py` y `mock_bdp.py` están vacíos. La web pública de
BDP describe BDP NET, el conector de TPV para WordPress y la integración con
plataformas de delivery, pero no publica endpoints, esquemas, autenticación ni
un entorno sandbox.

Documentación pública de distribuidores e integradores menciona **WebLink REST
API** para que aplicaciones externas accedan a BDP NET. Una guía de integración
de terceros describe su configuración en el servicio web del TPV. Esto sirve
como pista para la conversación técnica; no sustituye la documentación del
fabricante ni demuestra compatibilidad con el producto y la versión de cada
restaurante. No se debe programar contra esos ejemplos no oficiales.

## Arquitectura candidata

Si el TPV del restaurante está en su red local, instalar un conector pequeño
junto al TPV que hable con la interfaz WebLink local y abra una conexión segura
saliente hacia esta plataforma. Así el TPV no requiere un puerto de entrada
público. La arquitectura queda condicionada a que BDP confirme la API, las
licencias necesarias, el método de autenticación y las condiciones de uso.

El conector debe usar credenciales limitadas al restaurante y a las operaciones
necesarias, validar certificados cuando WebLink admita TLS y conservar una
cola local durable con reintentos limitados. Cada pedido necesita una clave de
idempotencia estable para que una caída de red no cree comandas duplicadas.
Debe poder detenerse y reanudar el envío sin perder pedidos ni bloquear el
funcionamiento normal del TPV.

## Contrato que hay que solicitar

Antes de implementar el adaptador, obtener del fabricante o integrador:

1. Productos, versiones de BDP y licencias compatibles; confirmar si WebLink
   REST API permite crear comandas en el módulo de hostelería.
2. Especificación vigente de endpoints, cuerpos, errores, límites, timeouts y
   compatibilidad entre versiones; ambiente de prueba y criterios de homologación.
3. Configuración de red soportada, TLS, autenticación, permisos por operación,
   rotación y revocación de credenciales.
4. Operaciones requeridas para leer carta, modificadores, precios, impuestos y
   disponibilidad, y para crear, consultar, cancelar y reconciliar comandas.
5. Reglas de negocio: local y terminal destino, pedidos para recoger o entregar,
   dirección y teléfono, observaciones/alérgenos, precios e impuestos, estados,
   pagos y comportamiento cuando un producto no existe o no está disponible.
6. Identificador externo aceptado para deduplicación, ventanas de reintento,
   semántica de confirmación y reconciliación después de una desconexión.
7. Datos de soporte operativo: monitorización, logs, actualizaciones del agente,
   proceso de recuperación y responsable de incidencias del lado del TPV.

## Pruebas de aceptación

- Confirmar la versión/licencia de un TPV de prueba y una conexión de red segura.
- Comparar carta, modificadores, precios, impuestos y disponibilidad con el TPV.
- Crear una comanda y comprobar que llega una sola vez a caja y cocina.
- Repetir la misma solicitud, perder la conexión y recuperar el servicio sin
  duplicados ni pérdida silenciosa.
- Probar errores de credenciales, producto desactivado, TPV desconectado,
  timeout y rechazo de una comanda; verificar alertas y reconciliación.
- Probar al menos una jornada piloto con el restaurante y obtener aprobación
  operativa antes de activar pedidos reales.

## Fuentes públicas

- [BDP NET](https://bdponline.es/bdp-net/) y [módulos BDP NET](https://www.bdpcenter.com/bdp-net-modulos/): alcance público de producto e integraciones.
- [Catálogo BDP NET Hostelería](https://www.punto.computer/shop/software-tpv-bdp-284/document/58#page=5): menciona WebLink REST API en el apartado de conectividad; fuente de distribuidor.
- [Guía de Skello para conectar con BDP](https://help.skello.io/es/articles/11384555-como-conectar-skello-a-bdp): configuración WebLink descrita por un tercero; no es una especificación oficial de BDP.
- [Conectores para BDP de NFINITY](https://nfinitycontrol.com/conectores/): indica que los conectores requieren licencia WebLink REST API y un equipo TPV encendido; confirmar ambos puntos con el fabricante para este proyecto.
