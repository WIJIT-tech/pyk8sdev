"""Add Talos as a supported provider."""

import subprocess
from logging import getLogger
from pathlib import Path
from textwrap import dedent

import yaml

from pyk8sdev.exceptions import MissingKernelModuleError
from pyk8sdev.exceptions import TalosTooOldError
from pyk8sdev.k8s import ClusterManager

logger = getLogger(__name__)


class TalosManagerBase(ClusterManager):
    """Add Talos as a provider (docker-based)."""

    _cluster_type = "docker"
    provisioner = "docker"

    @classmethod
    def get_binary_name(cls) -> str:
        """Binary name for talos."""
        return "talosctl"

    @classmethod
    def version(cls) -> str:
        """Return talosctl version."""
        try:
            rc = subprocess.run(  # nosec B603
                [cls.get_binary_name(), "version", "--short"],
                check=False,  # Will return non-zero if not connected to a cluster
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as rc_error:
            logger.info(rc_error.stdout)
            logger.exception(rc_error.stderr)
            raise
        return rc.stdout.splitlines()[1].split(" ")[1]

    @property
    def talosconfig(self) -> Path:
        """The path to the talosconfig in the cache dir."""
        return self.cache_dir / f"{self.cluster_name}-talosconfig"

    def _get_cluster_name_from_config(self, provider_config: Path) -> str | None:
        for doc in yaml.safe_load_all(provider_config.read_text()):
            if doc is None:
                continue
            if "kind" in doc and doc["kind"] == "KubeClusterConfig" and "clusterName" in doc:
                return doc["clusterName"]
        return None

    def _on_create(self) -> None:

        if "br_netfilter" not in Path("/proc/modules").read_text():  # pragma: no cover
            raise MissingKernelModuleError

        if float(".".join(self.version().strip("v").split(".")[:2])) < 1.12:  # noqa: PLR2004 min supported version
            raise TalosTooOldError

        # Ensure the config directory exists with user permissions first
        (Path.home() / ".talos" / "clusters").mkdir(parents=True, exist_ok=True)
        self.talosconfig.touch(mode=0o640)
        self.talosconfig.write_text("---\n")

        provider_config = ""
        if self.user_provider_config is not None:
            provider_config = self.user_provider_config.read_text()
        self.provider_config.write_text(provider_config)
        with self.provider_config.open("a") as fd:
            fd.write("\n")
            for i, registry in enumerate(self.cache_providers):
                fd.write(
                    dedent(f"""\
                        ---
                        apiVersion: v1alpha1
                        kind: RegistryMirrorConfig
                        name: {registry.repository}
                        endpoints:
                          - url: http://10.5.0.1:{5000 + i}/
                        skipFallback: true
                        """)
                )

        opts = [
            "--name",
            self.cluster_name,
            "--kubernetes-version",
            self.api_version,
        ]
        if self.provider_config.read_text().strip() != "":
            opts += [
                "--config-patch",
                str(self.provider_config),
            ]

        self._exec(
            [
                "cluster",
                "create",
                self._cluster_type,
                *opts,
                *self.extra_cluster_options,
            ],
            additional_env={
                "KUBECONFIG": str(self.kubeconfig),
                "TALOSCONFIG": str(self.talosconfig),
            },
        )
        self._exec(
            [
                "kubeconfig",
                "--merge=false",
                "--force",
                f"--force-context-name={self.cluster_name}",
                "--nodes",
                "10.5.0.2",
                "--talosconfig",
                str(self.talosconfig),
                str(self.kubeconfig),
            ],
            additional_env={
                "KUBECONFIG": str(self.kubeconfig),
                "TALOSCONFIG": str(self.talosconfig),
            },
        )

    def _on_delete(self) -> None:
        try:
            self.kubectl(["config", "delete-context", self.cluster_name], as_dict=False)
        except RuntimeError as e:  # pragma: no cover
            if ", not in " not in str(e):
                logger.exception("Unable to delete context from kubeconfig")
        try:
            self._exec(
                [
                    "cluster",
                    "destroy",
                    "--name",
                    self.cluster_name,
                ],
            )
        except Exception:  # pragma: no cover
            logger.exception("Unable to destroy talos cluster")
        try:
            self._exec(
                [
                    "config",
                    "remove",
                    "--noconfirm",
                    self.cluster_name,
                ],
            )
        except Exception:  # pragma: no cover
            logger.exception("Unable to remove context from talosconfig")
        try:
            self.talosconfig.unlink(missing_ok=True)
        except Exception:  # pragma: no cover
            logger.exception("Unable to remove talosconfig")
        try:
            (self.cache_dir / "controlplane.yaml").unlink(missing_ok=True)
        except Exception:  # pragma: no cover
            logger.exception("Unable to remove controlplane.yaml")
        try:
            (self.cache_dir / "worker.yaml").unlink(missing_ok=True)
        except Exception:  # pragma: no cover
            logger.exception("Unable to remove worker.yaml")


class TalosQemuManagerBase(TalosManagerBase):
    """Add Talos as a provider (QEMU-based)."""

    _cluster_type = "qemu"
    provisioner = "qemu"

    @staticmethod
    def _exec_needs_sudo(command: list[str]) -> bool:
        return (
            command[1:4] == ["cluster", "create", "qemu"]
            or command[1:3] == ["cluster", "destroy"]
            or command[1:3] == ["cluster", "show"]
        )


class TalosDevManagerBase(TalosManagerBase):
    """Add Talos as a provider (dev-based)."""

    _cluster_type = "dev"
    provisioner = "qemu"

    @staticmethod
    def _exec_needs_sudo(command: list[str]) -> bool:
        return (
            command[1:4] == ["cluster", "create", "dev"]
            or command[1:3] == ["cluster", "destroy"]
            or command[1:3] == ["cluster", "show"]
        )
