# ruff: noqa: PT009
# Infra checks deliberately use stdlib unittest, without the API pytest environment.
"""Contract and failure-path tests. Fake Docker never contacts a server."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHA = "a" * 40
OLD_SHA = "b" * 40
API_IMAGE = "ghcr.io/dorochka77/videograph/api@sha256:" + ("a" * 64)
WEB_IMAGE = "ghcr.io/dorochka77/videograph/web@sha256:" + ("b" * 64)


class DeployScriptsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.release = self.root / "releases" / SHA
        self.previous = self.root / "releases" / OLD_SHA
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.root / "shared").mkdir()
        (self.root / "tmp").mkdir()
        (self.root / "shared" / ".env").write_text(
            "BACKUP_LOCAL_ONLY=true\nGHCR_USERNAME=fixture-user\nGHCR_TOKEN=fixture-token\n"
        )
        for directory in (self.release, self.previous):
            (directory / "infra" / "deploy").mkdir(parents=True)
            for name in ("deploy.sh", "backup.sh"):
                shutil.copy2(
                    REPO / "infra" / "deploy" / name, directory / "infra" / "deploy" / name
                )
        (self.release / "image-digests.json").write_text(
            json.dumps({"git_sha": SHA, "api": API_IMAGE, "web": WEB_IMAGE}) + "\n"
        )
        (self.previous / "image-digests.json").write_text(
            json.dumps({"git_sha": OLD_SHA, "api": API_IMAGE, "web": WEB_IMAGE}) + "\n"
        )
        (self.root / "current").symlink_to(self.previous)
        self.calls = self.root / "calls.jsonl"
        fake = self.bin / "docker"
        fake.write_text(r"""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ['FAKE_CALLS'], 'a') as f:
    f.write(json.dumps(args) + '\n')
mode = os.environ.get('FAKE_MODE', '')
if 'compose' in args and os.environ.get('FAKE_REQUIRE_IMAGES'):
    if not os.environ.get('VG_API_IMAGE') or not os.environ.get('VG_WEB_IMAGE'):
        print('service "api" has neither an image nor a build context specified', file=sys.stderr)
        sys.exit(15)
    with open(os.environ['FAKE_CALLS'], 'a') as f:
        f.write(json.dumps(['images', os.environ['VG_API_IMAGE'], os.environ['VG_WEB_IMAGE']]) + '\n')
if 'config' in args and '--environment' in args:
    print('BACKUP_LOCAL_ONLY=' + os.environ.get('FAKE_LOCAL_ONLY', 'true'))
    if os.environ.get('FAKE_S3'):
        print('BACKUP_S3_ENDPOINT=https://s3.example.test')
        print('BACKUP_S3_BUCKET=fixture-bucket')
        print('BACKUP_S3_ACCESS_KEY=fixture-access-key')
        print('BACKUP_S3_SECRET_KEY=fixture-secret-value')
if args[:1] == ['run'] and os.environ.get('FAKE_ENV_SEEN'):
    with open(os.environ['FAKE_ENV_SEEN'], 'a') as f:
        f.write(os.environ.get('RCLONE_CONFIG_BK_SECRET_ACCESS_KEY', '') + '\n')
if 'login' in args:
    sys.exit(0)
if 'pull' in args and 'up' not in args and mode == 'pull-fails':
    sys.exit(7)
if 'build' in args:
    sys.exit(7)
if 'pg_dump' in args:
    if mode == 'backup-fails':
        sys.exit(8)
    print('-- isolated test dump')
if 'up' in args and mode == 'start-fails':
    sys.exit(9)
""")
        fake.chmod(0o700)
        fake_curl = self.bin / "curl"
        fake_curl.write_text("#!/usr/bin/env bash\nexit 0\n")
        fake_curl.chmod(0o700)
        self.env = os.environ | {
            "VG_OPS_ROOT": str(self.root),
            "FAKE_CALLS": str(self.calls),
            "TMPDIR": str(self.root / "tmp"),
            "PATH": str(self.bin) + ":" + os.environ["PATH"],
        }

    def run_script(self, name, *arguments, mode="", **extra):
        return subprocess.run(  # noqa: S603 - fixed local test executables and argument arrays
            [
                shutil.which("bash") or "/bin/bash",
                str(self.release / "infra" / "deploy" / name),
                *arguments,
            ],
            env=self.env | {"FAKE_MODE": mode} | extra,
            text=True,
            capture_output=True,
            timeout=15,
        )

    def recorded(self):
        return (
            [json.loads(line) for line in self.calls.read_text().splitlines()]
            if self.calls.exists()
            else []
        )

    def test_pull_failure_keeps_existing_application(self):
        result = self.run_script("deploy.sh", SHA, mode="pull-fails")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any("stop" in call for call in self.recorded()))
        self.assertFalse(any("up" in call for call in self.recorded()))
        self.assertEqual((self.root / "current").resolve(), self.previous)

    def test_missing_image_digests_stops_before_maintenance(self):
        (self.release / "image-digests.json").unlink()
        result = self.run_script("deploy.sh", SHA)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("image-digests.json", result.stdout + result.stderr)
        self.assertFalse(any("stop" in call for call in self.recorded()))
        self.assertEqual((self.root / "current").resolve(), self.previous)

    def test_missing_registry_credentials_stop_before_maintenance(self):
        (self.root / "shared" / ".env").write_text("BACKUP_LOCAL_ONLY=true\n")
        result = self.run_script("deploy.sh", SHA)
        self.assertNotEqual(result.returncode, 0)
        combined = result.stdout + result.stderr
        self.assertIn("GHCR_USERNAME", combined)
        self.assertIn("GHCR_TOKEN", combined)
        self.assertFalse(any("stop" in call for call in self.recorded()))
        self.assertEqual((self.root / "current").resolve(), self.previous)

    def test_success_requires_backup_before_up_and_retains_previous_release(self):
        result = self.run_script("deploy.sh", SHA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.recorded()
        dump = next(i for i, call in enumerate(calls) if "pg_dump" in call)
        start = next(i for i, call in enumerate(calls) if "up" in call)
        self.assertLess(dump, start)
        self.assertTrue(any("stop" in call and "worker" in call for call in calls[:dump]))
        self.assertEqual((self.root / "current").resolve(), self.release)
        self.assertTrue(self.previous.exists())
        files = list((self.root / "backups").glob("*.sql.gz"))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].stat().st_mode & 0o777, 0o600)
        self.assertFalse(list((self.root / "backups").glob("*.partial")))

    def test_backup_failure_never_applies_migration_or_publishes_partial(self):
        result = self.run_script("deploy.sh", SHA, mode="backup-fails")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any("up" in call for call in self.recorded()))
        self.assertFalse(list((self.root / "backups").glob("*.sql.gz")))
        self.assertFalse(list((self.root / "backups").glob(".*.partial")))
        self.assertEqual((self.root / "current").resolve(), self.previous)

    def test_failed_migration_does_not_automatically_start_old_code(self):
        result = self.run_script("deploy.sh", SHA, mode="start-fails")
        self.assertNotEqual(result.returncode, 0)
        starts = [call for call in self.recorded() if "up" in call]
        self.assertEqual(len(starts), 1)
        self.assertIn(str(self.release), starts[0])
        self.assertIn(
            "failed migration-and-start", (self.root / "shared" / "deploy-state").read_text()
        )
        self.assertEqual((self.root / "current").resolve(), self.previous)

    def test_missing_remote_backup_configuration_stops_before_maintenance(self):
        result = self.run_script("deploy.sh", SHA, FAKE_LOCAL_ONLY="false")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any("stop" in call for call in self.recorded()))

    def test_first_deploy_without_current_symlink_starts(self):
        (self.root / "current").unlink()
        result = self.run_script("deploy.sh", SHA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.root / "current").resolve(), self.release)
        self.assertFalse(any("pg_dump" in call for call in self.recorded()))
        self.assertFalse((self.root / "backups").exists() and any((self.root / "backups").glob("*.sql.gz")))

    def test_success_pulls_digest_images_and_never_builds(self):
        result = self.run_script("deploy.sh", SHA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.recorded()
        self.assertTrue(any("login" in call for call in calls))
        self.assertTrue(any("logout" in call for call in calls))
        pulls = [i for i, call in enumerate(calls) if "pull" in call and "up" not in call]
        self.assertTrue(pulls)
        start = next(i for i, call in enumerate(calls) if "up" in call)
        self.assertLess(pulls[0], start)
        self.assertIn("--no-build", calls[start])
        self.assertIn("--pull", calls[start])
        self.assertIn("never", calls[start])
        self.assertFalse(any("build" in call for call in calls if "up" not in call))
        self.assertEqual((self.root / "current").resolve(), self.release)
        self.assertFalse(list((self.root / "tmp").glob("videograph-ghcr-*")))

    def test_existing_login_skips_env_credentials_and_keeps_wrapper_config(self):
        (self.root / "shared" / ".env").write_text("BACKUP_LOCAL_ONLY=true\n")
        docker_config = self.root / "wrapper-docker"
        docker_config.mkdir()
        result = self.run_script(
            "deploy.sh",
            SHA,
            DOCKER_CONFIG=str(docker_config),
            VG_GHCR_EXISTING_LOGIN="1",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.recorded()
        self.assertFalse(any("login" in call for call in calls))
        self.assertFalse(any("logout" in call for call in calls))
        self.assertTrue(any("pull" in call and "up" not in call for call in calls))
        self.assertTrue(docker_config.is_dir())
        self.assertEqual((self.root / "current").resolve(), self.release)

    def test_invalid_sha_never_calls_docker(self):
        result = self.run_script("deploy.sh", "../../other")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.recorded(), [])

    def test_backup_requires_all_four_s3_fields_without_invented_defaults(self):
        result = self.run_script("backup.sh", "check", FAKE_LOCAL_ONLY="false")
        self.assertNotEqual(result.returncode, 0)
        combined = result.stdout + result.stderr
        self.assertIn("BACKUP_S3_ENDPOINT", combined)
        self.assertNotIn("myfacevideo-backups", combined)

    def test_backup_keeps_s3_keys_out_of_docker_argv(self):
        seen = self.root / "env-seen"
        self.run_script(
            "backup.sh", "manual", FAKE_LOCAL_ONLY="false", FAKE_S3="1", FAKE_ENV_SEEN=str(seen)
        )
        runs = [call for call in self.recorded() if call[:1] == ["run"]]
        self.assertTrue(runs, "rclone не запускался")
        for call in runs:
            joined = " ".join(call)
            self.assertNotIn("fixture-secret-value", joined)
            self.assertNotIn("fixture-access-key", joined)
            self.assertIn("RCLONE_CONFIG_BK_SECRET_ACCESS_KEY", call)
        self.assertIn("fixture-secret-value", seen.read_text().splitlines())

    def test_new_release_uses_compose_from_infra(self):
        (self.release / "infra" / "compose.yaml").write_text("name: videograph\n")
        result = self.run_script("deploy.sh", SHA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        ups = [call for call in self.recorded() if "up" in call]
        self.assertTrue(ups)
        for call in ups:
            self.assertIn(str(self.release / "infra" / "compose.yaml"), call)
            self.assertIn(str(self.release / "infra"), call)

    def test_nightly_backup_from_systemd_takes_images_from_current_release(self):
        # Как у videograph-backup.service: в окружении нет VG_API_IMAGE/VG_WEB_IMAGE.
        old_api = "ghcr.io/dorochka77/videograph/api@sha256:" + ("c" * 64)
        old_web = "ghcr.io/dorochka77/videograph/web@sha256:" + ("d" * 64)
        (self.previous / "image-digests.json").write_text(
            json.dumps({"git_sha": OLD_SHA, "api": old_api, "web": old_web}) + "\n"
        )
        env = {k: v for k, v in self.env.items() if k not in {"VG_API_IMAGE", "VG_WEB_IMAGE"}}
        result = subprocess.run(  # noqa: S603 - fixed local test executable
            [shutil.which("bash") or "/bin/bash", str(self.previous / "infra/deploy/backup.sh"), "nightly"],
            env=env | {"FAKE_REQUIRE_IMAGES": "1"},
            text=True,
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(["images", old_api, old_web], self.recorded())
        self.assertTrue(any("pg_dump" in call for call in self.recorded()))

    def test_nightly_backup_without_image_digests_fails_before_dump(self):
        (self.previous / "image-digests.json").unlink()
        env = {k: v for k, v in self.env.items() if k not in {"VG_API_IMAGE", "VG_WEB_IMAGE"}}
        result = subprocess.run(  # noqa: S603 - fixed local test executable
            [shutil.which("bash") or "/bin/bash", str(self.previous / "infra/deploy/backup.sh"), "nightly"],
            env=env | {"FAKE_REQUIRE_IMAGES": "1"},
            text=True,
            capture_output=True,
            timeout=15,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("image-digests.json", result.stderr)
        self.assertFalse(any("pg_dump" in call for call in self.recorded()))

    def test_rollback_to_old_layout_uses_backup_helper_of_running_script(self):
        # Текущий релиз уже с infra/compose.yaml, целевой — до переноса (compose.yaml в корне)
        # со старым backup.sh, который новый layout не понимает.
        (self.previous / "infra" / "compose.yaml").write_text("name: videograph\n")
        (self.release / "compose.yaml").write_text("name: videograph\n")
        old_helper = self.release / "infra" / "deploy" / "backup.sh"
        old_helper.write_text("#!/usr/bin/env bash\necho old-helper-called >&2\nexit 1\n")
        result = subprocess.run(  # noqa: S603 - fixed local test executable
            [shutil.which("bash") or "/bin/bash", str(self.previous / "infra/deploy/deploy.sh"), SHA],
            env=self.env | {"FAKE_REQUIRE_IMAGES": "1"},
            text=True,
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("old-helper-called", result.stderr)
        calls = self.recorded()
        self.assertTrue(any("pg_dump" in call and str(self.previous / "infra" / "compose.yaml") in call for call in calls))
        self.assertTrue(any("up" in call and str(self.release / "compose.yaml") in call for call in calls))
        self.assertEqual((self.root / "current").resolve(), self.release.resolve())

    def test_backup_kind_cannot_escape_backup_directory(self):
        result = self.run_script("backup.sh", "../../other")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.recorded(), [])


if __name__ == "__main__":
    unittest.main()
