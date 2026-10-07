"""
Central configuration for SysAdmin-Copilot MCP server.

All security relevant values live here so they can be changed without touching tool
or policy logic. Values are loaded from environment variables (or defaults) following 
the deny-by-default principle.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv() # Load .env file if present.

# Target container allow-list. Only these container names/IDs may ever be targeted.
ALLOWED_TARGET_CONTAINERS: set[str] = set(
    os.getenv("ALLOWED_TARGET_CONTAINERS", "sysadmin-sandbox").split(",")
)

# Approved path roots inside the container. Any path that resolves outside these roots is rejected.
APPROVED_PATH_ROOTS: list[str] = [
    p.strip()
    for p in os.getenv(
        "APPROVED_PATH_ROOTS",
        "/var/www,/etc/apache2,/etc/mysql,/var/log,/tmp,/etc/php"
    ).split(",")
]

# Binary allow list for the bounded execution tool.
ALLOWED_BINARIES: set[str] = {
    "ls", "stat", "readlink", "cat", "grep", "tail",
    "chmod", "chown", "curl", "systemctl", "service",
    "apache2ctl", "a2ensite", "a2dissite",
}

# Resource limits.
DEFAULT_TIMEOUT_SEC: float = float(os.getenv("DEFAULT_TIMEOUT_SEC", "5"))
MAX_LOG_LINES: int = int(os.getenv("MAX_LOG_LINES", "50"))
MAX_STDOUT_BYTES: int = int(os.getenv("MAX_STDOUT_BYTES", "65536"))
MAX_STDERR_BYTES: int = int(os.getenv("MAX_STDERR_BYTES", "65536"))

# Audit logging.
AUDIT_DIR: Path = Path(os.getenv("AUDIT_DIR", "./audit_logs"))
AUDIT_DIR.mkdir(parents=True, exist_ok=True)

# Services & ports that may be queried / verified.
ALLOWED_SERVICES: set[str] = {"apache2", "httpd", "mariadb", "mysql", "php-fpm"}
ALLOWED_PORTS: set[int] = {80, 443, 3306}