#!/bin/sh
set -e

if [ ! -f /etc/nginx/certs/cert.pem ] || [ ! -f /etc/nginx/certs/key.pem ]; then
    echo "🔐 Installing openssl..."
    apk add --no-cache openssl > /dev/null 2>&1
    echo "🔐 Generating self-signed certificate..."
    openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
        -keyout /etc/nginx/certs/key.pem \
        -out /etc/nginx/certs/cert.pem \
        -subj '/CN=Code Pilot'
    chmod 600 /etc/nginx/certs/key.pem
    echo "✅ Certificate ready."
fi

exec nginx -g 'daemon off;'
