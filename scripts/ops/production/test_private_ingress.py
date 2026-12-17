import base64
import hashlib
from unittest.mock import patch

from remote_production import PUBLIC_REGISTRY
from test_remote_production import RemoteFixture


def digest(data):
    return hashlib.sha256(data).hexdigest()


def entry(data):
    return {"base64": base64.b64encode(data).decode(), "sha256": digest(data)}


class PrivateIngress(RemoteFixture):
    def setUp(self):
        super().setUp()
        self.base = b"http {\n}\n"
        self.live = b"http {\n    include /etc/letsencrypt/example/vhost.conf;\n}\n"
        self.file = self.root / "nginx.prod.conf"
        self.file.write_bytes(self.live)
        self.vhost = self.root / "example/vhost.conf"
        self.vhost.parent.mkdir()
        self.vhost.write_bytes(b"server {}")
        self.approval = {"source_sha": "b" * 40, "nginx_include": {
            "live_sha256": digest(self.live), "vhost_sha256": digest(self.vhost.read_bytes())}}
        self.host.current_record = {
            "registry": PUBLIC_REGISTRY, "source_sha": "a" * 40, "runtime_approval": {"source_sha": "a" * 40},
            "config_hashes": {"nginx.prod.conf": digest(self.base)},
            "configuration_files": {"nginx.prod.conf": entry(self.base)}}
        self.host.inputs.update(release="normal-public-build", source_sha="b" * 40)
        self.host.packet["normal_runtime_approval"] = self.approval
        self.host.packet["normal_configuration"] = {"nginx.prod.conf": entry(self.base)}
        self.enterContext(patch("remote_production.CERT_ROOT", self.root.resolve()))

    def test_exact_existing_include_retained_for_deploy_and_rollback(self):
        self.host.preserve_ingress()
        self.host.verify_configuration(self.host.current_record["config_hashes"])
        self.assertEqual(self.host.packet["normal_configuration"]["nginx.prod.conf"], entry(self.live))
        self.assertEqual(self.host.current_record["configuration_files"]["nginx.prod.conf"], entry(self.live))
        self.assertEqual(self.file.read_bytes(), self.live)
        self.host.packet["normal_configuration"]["nginx.prod.conf"] = entry(self.base)
        self.host.preserve_ingress()

    def test_missing_approval_keeps_original_baseline_guard(self):
        del self.approval["nginx_include"]
        self.host.preserve_ingress()
        with self.assertRaisesRegex(ValueError, "approved live configuration changed"):
            self.host.verify_configuration(self.host.current_record["config_hashes"])

    def test_interrupted_first_deploy_preserves_live_include_on_recorded_rollback(self):
        self.host.inputs.update(operation="rollback", release="recorded-previous")
        self.host.preserve_ingress({"registry": PUBLIC_REGISTRY, "source_sha": "b" * 40,
                                    "runtime_approval": self.approval})
        self.assertEqual(self.host.current_record["configuration_files"]["nginx.prod.conf"], entry(self.live))
        self.host.preserve_ingress()
        self.host.verify_configuration(self.host.current_record["config_hashes"])

    def test_wrong_source(self):
        self.approval["source_sha"] = "c" * 40
        with self.assertRaises(ValueError):
            self.host.preserve_ingress()

    def test_wrong_live_hash(self):
        self.approval["nginx_include"]["live_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            self.host.preserve_ingress()

    def test_changed_vhost(self):
        self.vhost.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.host.preserve_ingress()

    def test_vhost_symlink(self):
        other = self.root / "other"
        self.vhost.rename(other)
        self.vhost.symlink_to(other)
        with self.assertRaises(ValueError):
            self.host.preserve_ingress()

    def test_candidate_changed(self):
        self.host.packet["normal_configuration"]["nginx.prod.conf"] = entry(b"other")
        with self.assertRaises(ValueError):
            self.host.preserve_ingress()

    def test_even_pinned_unrelated_change_is_rejected(self):
        self.file.write_bytes(b"# changed\n" + self.live)
        self.approval["nginx_include"]["live_sha256"] = digest(self.file.read_bytes())
        with self.assertRaisesRegex(ValueError, "outside the private include"):
            self.host.preserve_ingress()
