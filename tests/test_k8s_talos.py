"""Tests for custom Talos Kubernetes provider."""

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pyk8sdev.k8s.talos import TalosDevManagerBase
from pyk8sdev.k8s.talos import TalosManagerBase
from pyk8sdev.k8s.talos import TalosQemuManagerBase

if TYPE_CHECKING:  # pragma: no cover
    import py


@pytest.mark.parametrize("cluster_type", [TalosManagerBase, TalosQemuManagerBase, TalosDevManagerBase])
def test_talos(cluster_type: type[TalosManagerBase], talos_arch: str, tmpdir: py.path.local) -> None:
    """Ensure that cluster can be created and destroyed."""
    cache_dir = tmpdir.mkdir(f"test_talos_{cluster_type.__name__}")
    cluster = cluster_type(
        cache_providers=[],
        cache_dir=Path(cache_dir),
        api_version="1.38.0",
        # Can't rely on user having _out files ready to go, so pull ISO from github instead
        extra_cluster_options=[
            "--iso-path",
            f"https://github.com/siderolabs/talos/releases/download/{TalosDevManagerBase.version()}/metal-{talos_arch}.iso",
            "--with-apply-config=true",
        ]
        if cluster_type is TalosDevManagerBase
        else [],
    )
    try:
        cluster.start()
        proc = cluster._exec(["cluster", "show", "--name", cluster.cluster_name, "--provisioner", cluster.provisioner])
        assert proc.returncode == 0, proc.stderr
        assert f"{cluster.cluster_name}-controlplane-1" in proc.stdout
        nodes = cluster.kubectl(["get", "nodes"])
        assert isinstance(nodes, dict)
        assert len(nodes.get("items", [])) > 0
        pods = cluster.kubectl(["get", "pods", "--all-namespaces=true"])
        assert isinstance(pods, dict)
        assert len(pods.get("items", [])) > 0
    finally:
        cluster.stop()
    assert not cluster.talosconfig.exists()
    assert not cluster.kubeconfig.exists()


# TODO(MR): test with provider_config included
# https://github.com/WIJIT-tech/pyk8sdev/issues/2
