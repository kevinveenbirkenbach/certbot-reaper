#!/bin/sh
set -eu

fail() {
    echo "FAIL: $1" >&2
    exit 1
}

make_cert() {
    mkdir -p "$1"
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 \
        -keyout "$1/privkey.pem" -out "$1/cert.pem" \
        -subj "/CN=$2" -addext "subjectAltName=DNS:$2" >/dev/null 2>&1
}

CERTREAP="$(command -v certreap)" || fail "certreap is not on PATH after install"
echo "ok: certreap installed at ${CERTREAP}"

case "${CERTREAP}" in
    /usr/local/bin/*) ;;
    *) fail "certreap resolved to ${CERTREAP}, outside the install prefix" ;;
esac
echo "ok: resolved from the installed package, not the source tree"

command -v openssl >/dev/null || fail "openssl is missing from the image"
command -v certbot >/dev/null || fail "certbot is missing from the image"
echo "ok: real openssl and certbot present"

certreap --help | grep -q "unused Let's Encrypt certificates" || fail "--help does not describe the tool"
echo "ok: --help"

mkdir -p /tmp/nginx
make_cert /tmp/certs/stale stale.example.com
make_cert /tmp/certs/live live.example.com
echo "server_name live.example.com;" >/tmp/nginx/site.conf

set +e
output="$(certreap --force --cert-dir /tmp/certs --nginx-conf-dir /tmp/nginx 2>&1)"
status=$?
set -e
[ "${status}" -eq 0 ] || fail "certreap exited ${status}, expected 0"
echo "${output}" | grep -q "Unused certificate: stale" || fail "the unused certificate was not detected"
echo "ok: real openssl SAN parsing detects the unused certificate"

if echo "${output}" | grep -q "Unused certificate: live"; then
    fail "the referenced certificate was treated as unused"
fi
[ -d /tmp/certs/live ] || fail "the referenced certificate directory was deleted"
echo "ok: a certificate referenced by nginx is kept"

echo "${output}" | grep -q "Failed to revoke certificate: stale" || fail "the real certbot failure was not reported"
[ ! -d /tmp/certs/stale ] || fail "the unused certificate directory survived"
echo "ok: real certbot rejects the self-signed cert, failure is reported, directory still removed"

make_cert /tmp/certs/declined declined.example.com

set +e
output="$(printf 'n\n' | certreap --cert-dir /tmp/certs --nginx-conf-dir /tmp/nginx 2>&1)"
status=$?
set -e
[ "${status}" -eq 0 ] || fail "the declined confirmation exited ${status}, expected 0"
echo "${output}" | grep -q "Skipped." || fail "the declined confirmation was not reported"
[ -d /tmp/certs/declined ] || fail "a declined certificate was deleted anyway"
echo "ok: answering no keeps the certificate"

set +e
output="$(printf 'y\n' | certreap --cert-dir /tmp/certs --nginx-conf-dir /tmp/nginx 2>&1)"
status=$?
set -e
[ "${status}" -eq 0 ] || fail "the accepted confirmation exited ${status}, expected 0"
[ ! -d /tmp/certs/declined ] || fail "an accepted certificate survived"
[ -d /tmp/certs/live ] || fail "the referenced certificate was removed in interactive mode"
echo "ok: answering yes revokes and deletes, the referenced certificate stays"

make_cert /tmp/certs/again again.example.com

set +e
output="$(env PATH=/nonexistent-bin "${CERTREAP}" --force --cert-dir /tmp/certs --nginx-conf-dir /tmp/nginx 2>&1)"
status=$?
set -e
[ "${status}" -eq 127 ] || fail "missing openssl exited ${status}, expected 127"
echo "${output}" | grep -q "required command 'openssl' is not installed" || fail "missing openssl message wrong"
if echo "${output}" | grep -q "Traceback"; then
    fail "missing openssl produced a traceback"
fi
[ -d /tmp/certs/again ] || fail "a certificate was deleted while openssl was missing"
echo "ok: missing openssl exits 127 and deletes nothing"

mkdir -p /tmp/onlyssl
ln -sf "$(command -v openssl)" /tmp/onlyssl/openssl

set +e
output="$(env PATH=/tmp/onlyssl "${CERTREAP}" --force --cert-dir /tmp/certs --nginx-conf-dir /tmp/nginx 2>&1)"
status=$?
set -e
[ "${status}" -eq 127 ] || fail "missing certbot exited ${status}, expected 127"
echo "${output}" | grep -q "required command 'certbot' is not installed" || fail "missing certbot message wrong"
[ -d /tmp/certs/again ] || fail "a certificate was deleted while certbot was missing"
echo "ok: missing certbot exits 127 and deletes nothing"

echo "ALL E2E CHECKS PASSED"
