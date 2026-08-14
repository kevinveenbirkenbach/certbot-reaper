import os
import subprocess
import tempfile
import unittest
from unittest import mock

from certreap.core import (
    REQUIRED_BINARIES,
    MissingBinaryError,
    find_domains_in_text,
    get_all_domains_from_nginx_configs,
    get_cert_domains,
    iter_unused_certificates,
    revoke_and_delete_certificate,
)

OPENSSL_OUTPUT = "X509v3 Subject Alternative Name:\n DNS:a.example, DNS:b.example\n"


class TestFindDomainsInText(unittest.TestCase):
    def test_finds_multi_label_domains(self):
        found = find_domains_in_text("server_name a.example.com b.example.org;")

        self.assertEqual(found, {"a.example.com", "b.example.org"})

    def test_ignores_bare_words(self):
        self.assertEqual(find_domains_in_text("listen 443 ssl;"), set())


class TestGetAllDomainsFromNginxConfigs(unittest.TestCase):
    def test_reads_only_conf_files_recursively(self):
        with tempfile.TemporaryDirectory() as base:
            nested = os.path.join(base, "sites")
            os.mkdir(nested)
            with open(os.path.join(nested, "a.conf"), "w") as handle:
                handle.write("server_name kept.example.com;")
            with open(os.path.join(base, "ignored.txt"), "w") as handle:
                handle.write("server_name skipped.example.com;")

            domains = get_all_domains_from_nginx_configs(base)

        self.assertEqual(domains, {"kept.example.com"})

    def test_missing_directory_yields_empty_set(self):
        self.assertEqual(get_all_domains_from_nginx_configs("/nonexistent"), set())


class TestGetCertDomains(unittest.TestCase):
    def test_extracts_dns_entries(self):
        with mock.patch("certreap.core.subprocess.check_output") as check_output:
            check_output.return_value = OPENSSL_OUTPUT.encode("utf-8")

            self.assertEqual(get_cert_domains("/certs/a"), ["a.example", "b.example"])

    def test_unreadable_certificate_yields_empty_list(self):
        with mock.patch("certreap.core.subprocess.check_output") as check_output:
            check_output.side_effect = subprocess.CalledProcessError(1, "openssl")

            self.assertEqual(get_cert_domains("/certs/a"), [])

    def test_missing_openssl_is_reported_instead_of_silently_skipping(self):
        with mock.patch("certreap.core.subprocess.check_output") as check_output:
            check_output.side_effect = FileNotFoundError

            with self.assertRaises(MissingBinaryError) as caught:
                get_cert_domains("/certs/a")

        self.assertEqual(caught.exception.binary, "openssl")


class TestRequiredBinaries(unittest.TestCase):
    def test_declares_every_external_command_the_package_calls(self):
        self.assertEqual(set(REQUIRED_BINARIES), {"openssl", "certbot"})

    def test_missing_certbot_is_reported(self):
        with tempfile.TemporaryDirectory() as base:
            os.mkdir(os.path.join(base, "stale"))

            with mock.patch("certreap.core.subprocess.run") as run:
                run.side_effect = FileNotFoundError

                with self.assertRaises(MissingBinaryError) as caught:
                    revoke_and_delete_certificate("stale", base)

        self.assertEqual(caught.exception.binary, "certbot")


class TestIterUnusedCertificates(unittest.TestCase):
    def _cert_dir(self, base, *names):
        for name in names:
            os.mkdir(os.path.join(base, name))
        return base

    def test_yields_certificates_without_a_live_domain(self):
        with tempfile.TemporaryDirectory() as base:
            self._cert_dir(base, "stale", "live")

            with mock.patch("certreap.core.get_cert_domains") as cert_domains:
                cert_domains.side_effect = lambda path: (
                    ["live.example.com"]
                    if path.endswith("live")
                    else ["stale.example.com"]
                )

                found = list(iter_unused_certificates(base, {"live.example.com"}))

        self.assertEqual(found, [("stale", ["stale.example.com"])])

    def test_skips_certificates_without_domains(self):
        with tempfile.TemporaryDirectory() as base:
            self._cert_dir(base, "empty")

            with mock.patch("certreap.core.get_cert_domains", return_value=[]):
                found = list(iter_unused_certificates(base, set()))

        self.assertEqual(found, [])

    def test_skips_plain_files(self):
        with tempfile.TemporaryDirectory() as base:
            with open(os.path.join(base, "README"), "w") as handle:
                handle.write("")

            with mock.patch("certreap.core.get_cert_domains") as cert_domains:
                found = list(iter_unused_certificates(base, set()))

            cert_domains.assert_not_called()

        self.assertEqual(found, [])


class TestRevokeAndDeleteCertificate(unittest.TestCase):
    def test_removes_the_directory_after_revoking(self):
        with tempfile.TemporaryDirectory() as base:
            cert_path = os.path.join(base, "stale")
            os.mkdir(cert_path)

            with mock.patch("certreap.core.subprocess.run") as run:
                revoke_and_delete_certificate("stale", base)

            self.assertEqual(run.call_args.args[0][:2], ["certbot", "revoke"])
            self.assertFalse(os.path.exists(cert_path))

    def test_failed_revoke_still_deletes(self):
        with tempfile.TemporaryDirectory() as base:
            cert_path = os.path.join(base, "stale")
            os.mkdir(cert_path)

            with mock.patch("certreap.core.subprocess.run") as run:
                run.side_effect = subprocess.CalledProcessError(1, "certbot")
                revoke_and_delete_certificate("stale", base)

            self.assertFalse(os.path.exists(cert_path))


if __name__ == "__main__":
    unittest.main()
