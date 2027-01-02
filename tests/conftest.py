"""pytest config for pyk8sdev testing."""

import platform

import pytest
from structlog_config import configure_logger

configure_logger(finalize_configuration=True, install_exception_hook=True)
platforms = {
    "arm64": "aarch64",
    "x86_64": "amd64",
}


@pytest.fixture
def talos_arch() -> str:
    """Get current platform architecture in format expected by talosctl GitHub releases."""
    return platforms[platform.machine()]
