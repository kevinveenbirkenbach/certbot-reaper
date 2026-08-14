import unittest
from unittest import mock

from certreap.cli import main


class TestMain(unittest.TestCase):
    def _run(self, argv, unused, answer=None):
        with (
            mock.patch(
                "certreap.cli.get_all_domains_from_nginx_configs", return_value=set()
            ),
            mock.patch("certreap.cli.iter_unused_certificates", return_value=unused),
            mock.patch("certreap.cli.revoke_and_delete_certificate") as revoke,
            mock.patch("builtins.input", return_value=answer or ""),
        ):
            exit_code = main(argv)
        return exit_code, revoke

    def test_force_revokes_without_asking(self):
        exit_code, revoke = self._run(
            ["--force", "--cert-dir", "/certs"], [("stale", ["stale.example.com"])]
        )

        revoke.assert_called_once_with("stale", "/certs")
        self.assertEqual(exit_code, 0)

    def test_declined_confirmation_keeps_the_certificate(self):
        exit_code, revoke = self._run(
            ["--cert-dir", "/certs"], [("stale", ["stale.example.com"])], answer="n"
        )

        revoke.assert_not_called()
        self.assertEqual(exit_code, 0)

    def test_accepted_confirmation_revokes(self):
        exit_code, revoke = self._run(
            ["--cert-dir", "/certs"], [("stale", ["stale.example.com"])], answer="Y"
        )

        revoke.assert_called_once_with("stale", "/certs")
        self.assertEqual(exit_code, 0)

    def test_nothing_unused_revokes_nothing(self):
        exit_code, revoke = self._run(["--force"], [])

        revoke.assert_not_called()
        self.assertEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main()
