#!/bin/bash
set -eu

mkdir -p /tmp/nginx/client_body /tmp/nginx/proxy /tmp/nginx/fastcgi /tmp/nginx/uwsgi /tmp/nginx/scgi

uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log &
backend_pid=$!

nginx -g 'daemon off;' &
nginx_pid=$!

terminate() {
    kill -TERM "$backend_pid" "$nginx_pid" 2>/dev/null || true
}
trap terminate TERM INT

if wait -n "$backend_pid" "$nginx_pid"; then
    status=0
else
    status=$?
fi

terminate
wait "$backend_pid" 2>/dev/null || true
wait "$nginx_pid" 2>/dev/null || true
exit "$status"
