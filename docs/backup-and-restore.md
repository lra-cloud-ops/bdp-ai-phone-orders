# Backup y restauración

El repositorio incluye un backup diario de PostgreSQL, cifrado con age y
copiado a un prefijo remoto dedicado mediante rclone. El script comprueba el
checksum del objeto remoto antes de aplicar la retención. La copia local y la
remota usan permisos restrictivos. El archivo de identidad age debe guardarse
fuera del host de aplicación siempre que sea posible.

El repositorio no configura el almacenamiento remoto, sus credenciales, el
destino de alertas ni el host de backup. Hasta provisionar esos valores e
instalar el cron, no hay backups automáticos activos y el servicio no está
preparado para producción.

## Configuración operativa

Provisiona `/etc/bdp-ai-phone-orders/backup.env` con permisos `0600` y una
cuenta de servicio de rclone limitada al directorio de backup:

```sh
BACKUP_AGE_RECIPIENT=age1...
BACKUP_REMOTE=remote:bdp-ai-phone-orders/database
BACKUP_RETENTION_DAYS=30
BACKUP_LOCAL_DIR=/var/backups/bdp-ai-phone-orders
BACKUP_ALERT_WEBHOOK=https://your-approved-alert-ingress/
BDP_PROJECT_DIR=/opt/bdp-ai-phone-orders
```

Mantén la identidad privada de age, la configuración de rclone y la URL de
alerta fuera del repositorio. Provisiona `age`, `rclone`, `curl`, `python3`,
los clientes PostgreSQL y Docker Compose en el host. Instala
`deploy/bdp-backup.cron` como `/etc/cron.d/bdp-ai-phone-orders-backup` tras
comprobar el directorio real del proyecto. El alerta por webhook es un aviso de
mejor esfuerzo; monitoriza también la ausencia del registro diario de éxito.

El script soporta dos fuentes de PostgreSQL:

- `docker compose exec db pg_dump` como opción predeterminada del servidor;
- `BACKUP_DATABASE_URL` para automatización conectada directamente a PostgreSQL.
  La URL permanece en el entorno del proceso y no aparece en los argumentos de
  `pg_dump`.

Backup manual (requiere variables de entorno y herramientas anteriores):

```sh
scripts/backup-db.sh
```

## Restauración

Restaura solo en una base nueva y aislada. El nombre debe terminar en
`_recovery`, el destino debe estar vacío y se requiere confirmación explícita.
El script comprueba el checksum, valida el archivo cifrado y restaura en una
transacción. La URL de recuperación se lee del entorno y se convierte en un
archivo libpq temporal con permisos `0600`; no se pasa como argumento a
`psql` ni a `pg_restore`. Los backups cubren una base individual, no roles ni
configuración global del servidor; provisiona el usuario y permisos necesarios
en el destino antes del simulacro.

Al recuperar una copia offsite, descarga tanto el archivo `.dump.age` como su
archivo `.dump.age.sha256` adyacente y mantenlos en el mismo directorio antes
de ejecutar el restore.

```sh
BACKUP_AGE_IDENTITY=/secure/path/backup-identity.txt \
RECOVERY_DATABASE_URL='postgresql://recovery-user@recovery-host/bdp_orders_recovery?sslmode=verify-full' \
CONFIRM_NEW_RECOVERY_DATABASE=YES \
  scripts/restore-to-new-db.sh /secure/path/backup.dump.age
```

Tras restaurar, comprueba la revisión de Alembic, conteos de filas, constraints,
estado de readiness y lecturas representativas. Registra la duración y la
ventana real de pérdida de datos del simulacro. El RPO, RTO, retención y
frecuencia deben aprobarse según el negocio; este cron diario no implica que
se haya aceptado un RPO de 24 horas.

CI ejecuta un ciclo cifrado de backup/restauración contra PostgreSQL efímero y
un destino local de prueba. Esto comprueba el mecanismo, no la infraestructura
offsite, la alerta, las credenciales de producción ni un simulacro de
recuperación del servicio desplegado.
