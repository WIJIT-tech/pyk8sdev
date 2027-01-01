"""Tests for custom Kind Kubernetes provider."""

from pathlib import Path
from typing import TYPE_CHECKING

from pyk8sdev.k8s.kind import KindManagerBase

if TYPE_CHECKING:  # pragma: no cover
    import py


def test_kind(tmpdir: py.path.local) -> None:
    """Ensure that cluster can be created and destroyed."""
    cache_dir = tmpdir.mkdir(f"test_kind_{KindManagerBase.__name__}")
    cluster = KindManagerBase(
        cache_providers=[],
        cache_dir=Path(cache_dir),
        api_version="1.37.0",
    )
    try:
        cluster.start()
        nodes = cluster.kubectl(["get", "nodes"])
        assert isinstance(nodes, dict)
        assert len(nodes.get("items", [])) > 0
        pods = cluster.kubectl(["get", "pods", "--all-namespaces=true"])
        assert isinstance(pods, dict)
        assert len(pods.get("items", [])) > 0
    finally:
        cluster.stop()
    assert not cluster.kubeconfig.exists()
