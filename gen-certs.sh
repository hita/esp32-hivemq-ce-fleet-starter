#!/usr/bin/env bash
# Self-signed server certificate for HiveMQ CE (TLS listener) and its clients.
# Usage: bash gen-certs.sh <broker IP or DNS name>
#        KEYSTORE_PASSWORD=... bash gen-certs.sh mqtt.example.com   (match it in config/config.xml)
set -euo pipefail

HOST="${1:?usage: gen-certs.sh <broker IP or DNS name>}"
CERT_DIR="./certs"
PASSWORD="${KEYSTORE_PASSWORD:-changeit}"

if [[ "$HOST" =~ ^[0-9.]+$ ]]; then SAN="IP:${HOST}"; else SAN="DNS:${HOST}"; fi

mkdir -p "$CERT_DIR"

openssl req -x509 -newkey rsa:4096 -sha256 -days 825 -nodes \
  -keyout "$CERT_DIR/server.key" -out "$CERT_DIR/server.crt" \
  -subj "/CN=${HOST}" -addext "subjectAltName=${SAN}"

# PKCS12 is read natively by HiveMQ: no JKS/keytool step needed.
openssl pkcs12 -export -in "$CERT_DIR/server.crt" -inkey "$CERT_DIR/server.key" \
  -out "$CERT_DIR/hivemq.p12" -name hivemq -passout "pass:${PASSWORD}"

cp "$CERT_DIR/server.crt" "$CERT_DIR/ca_cert.pem"

# The hivemq-ce container runs as UID 10000. Root-owned 0600 files are unreadable to it,
# and the broker reports that as "Cannot find KeyStore", not as a permission error.
chmod 644 "$CERT_DIR/hivemq.p12" "$CERT_DIR/ca_cert.pem"
chmod 600 "$CERT_DIR/server.key"

echo "certs/hivemq.p12  -> mounted into the broker"
echo "certs/ca_cert.pem -> paste into esp32/src/secrets.h, pass to the Python tools with --cafile"
