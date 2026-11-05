#!/bin/bash
# Installs Microsoft "ODBC Driver 18 for SQL Server" (required on Linux to reach the branch SQL servers).
# Run with sudo. Uses Microsoft's official repositories; read https://learn.microsoft.com/sql/connect/odbc/linux-mac/installing-the-microsoft-odbc-driver-for-sql-server
set -e
. /etc/os-release
case "$ID $ID_LIKE" in
  *debian*|*ubuntu*)
    apt-get update && apt-get install -y curl gnupg
    curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg
    echo "deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/${ID}/${VERSION_ID}/prod ${VERSION_CODENAME} main" > /etc/apt/sources.list.d/mssql-release.list
    apt-get update && ACCEPT_EULA=Y apt-get install -y msodbcsql18 ;;
  *fedora*|*rhel*|*centos*)
    if [ "$ID" = fedora ]; then REPO="https://packages.microsoft.com/config/rhel/9/prod.repo"; else REPO="https://packages.microsoft.com/config/rhel/${VERSION_ID%%.*}/prod.repo"; fi
    curl -fsSL "$REPO" -o /etc/yum.repos.d/mssql-release.repo
    ACCEPT_EULA=Y dnf install -y msodbcsql18 ;;
  *) echo "Unsupported distribution: install msodbcsql18 manually."; exit 1 ;;
esac
echo "Installed. Check with:  odbcinst -q -d"
