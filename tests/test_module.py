"""Tests for k8s components, other than Talos."""

import pytest
from pyleak import no_thread_leaks
from python_on_whales import docker

from pyk8sdev import ClusterManager
from pyk8sdev import create_cluster
from pyk8sdev.config import ConfigFile


def _check_cluster_working(k8s: ClusterManager) -> None:
    nodes = k8s.kubectl(["get", "nodes"])
    assert len(nodes.get("items", [])) > 0
    pods = k8s.kubectl(["get", "pods", "--all-namespaces=true"])
    assert len(pods.get("items", [])) > 0


def test_context_manager() -> None:
    """Ensure a cached cluster is created when used as a context manager."""
    with no_thread_leaks(), create_cluster(ConfigFile(cluster_name="test-context-manager")) as k8s:
        _check_cluster_working(k8s)
    with pytest.raises(RuntimeError, match=r".* no such file or directory"):
        k8s.kubectl(["version"])
    for container in docker.container.list():  # pragma: no cover
        assert not container.name.startswith("proxy-")


def test_fixture(cached_k8s_cluster: ClusterManager) -> None:
    """Ensure we can get a working cluster using the pytest fixture.

    This must be the only fixture use in the tests otherwise multiple containers will fight for the same ports!
    """
    _check_cluster_working(cached_k8s_cluster)
