"""pytest config for pyk8sdev testing."""

from structlog_config import configure_logger

configure_logger(finalize_configuration=True, install_exception_hook=True)
