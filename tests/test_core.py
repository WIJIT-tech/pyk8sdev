"""Tests for code functionality."""

from typing import get_args

import pytest
from pydantic import ValidationError

from pyk8sdev import create_cluster
from pyk8sdev.config import ConfigFile
from pyk8sdev.config import Providers
from pyk8sdev.core import cluster_providers


def test_unknown_provider() -> None:
    """Ensure we get an error when using an invalid provider."""
    with pytest.raises(ValidationError, match="provider"):
        create_cluster(ConfigFile(provider="unknown"))  # ty: ignore[invalid-argument-type]


def test_all_providers_match() -> None:
    """Ensure that provider references are in sync."""
    assert set(cluster_providers.keys()) == set(get_args(Providers))
