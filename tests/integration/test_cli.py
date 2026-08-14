import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

OPENSSL_STUB = '#!/bin/sh\necho "    DNS:stale.example.com"\n'
CERTBOT_STUB = "#!/bin/sh\nexit 0\n"


def write_stub(directory, name, body):
    """Write an executable shell stub into directory."""
    path = os.path.join(directory, name)
    with open(path, "w") as handle:
        handle.write(body)
    os.chmod(path, 0o755)
    return path


def run_cli(*args, path_prefix, isolated_path=False):
    """Run 'python -m certreap' with stubbed openssl/certbot on PATH.

    Args:
        args: Command line arguments for the CLI.
        path_prefix: Directory holding the stubs.
        isolated_path: Use only path_prefix as PATH, hiding the real binaries.
    """
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC_DIR)
    if isolated_path:
        env["PATH"] = str(path_prefix)
    else:
        env["PATH"] = f"{path_prefix}{os.pathsep}{env['PATH']}"
    return subprocess.run(
        [sys.executable, "-m", "certreap", *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


class TestCli(unittest.TestCase):
    def test_help_exits_zero(self):
        with tempfile.TemporaryDirectory() as stub_dir:
            result = run_cli("--help", path_prefix=stub_dir)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("unused Let's Encrypt certificates", result.stdout)

    def test_force_revokes_and_deletes_an_unreferenced_certificate(self):
        with (
            tempfile.TemporaryDirectory() as stub_dir,
            tempfile.TemporaryDirectory() as cert_dir,
            tempfile.TemporaryDirectory() as conf_dir,
        ):
            write_stub(stub_dir, "openssl", OPENSSL_STUB)
            write_stub(stub_dir, "certbot", CERTBOT_STUB)
            cert_path = os.path.join(cert_dir, "stale")
            os.mkdir(cert_path)

            result = run_cli(
                "--force",
                "--cert-dir",
                cert_dir,
                "--nginx-conf-dir",
                conf_dir,
                path_prefix=stub_dir,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Unused certificate: stale", result.stdout)
            self.assertFalse(os.path.exists(cert_path))

    def test_missing_openssl_fails_cleanly(self):
        with (
            tempfile.TemporaryDirectory() as stub_dir,
            tempfile.TemporaryDirectory() as cert_dir,
            tempfile.TemporaryDirectory() as conf_dir,
        ):
            os.mkdir(os.path.join(cert_dir, "stale"))

            result = run_cli(
                "--force",
                "--cert-dir",
                cert_dir,
                "--nginx-conf-dir",
                conf_dir,
                path_prefix=stub_dir,
                isolated_path=True,
            )

            self.assertEqual(result.returncode, 127)
            self.assertIn("required command 'openssl' is not installed", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_missing_certbot_fails_cleanly(self):
        with (
            tempfile.TemporaryDirectory() as stub_dir,
            tempfile.TemporaryDirectory() as cert_dir,
            tempfile.TemporaryDirectory() as conf_dir,
        ):
            write_stub(stub_dir, "openssl", OPENSSL_STUB)
            cert_path = os.path.join(cert_dir, "stale")
            os.mkdir(cert_path)

            result = run_cli(
                "--force",
                "--cert-dir",
                cert_dir,
                "--nginx-conf-dir",
                conf_dir,
                path_prefix=stub_dir,
                isolated_path=True,
            )

            self.assertEqual(result.returncode, 127)
            self.assertIn("required command 'certbot' is not installed", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertTrue(os.path.exists(cert_path), "cert deleted despite failure")

    def test_certificate_referenced_by_nginx_is_kept(self):
        with (
            tempfile.TemporaryDirectory() as stub_dir,
            tempfile.TemporaryDirectory() as cert_dir,
            tempfile.TemporaryDirectory() as conf_dir,
        ):
            write_stub(stub_dir, "openssl", OPENSSL_STUB)
            write_stub(stub_dir, "certbot", CERTBOT_STUB)
            cert_path = os.path.join(cert_dir, "stale")
            os.mkdir(cert_path)
            with open(os.path.join(conf_dir, "site.conf"), "w") as handle:
                handle.write("server_name stale.example.com;")

            result = run_cli(
                "--force",
                "--cert-dir",
                cert_dir,
                "--nginx-conf-dir",
                conf_dir,
                path_prefix=stub_dir,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("Unused certificate", result.stdout)
            self.assertTrue(os.path.exists(cert_path))


if __name__ == "__main__":
    unittest.main()
