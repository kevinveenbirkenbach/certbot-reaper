import argparse
import sys

from certreap.core import (
    CERT_DIR,
    EXIT_MISSING_BINARY,
    NGINX_CONF_DIR,
    MissingBinaryError,
    get_all_domains_from_nginx_configs,
    iter_unused_certificates,
    revoke_and_delete_certificate,
)


def build_parser():
    """Return the argument parser for the certreap command."""
    parser = argparse.ArgumentParser(
        description="Remove and revoke unused Let's Encrypt certificates."
    )
    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Force deletion without confirmation.",
    )
    parser.add_argument(
        "--cert-dir",
        default=CERT_DIR,
        help=f"Directory holding the live certificates (default: {CERT_DIR}).",
    )
    parser.add_argument(
        "--nginx-conf-dir",
        default=NGINX_CONF_DIR,
        help=f"Root of the nginx configuration (default: {NGINX_CONF_DIR}).",
    )
    return parser


def main(argv=None):
    """Revoke and delete certificates that no nginx configuration references.

    Args:
        argv: Argument list, defaults to sys.argv[1:].

    Returns:
        Process exit code.
    """
    args = build_parser().parse_args(argv)

    used_domains = get_all_domains_from_nginx_configs(args.nginx_conf_dir)

    try:
        for cert_name, domains in iter_unused_certificates(args.cert_dir, used_domains):
            print(f"Unused certificate: {cert_name} ({', '.join(domains)})")

            if args.force:
                revoke_and_delete_certificate(cert_name, args.cert_dir)
                continue

            answer = input("Do you want to revoke and delete this certificate? [y/N]: ")
            if answer.strip().lower() == "y":
                revoke_and_delete_certificate(cert_name, args.cert_dir)
            else:
                print("Skipped.")
    except MissingBinaryError as error:
        print(f"Error: {error}", file=sys.stderr)
        return EXIT_MISSING_BINARY

    return 0
