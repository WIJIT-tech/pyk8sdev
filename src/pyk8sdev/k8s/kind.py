"""Add Kind as a supported provider."""

from textwrap import dedent
from typing import TYPE_CHECKING

import yaml
from python_on_whales import docker

from pyk8sdev.exceptions import UnknownKindConfigError
from pyk8sdev.k8s import ClusterManager

if TYPE_CHECKING:  # pragma: no cover
    from pathlib import Path


class KindManagerBase(ClusterManager):
    """Add Kind as a provider."""

    @classmethod
    def get_binary_name(cls) -> str:
        """Name of binary to exec."""
        return "kind"

    def _get_cluster_name_from_config(self, provider_config: Path) -> str | None:
        config_yaml = yaml.safe_load(provider_config.read_text())

        if config_yaml and "name" in config_yaml:
            return config_yaml["name"]
        return None

    def _on_create(self) -> None:
        if self.user_provider_config is None:
            self.provider_config.write_text(
                dedent("""\
                    kind: Cluster
                    apiVersion: kind.x-k8s.io/v1alpha4
                    containerdConfigPatches:
                      - |-
                        [plugins."io.containerd.grpc.v1.cri".registry]
                        config_path = "/etc/containerd/certs.d"
                    """)
            )
        else:
            config_yaml = yaml.safe_load(self.user_provider_config.read_text())
            if (
                "kind" not in config_yaml
                or config_yaml["kind"] != "Cluster"
                or "apiVersion" not in config_yaml
                or config_yaml["apiVersion"] != "kind.x-k8s.io/v1alpha4"
            ):
                raise UnknownKindConfigError
            patches = config_yaml.get("containerdConfigPatches", [])
            if not any('config_path = "/etc/containerd/certs.d"' in p for p in patches):
                patches.append(
                    dedent("""\
                    |-
                    [plugins."io.containerd.grpc.v1.cri".registry]
                    config_path = "/etc/containerd/certs.d"
                    """)
                )
            config_yaml["containerdConfigPatches"] = patches
            self.provider_config.write_text(yaml.safe_dump(config_yaml))

        self._exec(
            [
                "create",
                "cluster",
                "--config",
                str(self.provider_config),
                "--kubeconfig",
                str(self.kubeconfig),
                "--name",
                self.cluster_name,
                "--image",
                f"kindest/node:v{self.api_version}",
                *self.extra_cluster_options,
            ]
        )

        for network in docker.network.list():
            if network.name != "kind":
                continue
            for net_node in network.containers.values():
                net_node_name = net_node.name
                if net_node_name is None:  # pragma: no cover
                    continue
                node = docker.container.inspect(net_node_name)
                # Skip non-cluster containers and all registry containers
                if not node.name.startswith(self.cluster_name) or node.name.startswith("proxy-"):  # pragma: no cover
                    continue
                for i, cache_provider in enumerate(self.cache_providers):
                    docker.execute(
                        container=node, command=["mkdir", "-p", f"/etc/containerd/certs.d/{cache_provider.repository}"]
                    )
                    server = "" if i == 0 else f'server = \\"{cache_provider.url}\\"\n\n'
                    docker.execute(
                        container=node,
                        command=[
                            "bash",
                            "-c",
                            (
                                f'echo "{server}'
                                f'[host.\\"http://proxy-{cache_provider.description}:5000\\"]\n'
                                '  capabilities = [\\"pull\\", \\"resolve\\"]\n'
                                '  skip_verify = true"'
                                f" > /etc/containerd/certs.d/{cache_provider.repository}/hosts.toml"
                            ),
                        ],
                    )
                # Make a new config take effect
                docker.execute(container=node, command=["systemctl", "restart", "containerd"])
            # Attach registries to the kind network
            for proxy in docker.container.list():
                if (
                    proxy.name.startswith("proxy-")
                    and proxy.network_settings.networks is not None
                    and proxy not in proxy.network_settings.networks
                ):
                    docker.network.connect(network, proxy)

        # Wait for cluster to be ready
        self.wait("serviceaccount/default", waitfor="create")

    def _on_delete(self) -> None:
        self._exec(["delete", "cluster", "--name", self.cluster_name])
