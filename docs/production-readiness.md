# Plan de preparación para producción

Prioridades a partir de la revisión de `main` y del informe
[`informe-rama-main.md`](informe-rama-main.md). Las acciones marcadas como
locales se han implementado en esta rama; las restantes requieren contratos,
infraestructura o decisiones del propietario del producto.

## P0: despliegue seguro y operación

- **Local, hecho:** publicar PostgreSQL de desarrollo solo en `127.0.0.1` y
  alinear el ejemplo de entorno con el usuario de Compose; incluir la clave
  requerida por Retell.
- **Local, hecho:** hacer que `/health` compruebe PostgreSQL y devuelva `503`
  cuando la base no esté disponible.
- **Local, hecho:** ejecutar la API del contenedor con usuario sin privilegios,
  añadir comprobación de salud del servicio, exigir secretos robustos al iniciar
  en producción, desactivar la documentación interactiva en ese modo, añadir
  cabeceras de seguridad y registrar método/ruta/estado/latencia con un ID de
  petición sin registrar cuerpos ni credenciales. La imagen base y `uv` están
  fijados; PostgreSQL y Caddy también usan digests para que el mismo commit
  use las mismas imágenes. Caddy limita cuerpos HTTP a 1 MiB para rechazar
  peticiones excesivas antes de enviarlas a la API; CI valida el Caddyfile.
- **Local, hecho:** CI usa dependencias bloqueadas y Ruff, aplica migraciones
  Alembic contra PostgreSQL 17, comprueba que modelos y migraciones coincidan,
  ejecuta las pruebas de pedidos contra PostgreSQL y hace un ciclo de backup y
  restauración cifrados. La ejecución actual está en los checks del
  [PR #6](https://github.com/lra-cloud-ops/bdp-ai-phone-orders/pull/6).
- **Local, hecho:** workflows de seguridad para análisis de código CodeQL,
  secretos en el historial y archivos actuales, dependencias Python e imagen
  Docker (Trivy bloquea HIGH/CRITICAL). Se ejecutan en PR y semanalmente para
  seguridad; CodeQL, Gitleaks, pip-audit y Trivy pasaron en los checks actuales
  del [PR #6](https://github.com/lra-cloud-ops/bdp-ai-phone-orders/pull/6).
- **Pendiente:** revisar y actualizar periódicamente los digests de imágenes,
  `uv` y dependencias bloqueadas para recibir parches de seguridad.
- **Pendiente:** elegir y aprobar el entorno de producción: la receta Compose
  actual opera PostgreSQL en un único servidor; usar PostgreSQL gestionado
  requiere una configuración de despliegue separada con `DATABASE_URL` y
  validación TLS. Faltan TLS/DNS aprobados, política cifrada de backups y
  restauraciones ensayadas. Los scripts de backup/restauración con age pasan
  CI; falta acordar rollback y recuperación, configurar el remoto offsite,
  credenciales, alertas, cron y ejecutar un simulacro en el entorno elegido.
- **Pendiente:** exigir checks y revisión antes de integrar cambios en `main`.
  GitHub devolvió `403` al consultar la protección de rama: el plan actual exige
  GitHub Pro o hacer público el repositorio. No se ha cambiado el plan ni la
  visibilidad del repositorio.
- **Pendiente:** definir gestión/rotación de secretos, límites de acceso a la API,
  rate limiting y política de retención de datos personales.

## P1: integración y calidad de entrega

- **Pendiente de especificación:** implementar `app/integrations/bdp.py` contra
  el contrato real de BDP. La evidencia pública apunta a WebLink REST API en
  BDP NET, pero no se dispone de esquema técnico oficial, sandbox ni acceso.
  Acordar producto/versión/licencia, autenticación, operaciones, reintentos,
  idempotencia, límites y comportamiento ante fallos. El análisis y las pruebas
  de aceptación pendientes están en
  [descubrimiento BDP](bdp-integration-discovery.md); los módulos vacíos no
  sustituyen una integración de producción.
- **Local, hecho:** validar `X-Retell-Signature` usando el cuerpo crudo, la
  `RETELL_API_KEY` y una ventana de cinco minutos. La ruta falla cerrada con
  `501` sin crear pedidos hasta que se especifique y pruebe el mapeo del evento
  Retell al modelo interno. No conectar a tráfico real todavía.
- **Local, hecho:** los esquemas de entrada rechazan campos desconocidos y
  normalizan espacios en campos de texto; así una diferencia entre el payload
  de un cliente y el contrato declarado produce `422` en vez de perder datos
  silenciosamente. Hay pruebas de API para estos casos.
- **Pendiente de validación externa:** confirmar el mapeo de campos, eventos
  requeridos, reintentos y garantías de entrega en el entorno de la cuenta.
- **Local, hecho:** CI para dependencias bloqueadas, Ruff, paridad de migraciones
  y pruebas contra PostgreSQL; la ejecución remota está en los checks del
  [PR #6](https://github.com/lra-cloud-ops/bdp-ai-phone-orders/pull/6). Falta
  acordar publicación de artefactos y rollback.
- **Local, hecho:** documentar ejecución, configuración, API, arquitectura y
  límites actuales. La documentación de arquitectura identifica el despliegue
  de un solo servidor y el estado real de la ruta Retell.

## P2: escalabilidad y operación del servicio

- **Pendiente:** acordar aislamiento multi-restaurante, autorización por recurso
  y paginación estable antes de exponer pedidos a clientes múltiples.
- **Pendiente:** definir métricas, logs estructurados, trazas, alertas y un
  identificador de correlación que no exponga datos personales.
- **Pendiente:** revisar índices, retención, migración de datos heredados y
  estrategia de concurrencia con volúmenes representativos.
- **Pendiente:** establecer SLO, carga esperada, pruebas de carga y objetivos de
  recuperación (RPO/RTO).

## Criterio de salida

No considerar listo para producción hasta que P0 y P1 estén resueltos, los
contratos de BDP y Retell estén probados contra sus entornos, haya restauración
verificada de datos, y el despliegue/rollback y la política de privacidad estén
aprobados por el responsable del servicio.
