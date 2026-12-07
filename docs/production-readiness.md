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
- **Pendiente:** elegir entorno de producción, provisionar PostgreSQL gestionado,
  TLS, copias de seguridad cifradas y restauraciones ensayadas. No hay receta de
  despliegue ni política de recuperación acordadas.
- **Pendiente:** definir gestión/rotación de secretos, límites de acceso a la API,
  rate limiting y política de retención de datos personales.

## P1: integración y calidad de entrega

- **Pendiente de especificación:** implementar `app/integrations/bdp.py` contra
  el contrato real de BDP. Acordar autenticación, operaciones soportadas,
  reintentos, idempotencia, límites y comportamiento ante fallos; el mock actual
  no sustituye una integración de producción.
- **Pendiente de validación externa:** confirmar con Retell el formato real del
  webhook, autenticación, firma, reintentos y garantías de entrega. La ruta
  actual acepta el esquema interno y un token compartido.
- **Pendiente:** añadir CI para dependencias bloqueadas, pruebas, Ruff y revisión
  de migraciones; acordar publicación de artefactos y proceso de rollback.
- **Local, hecho:** documentar ejecución, configuración, API, arquitectura y
  límites actuales.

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
