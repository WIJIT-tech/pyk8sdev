"""Tools for working with Kubernetes."""

import os
import shutil
import subprocess
from abc import ABC
from abc import abstractmethod
from logging import getLogger
from pathlib import Path
from typing import Any
from typing import Literal
from typing import overload
from typing import TYPE_CHECKING

import yaml
from pytest_kubernetes.kubectl import Kubectl
from pytest_kubernetes.portforwarding import PortForwarding

from pyk8sdev.exceptions import BinaryNotFoundError
from pyk8sdev.exceptions import UnknownApplyTypeError
from pyk8sdev.watcher import Watcher

if TYPE_CHECKING:  # pragma: no cover
    from pyk8sdev.config import CacheProvider

logger = getLogger(__name__)


class ClusterManager(ABC):
    """A manager to handle Kubernetes cluster providers."""

    def __init__(
        self,
        cache_providers: list[CacheProvider],
        cache_dir: Path,
        api_version: str,
        provider_config: Path | None = None,
        *,
        cluster_timeout: int = 240,
        extra_cluster_options: list[str] | None = None,
        watch: bool = False,
        **kwargs: Any,
    ) -> None:
        """Set up a cached Kubernetes cluster."""
        self.user_provider_config = provider_config
        self.api_version = api_version
        self.cache_providers = cache_providers
        self.cache_dir = cache_dir
        self.cluster_timeout = cluster_timeout
        self.extra_cluster_options = extra_cluster_options if extra_cluster_options is not None else []
        self.watch = watch
        self.watcher = Watcher()
        self.kwargs = kwargs

        self.cluster_name = self._set_cluster_name(provider_config)

        self.provider_config = self.cache_dir / "provider-config.yaml"
        self.kubeconfig = self.cache_dir / "kubeconfig.yaml"

        # Only needed while we use pytest-kubernetes for kubectl
        self.context = None

    def _set_cluster_name(self, provider_config: Path | None) -> str:
        if provider_config is not None:
            name_in_config = self._get_cluster_name_from_config(provider_config)
            if name_in_config is not None:
                return name_in_config
        return "pytest"

    @property
    def _exec_path(self) -> Path:
        bin_path = shutil.which(self.get_binary_name())
        if bin_path is None:
            raise BinaryNotFoundError(self.get_binary_name())
        return Path(bin_path)

    def _exec(
        self,
        arguments: list[str],
        additional_env: dict[str, str] | None = None,
        timeout: int | None = None,
    ) -> subprocess.CompletedProcess:
        if additional_env is None:
            additional_env = {}
        additional_env["PWD"] = str(self.cache_dir)
        cmds = [str(self._exec_path), *arguments]
        if self._exec_needs_sudo(cmds):
            cmds.insert(0, "sudo")
        try:
            rc = subprocess.run(  # nosec B603
                cmds,
                check=True,
                capture_output=True,
                text=True,
                env=os.environ.update(additional_env),
                timeout=timeout or self.cluster_timeout,
                cwd=self.cache_dir,
            )
        except subprocess.CalledProcessError as rc_error:
            logger.info(rc_error.stdout)
            logger.exception(rc_error.stderr)
            raise
        if rc.stdout:
            logger.info(rc.stdout)
        if rc.stderr:
            logger.error(rc.stderr)
        return rc

    @classmethod
    @abstractmethod
    def get_binary_name(cls) -> str:
        """Name of binary to exec."""
        raise NotImplementedError  # pragma: no cover

    @abstractmethod
    def _get_cluster_name_from_config(self, provider_config: Path) -> str | None:
        raise NotImplementedError  # pragma: no cover

    @abstractmethod
    def _on_create(self) -> None:
        raise NotImplementedError  # pragma: no cover

    @abstractmethod
    def _on_delete(self) -> None:
        raise NotImplementedError  # pragma: no cover

    @staticmethod
    def _exec_needs_sudo(command: list[str]) -> bool:  # noqa: ARG004
        return False

    #
    # Interface
    #

    @overload
    def kubectl(self, args: list[str], *, as_dict: Literal[True] = True, timeout: int = 60) -> dict: ...

    @overload
    def kubectl(self, args: list[str], *, as_dict: Literal[False] = False, timeout: int = 60) -> str: ...

    def kubectl(self, args: list[str], *, as_dict: bool = True, timeout: int = 60) -> dict | str:
        """Execute kubectl command against this cluster."""
        return Kubectl(self.kubeconfig, self.context)(args, as_dict, timeout)

    def apply(self, content: Path | str | dict) -> None:
        """Apply resources to this cluster, either from YAML file, or Python dict."""
        if type(content) in [Path, str] or isinstance(content, Path):
            self.kubectl(["apply", "-f", str(content)], as_dict=False)
        elif type(content) is dict:
            _yaml = yaml.dump(content)
            Kubectl(
                self.kubeconfig,
                self.context,
                command_prefix=[
                    "echo",
                    f"'{_yaml}'",
                    "|",
                ],
            )(["apply", "-f", "-"], as_dict=False)
        else:
            raise UnknownApplyTypeError(type(content))

    def wait(self, name: str, waitfor: str, timeout: int = 90, namespace: str = "default") -> None:
        """Wait for a target and a condition."""
        self.kubectl(
            [
                "wait",
                name,
                f"--for={waitfor}",
                f"--timeout={timeout}s",
                f"--namespace={namespace}",
            ],
            as_dict=False,
            timeout=timeout,
        )

    def port_forwarding(
        self,
        target: str,
        source_port: int,
        target_port: int,
        namespace: str = "default",
        timeout: int = 90,
    ) -> PortForwarding:
        """Forward a local port to a pod."""
        return PortForwarding(
            target,
            (source_port, target_port),
            namespace,
            self.kubeconfig,
            self.context,
            timeout,
        )

    def start(self) -> None:
        """Create this cluster."""
        self.provider_config.touch(mode=0o640)
        self.kubeconfig.touch(mode=0o640)
        self._on_create()

    def stop(self) -> None:
        """Delete this cluster."""
        try:
            self.watcher.stop()
            self._on_delete()
        finally:
            self.kubeconfig.unlink(missing_ok=True)
            self.provider_config.unlink(missing_ok=True)
