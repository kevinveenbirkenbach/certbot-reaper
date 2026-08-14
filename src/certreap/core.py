import os
import re
import shutil
import subprocess

CERT_DIR = "/etc/letsencrypt/live"
NGINX_CONF_DIR = "/etc/nginx"

DOMAIN_PATTERN = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", re.IGNORECASE)
CERT_DNS_PATTERN = re.compile(r"DNS:([a-zA-Z0-9.-]+)")

REQUIRED_BINARIES = ("openssl", "certbot")
EXIT_MISSING_BINARY = 127


class MissingBinaryError(RuntimeError):
    """A required external command is not installed.

    Args:
        binary: Name of the missing executable.
    """

    def __init__(self, binary):
        super().__init__(f"required command '{binary}' is not installed")
        self.binary = binary


def find_domains_in_text(text):
    """Return the set of domain-like strings contained in text.

    Args:
        text: Arbitrary configuration text.
    """
    return set(DOMAIN_PATTERN.findall(text))


def get_all_domains_from_nginx_configs(conf_dir=NGINX_CONF_DIR):
    """Return every domain mentioned in the *.conf files below conf_dir.

    Args:
        conf_dir: Root of the nginx configuration tree.
    """
    domains = set()
    for root, _, files in os.walk(conf_dir):
        for name in files:
            if not name.endswith(".conf"):
                continue
            path = os.path.join(root, name)
            try:
                with open(path, encoding="utf-8") as handle:
                    domains.update(find_domains_in_text(handle.read()))
            except OSError as error:
                print(f"Warning: Failed to read {path}: {error}")
    return domains


def get_cert_domains(cert_path):
    """Return the DNS names listed in the certificate stored in cert_path.

    Args:
        cert_path: Directory holding a cert.pem file.
    """
    try:
        output = subprocess.check_output(
            [
                "openssl",
                "x509",
                "-in",
                os.path.join(cert_path, "cert.pem"),
                "-noout",
                "-text",
            ],
            stderr=subprocess.DEVNULL,
        ).decode("utf-8")
    except subprocess.CalledProcessError:
        return []
    except FileNotFoundError as error:
        raise MissingBinaryError("openssl") from error

    return CERT_DNS_PATTERN.findall(output)


def iter_unused_certificates(cert_dir, used_domains):
    """Yield (name, domains) for every certificate no longer referenced by nginx.

    Args:
        cert_dir: Directory holding the Let's Encrypt live certificates.
        used_domains: Domains currently referenced by the nginx configuration.
    """
    for cert_name in sorted(os.listdir(cert_dir)):
        cert_path = os.path.join(cert_dir, cert_name)
        if not os.path.isdir(cert_path):
            continue

        domains = get_cert_domains(cert_path)
        if not domains:
            continue

        if any(domain in used_domains for domain in domains):
            continue

        yield cert_name, domains


def revoke_and_delete_certificate(cert_name, cert_dir=CERT_DIR):
    """Revoke a certificate through certbot and remove its directory.

    Args:
        cert_name: Name of the certificate below cert_dir.
        cert_dir: Directory holding the Let's Encrypt live certificates.
    """
    cert_path = os.path.join(cert_dir, cert_name)

    print(f"Revoking certificate for {cert_name}...")
    try:
        subprocess.run(
            [
                "certbot",
                "revoke",
                "--cert-path",
                os.path.join(cert_path, "cert.pem"),
                "--non-interactive",
                "--quiet",
                "--delete-after-revoke",
            ],
            check=True,
        )
        print(f"Revoked certificate: {cert_name}")
    except subprocess.CalledProcessError:
        print(f"Failed to revoke certificate: {cert_name}")
    except FileNotFoundError as error:
        raise MissingBinaryError("certbot") from error

    print(f"Deleting directory {cert_path}...")
    try:
        shutil.rmtree(cert_path)
        print(f"Deleted certificate directory: {cert_path}")
    except OSError as error:
        print(f"Failed to delete {cert_path}: {error}")
