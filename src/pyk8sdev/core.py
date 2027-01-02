"""Core for bringing everything together."""

import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from enum import auto
from enum import IntEnum
from functools import partial
from logging import getLogger
from subprocess import CalledProcessError
from subprocess import run
from traceback import print_exc
from typing import TYPE_CHECKING

from python_on_whales import docker

from pyk8sdev.config import Command
from pyk8sdev.config import Container as PyK8sDevContainer
from pyk8sdev.config import HelmChart
from pyk8sdev.config import LocalHelmChart
from pyk8sdev.config import LocalManifest
from pyk8sdev.config import Manifest
from pyk8sdev.container import does_file_effect_container
from pyk8sdev.container import ensure_container
from pyk8sdev.exceptions import UnknownResourceError
from pyk8sdev.helm import does_file_affect_helm
from pyk8sdev.helm import ensure_helm_released
from pyk8sdev.helm import helm_upgrade
from pyk8sdev.k8s.kind import KindManagerBase
from pyk8sdev.k8s.talos import TalosDevManagerBase
from pyk8sdev.k8s.talos import TalosManagerBase
from pyk8sdev.k8s.talos import TalosQemuManagerBase

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Callable
    from collections.abc import Generator

    from python_on_whales import Container as DockerContainer

    from pyk8sdev.config import ConfigFile
    from pyk8sdev.k8s import ClusterManager


logger = getLogger(__name__)
cluster_providers: dict[str, type[ClusterManager]] = {
    "kind": KindManagerBase,
    "talosctl": TalosManagerBase,
    "talosctl-qemu": TalosQemuManagerBase,
    "talosctl-dev": TalosDevManagerBase,
}


class ClusterEvent(IntEnum):
    """States that are emitted to track progress."""

    STARTING_REGISTRIES = auto()
    STARTING_CLUSTER = auto()
    STARTING_WATCHER = auto()
    BUILDING_CONTAINERS = auto()
    APPLYING_RESOURCES = auto()
    IDLE = auto()
    STOPPING = auto()
    STOPPED = auto()


def _noop(event: ClusterEvent) -> None:
    """Do nothing if state_change_callback isn't explicitly set."""


def create_registry_containers(config: ConfigFile) -> list[DockerContainer]:
    """Cache upstream containers to save time and bandwidth."""
    config.cache_dir.mkdir(exist_ok=True)
    registries = []

    for i, cache_provider in enumerate(config.cache_providers):
        (config.cache_dir / cache_provider.description).mkdir(exist_ok=True)
        existing_container = docker.container.list(
            filters=[("name", f"proxy-{cache_provider.description}")],
        )
        if existing_container:
            registries.append(existing_container[0])
        else:
            envs = (
                {}
                if i == 0
                else {
                    "REGISTRY_PROXY_REMOTEURL": cache_provider.url,
                }
            )
            registries.append(
                docker.container.run(
                    image=f"registry:{cache_provider.registry_image_version}",
                    name=f"proxy-{cache_provider.description}",
                    detach=True,
                    envs=envs,
                    publish=[
                        (5000 + i, 5000, "tcp"),
                    ],
                    volumes=[
                        (f"{config.cache_dir / cache_provider.description}", "/var/lib/registry", "rw"),
                    ],
                    remove=True,
                )
            )
    return registries


def destroy_registry_containers(registries: list[DockerContainer]) -> None:
    """Remove all registry containers."""
    for registry in registries:
        try:
            registry.stop()
        except Exception:  # pragma: no cover
            logger.exception("Unable to stop registry")


def setup_resource(cluster: ClusterManager, resource: HelmChart | Manifest | Command | dict) -> None:
    """Apply a resource to the cluster and start a watch if enabled."""
    if isinstance(resource, HelmChart):
        if cluster.watch and isinstance(resource, LocalHelmChart):
            for p in (resource.directory, resource.values_file):
                if p is None:  # pragma: no cover
                    continue
                cluster.watcher.add_watch(
                    f"Helm: {resource.namespace}/{resource.name}",
                    p,
                    partial(helm_upgrade, resource, cluster.kubeconfig),
                    applicable=partial(
                        does_file_affect_helm,
                        directory=resource.directory,
                        values_file=resource.values_file,
                    ),
                )
        ensure_helm_released(resource, cluster.kubeconfig)
    elif isinstance(resource, Manifest):
        if cluster.watch and isinstance(resource, LocalManifest):
            cluster.watcher.add_watch(
                f"Manifest: {resource.get_source()}",
                resource.get_source(),
                partial(cluster.apply, resource.get_source()),
            )
        cluster.apply(resource.get_source())
    elif isinstance(resource, Command):
        # TODO(MR): need a test for commands
        # https://github.com/WIJIT-tech/pyk8sdev/issues/4
        try:
            rc = run(
                resource.command,
                check=True,
                shell=isinstance(resource.command, str),
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "KUBECONFIG": str(cluster.kubeconfig),
                },
            )
        except CalledProcessError as rc_error:
            logger.info(rc_error.stdout)
            logger.exception(rc_error.stderr)
            raise

        if rc.stdout:
            logger.info(rc.stdout)
        if rc.stderr:
            logger.error(rc.stderr)
    elif isinstance(resource, dict):
        cluster.apply(resource)
    else:
        raise UnknownResourceError


def setup_container(cluster: ClusterManager, container: PyK8sDevContainer) -> None:
    """Bootstrap container and watch for changes to sources if applicable."""
    if cluster.watch:
        cluster.watcher.add_watch(
            f"Container: {container.name}:{container.tag}",
            container.directory,
            partial(rebuild_container, cluster, container),
            applicable=partial(does_file_effect_container, directory=container.directory),
        )
    rebuild_container(cluster, container)


def rebuild_container(cluster: ClusterManager, container: PyK8sDevContainer) -> None:
    """Build and deploy container then restart existing pods."""
    logger.info("Rebuilding container", extra={"container.name": container.name})
    ensure_container(docker, container.name, container.tag, container.containerfile, container.directory)
    logger.info("Rebuilt container", extra={"container.name": container.name})
    # Restart existing pods
    pod_list: dict = cluster.kubectl(["get", "pods", "--all-namespaces=true"])
    with ThreadPoolExecutor() as executor:
        for pod in pod_list["items"]:
            for c in pod["spec"]["containers"]:
                if c["image"] != f"localhost:5000/{container.name}:{container.tag}":
                    continue
                logger.info(
                    "Pod restart triggered for %s/%s",
                    pod["metadata"]["namespace"],
                    pod["metadata"]["name"],
                    extra={
                        "container.name": container.name,
                        "pod name": pod["metadata"]["name"],
                        "pod namespace": pod["metadata"]["namespace"],
                    },
                )
                executor.submit(  # Each delete takes a while, try to get them all concurrently
                    cluster.kubectl,
                    ["delete", "pod", "--namespace", pod["metadata"]["namespace"], pod["metadata"]["name"]],
                    as_dict=False,
                )
                break  # Only have to restart the pod once, not once per container


@contextmanager
def create_cluster(
    config: ConfigFile,
    state_change_callback: Callable[[ClusterEvent], None] | None = None,
    *,
    watch: bool = False,
) -> Generator[ClusterManager]:
    """Create a cluster and all defined resources."""
    registries: list[DockerContainer] = []
    if state_change_callback is None:
        state_change_callback = _noop
    cluster: ClusterManager = cluster_providers[config.provider](
        cache_providers=config.cache_providers,
        cache_dir=config.cache_dir,
        api_version=config.api_version,
        provider_config=config.provider_config,
        extra_cluster_options=config.extra_cluster_options,
        cluster_timeout=config.cluster_timeout,
        watch=watch,
    )
    try:
        state_change_callback(ClusterEvent.STARTING_REGISTRIES)
        registries.extend(create_registry_containers(config))
        state_change_callback(ClusterEvent.STARTING_CLUSTER)

        cluster.start()
        logger.info("created cluster")
        if cluster.watch:
            state_change_callback(ClusterEvent.STARTING_WATCHER)
            cluster.watcher.start()
        state_change_callback(ClusterEvent.BUILDING_CONTAINERS)
        for container in config.containers:
            setup_container(cluster, container)
        state_change_callback(ClusterEvent.APPLYING_RESOURCES)
        for resource in config.resources:
            setup_resource(cluster, resource)
        state_change_callback(ClusterEvent.IDLE)
        yield cluster
    except Exception:  # pragma: no cover
        logger.exception("Error during cluster start-up")
        if config.crash_log_output is not None:
            with config.crash_log_output.open("w") as fd:
                print_exc(file=fd)
        # TODO(MR): Need a test to ensure everything is cleaned up when this happens
        # https://github.com/WIJIT-tech/pyk8sdev/issues/1
        raise
    finally:
        state_change_callback(ClusterEvent.STOPPING)
        try:
            cluster.stop()
        except Exception:  # pragma: no cover
            logger.exception("Unable to stop cluster")
        destroy_registry_containers(registries)
        state_change_callback(ClusterEvent.STOPPED)
