"""Tests for k8s utils."""

import datetime as dt

import pytest
from pyleak import no_thread_leaks

from pyk8sdev import create_cluster
from pyk8sdev.config import ConfigFile
from pyk8sdev.exceptions import ApplyResourceTimedOutError
from pyk8sdev.k8s.utils import wait_for_created


def test_wait_for_created() -> None:
    """Ensure wait_for_created is fully exercised."""
    name = "test-wait-for-created"
    with no_thread_leaks(), create_cluster(ConfigFile(cluster_name=name)) as cached_k8s_cluster:
        # True positive (list)
        wait_for_created(cached_k8s_cluster, "-l k8s-app=kube-dns", namespace="kube-system")

        # True positive (single)
        wait_for_created(cached_k8s_cluster, "kube-dns", kind="service", namespace="kube-system")

        # True negative
        timeout = 3
        start_time = dt.datetime.now(tz=dt.UTC)
        with pytest.raises(ApplyResourceTimedOutError):
            wait_for_created(cached_k8s_cluster, "pod", timeout=timeout)
        assert dt.datetime.now(tz=dt.UTC) - start_time < dt.timedelta(seconds=timeout + 1)
