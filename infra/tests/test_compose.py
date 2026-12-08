# ruff: noqa: PT009
# Infra checks deliberately use stdlib unittest, without the API pytest environment.
"""Docker Compose contract checks; no daemon, provider calls or production secrets."""

import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCKER = os.environ.get("VG_TEST_DOCKER") or shutil.which("docker")
FIXTURE_API_IMAGE = "ghcr.io/dorochka77/videograph/api@sha256:" + ("a" * 64)
FIXTURE_WEB_IMAGE = "ghcr.io/dorochka77/videograph/web@sha256:" + ("b" * 64)


def config(overrides: dict[str, str] | None = None) -> dict:
    if not DOCKER:
        raise RuntimeError("Docker CLI with Compose v2 is required")
    env = {
        key: value for key, value in os.environ.items() if key in ("PATH", "HOME", "DOCKER_CONFIG")
    }
    env.update(
        {
            "SECRET_KEY": "a" * 64,
            "POSTGRES_PASSWORD": "fixture-db-password",
            "ADMIN_PASSWORD": "fixture-admin-password-16",
            "S3_ENDPOINT": "https://s3.ru1.storage.beget.cloud",
            "S3_BUCKET": "fixture-media",
            "S3_ACCESS_KEY": "fixture-access",
            "S3_SECRET_KEY": "fixture-secret",
            "BACKUP_S3_ENDPOINT": "https://s3.ru1.storage.beget.cloud",
            "BACKUP_S3_BUCKET": "fixture-backups",
            "BACKUP_S3_ACCESS_KEY": "fixture-backup-access",
            "BACKUP_S3_SECRET_KEY": "fixture-backup-secret",
            "SMTP_USER": "no-reply@myfacevideo.ru",
            "SMTP_PASSWORD": "fixture-smtp-password",
            "ROUTERAI_API_KEY": "fixture-routerai-key",
            "ROBOKASSA_MERCHANT_LOGIN": "fixture-shop",
            "ROBOKASSA_PASSWORD1": "fixture-pass1",
            "ROBOKASSA_PASSWORD2": "fixture-pass2",
            "VG_API_IMAGE": FIXTURE_API_IMAGE,
            "VG_WEB_IMAGE": FIXTURE_WEB_IMAGE,
        }
    )
    env.update(overrides or {})
    command = [
        DOCKER,
        "compose",
        "--env-file",
        str(ROOT / ".env.example"),
        "-f",
        str(ROOT / "infra" / "compose.yaml"),
        "config",
        "--format",
        "json",
    ]
    result = subprocess.run(  # noqa: S603 - fixed local test executables and argument arrays
        command, cwd=ROOT, env=env, capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


class ComposeContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.stack = config()["services"]

    def test_backend_processes_share_the_same_configuration(self) -> None:
        for service in ("worker", "scheduler", "migrate"):
            self.assertEqual(self.stack["api"]["environment"], self.stack[service]["environment"])

    def test_production_defaults_and_secrets_reach_the_processes(self) -> None:
        expected = {
            "VG_ENVIRONMENT": "production",
            "VG_PUBLIC_URL": "https://myfacevideo.ru",
            "VG_ROBOKASSA_MERCHANT_LOGIN": "fixture-shop",
            "VG_ROBOKASSA_PASSWORD1": "fixture-pass1",
            "VG_ROBOKASSA_PASSWORD2": "fixture-pass2",
            "VG_GENERATION_PROVIDER": "routerai",
            "VG_GENERATION_MAX_PARALLEL": "0",
            "VG_S3_ENDPOINT_URL": "https://s3.ru1.storage.beget.cloud",
            "VG_S3_BUCKET": "fixture-media",
            "VG_SMTP_HOST": "smtp.beget.com",
            "VG_SMTP_PORT": "465",
            "VG_SMTP_SECURITY": "ssl",
            "VG_MAIL_FROM": "myfacevideo <no-reply@myfacevideo.ru>",
        }
        for service in ("api", "worker", "scheduler", "migrate"):
            for key, value in expected.items():
                self.assertEqual(self.stack[service]["environment"][key], value)
            self.assertIn("VG_ROBOKASSA_TEST_MODE", self.stack[service]["environment"])
            self.assertNotIn("VG_PAYMENT_PROVIDER", self.stack[service]["environment"])

    def test_razbor_has_own_single_process_queue(self) -> None:
        razbor = self.stack["worker-razbor"]["command"]
        self.assertIn("razbor", razbor)
        self.assertEqual(razbor[razbor.index("-c") + 1], "1")
        main = self.stack["worker"]["command"]
        self.assertEqual(main[main.index("-Q") + 1], "celery")

    def test_worker_scaling_does_not_duplicate_beat(self) -> None:
        self.assertNotIn("--beat", self.stack["worker"]["command"])
        self.assertIn("beat", self.stack["scheduler"]["command"])
        self.assertEqual(self.stack["worker"]["stop_grace_period"], "3m30s")

    def test_processes_wait_for_migrations_and_redis(self) -> None:
        for name in ("api", "worker", "scheduler"):
            deps = self.stack[name]["depends_on"]
            self.assertEqual(deps["migrate"]["condition"], "service_completed_successfully")
            self.assertEqual(deps["redis"]["condition"], "service_healthy")

    def test_databases_and_application_ports_are_not_published(self) -> None:
        for name in ("postgres", "redis", "api", "web", "worker", "scheduler"):
            self.assertFalse(self.stack[name].get("ports"))

    def test_no_local_dev_services_exist(self) -> None:
        self.assertNotIn("s3", self.stack)
        self.assertNotIn("mailpit", self.stack)
        self.assertFalse((ROOT / "compose.prod.yaml").exists())
        self.assertFalse((ROOT / "infra" / "caddy" / "Caddyfile.prod").exists())

    def test_ready_checks_and_redis_durability_are_configured(self) -> None:
        self.assertIn("/api/health/ready", " ".join(self.stack["api"]["healthcheck"]["test"]))
        for name in ("worker", "scheduler", "web", "postgres", "redis"):
            self.assertTrue(self.stack[name].get("healthcheck"))
        command = self.stack["redis"]["command"]
        self.assertEqual(command[command.index("--appendonly") + 1], "yes")
        self.assertEqual(command[command.index("--maxmemory-policy") + 1], "noeviction")
        self.assertTrue(self.stack["redis"]["volumes"])

    def test_all_continuous_server_services_restart(self) -> None:
        for name in ("postgres", "redis", "api", "worker", "scheduler", "web", "caddy"):
            self.assertEqual(self.stack[name]["restart"], "unless-stopped")
        self.assertEqual(self.stack["migrate"]["restart"], "no")

    def test_production_https_ports_and_caddy_state_are_configured(self) -> None:
        ports = {(p["published"], p.get("protocol", "tcp")) for p in self.stack["caddy"]["ports"]}
        self.assertIn(("80", "tcp"), ports)
        self.assertIn(("443", "tcp"), ports)
        self.assertIn(("443", "udp"), ports)
        mounts = {v["target"] for v in self.stack["caddy"]["volumes"]}
        for volume in self.stack["caddy"]["volumes"]:
            if volume.get("type") == "bind":
                self.assertTrue(Path(volume["source"]).is_file(), volume["source"])
        self.assertIn("/data", mounts)
        self.assertIn("/config", mounts)

    def test_s3_names_come_from_env_without_invented_defaults(self) -> None:
        stack = config(
            {
                "S3_ENDPOINT": "https://storage.example.test",
                "S3_BUCKET": "artur-media",
                "BACKUP_S3_ENDPOINT": "https://backup.example.test",
                "BACKUP_S3_BUCKET": "artur-backups",
            }
        )["services"]
        env = stack["api"]["environment"]
        self.assertEqual(env["VG_S3_ENDPOINT_URL"], "https://storage.example.test")
        self.assertEqual(env["VG_S3_PUBLIC_ENDPOINT_URL"], "https://storage.example.test")
        self.assertEqual(env["VG_S3_BUCKET"], "artur-media")
        self.assertNotEqual(env["VG_S3_BUCKET"], "myfacevideo-media")
        environment = subprocess.run(
            [
                DOCKER,
                "compose",
                "--env-file",
                str(ROOT / ".env.example"),
                "-f",
                str(ROOT / "infra" / "compose.yaml"),
                "config",
                "--environment",
            ],
            cwd=ROOT,
            env={
                key: value
                for key, value in os.environ.items()
                if key in ("PATH", "HOME", "DOCKER_CONFIG")
            }
            | {
                "SECRET_KEY": "a" * 64,
                "POSTGRES_PASSWORD": "fixture-db-password",
                "ADMIN_PASSWORD": "fixture-admin-password-16",
                "S3_ENDPOINT": "https://storage.example.test",
                "S3_BUCKET": "artur-media",
                "S3_ACCESS_KEY": "fixture-access",
                "S3_SECRET_KEY": "fixture-secret",
                "BACKUP_S3_ENDPOINT": "https://backup.example.test",
                "BACKUP_S3_BUCKET": "artur-backups",
                "BACKUP_S3_ACCESS_KEY": "fixture-backup-access",
                "BACKUP_S3_SECRET_KEY": "fixture-backup-secret",
                "SMTP_USER": "no-reply@myfacevideo.ru",
                "SMTP_PASSWORD": "fixture-smtp-password",
                "ROUTERAI_API_KEY": "fixture-routerai-key",
                "ROBOKASSA_MERCHANT_LOGIN": "fixture-shop",
                "ROBOKASSA_PASSWORD1": "fixture-pass1",
            "ROBOKASSA_PASSWORD2": "fixture-pass2",
                "VG_API_IMAGE": FIXTURE_API_IMAGE,
                "VG_WEB_IMAGE": FIXTURE_WEB_IMAGE,
            },
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertIn("BACKUP_S3_BUCKET=artur-backups", environment)
        self.assertIn("BACKUP_S3_ENDPOINT=https://backup.example.test", environment)
        self.assertNotIn("myfacevideo-backups", environment)

    def test_application_images_are_pinned_and_not_built_on_the_server(self) -> None:
        for name in ("api", "worker", "scheduler", "migrate"):
            self.assertNotIn("build", self.stack[name])
            self.assertEqual(self.stack[name]["image"], FIXTURE_API_IMAGE)
        self.assertNotIn("build", self.stack["web"])
        self.assertEqual(self.stack["web"]["image"], FIXTURE_WEB_IMAGE)

    def test_secret_files_cannot_enter_build_contexts(self) -> None:
        for app in ("backend", "frontend"):
            rules = (ROOT / app / ".dockerignore").read_text().splitlines()
            for rule in (".env", ".env.*", "*.pem", "*.key"):
                self.assertIn(rule, rules)


if __name__ == "__main__":
    unittest.main()
