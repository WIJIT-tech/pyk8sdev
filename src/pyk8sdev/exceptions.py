"""Exceptions for pyk8sdev."""


class PyK8sDevError(Exception):
    """Common exception class for all custom exceptions."""


class CantNameOCIRepoError(ValueError, PyK8sDevError):
    """Can't name an OCI repository."""

    def __init__(self) -> None:
        """Can't name an OCI repository."""
        super(ValueError, self).__init__("Can't name an OCI repository.")


class MustNameNonOCIRepoError(ValueError, PyK8sDevError):
    """Non-OCI repositories require a name."""

    def __init__(self) -> None:
        """Non-OCI repositories require a name."""
        super(ValueError, self).__init__("Non-OCI repositories require a name.")


class BinaryNotFoundError(RuntimeError, PyK8sDevError):
    """Could not find binary in $PATH."""

    def __init__(self, binary: str):
        """Could not find binary in $PATH."""
        super(RuntimeError, self).__init__(f"{binary} not found in PATH.")


class UnknownApplyTypeError(TypeError, PyK8sDevError):
    """Apply input must be of type Path or dict."""

    def __init__(self, actual_type: type):
        """Apply input must be of type Path or dict."""
        super(TypeError, self).__init__(f"Input must be of type Path or dict, was {actual_type}")


class UnknownKindConfigError(RuntimeError, PyK8sDevError):
    """kind provider config format is not known.

    https://kind.sigs.k8s.io/docs/user/local-registry/
    """

    def __init__(self) -> None:
        """Kind provider config must include containerdConfigPatches for local registries."""
        super(RuntimeError, self).__init__(
            "kind provider config format is not known. See: https://kind.sigs.k8s.io/docs/user/local-registry/"
        )


class UnknownResourceError(TypeError, PyK8sDevError):
    """Unknown resource type."""

    def __init__(self) -> None:
        """Unknown resource type."""
        super(TypeError, self).__init__("Unknown resource type.")


class ApplyResourceTimedOutError(TimeoutError, PyK8sDevError):
    """Timeout waiting for resource."""

    def __init__(self, kind: str, namespace: str, selector: str):
        """Timeout waiting for resource."""
        super(TimeoutError, self).__init__(f"Timeout waiting for {kind} {namespace}/{selector}.")


class MissingKernelModuleError(RuntimeError, PyK8sDevError):
    """br_netfilter module must be loaded for talosctl to create a working cluster."""

    def __init__(self) -> None:
        """br_netfilter module must be loaded for talosctl to create a working cluster."""
        super(RuntimeError, self).__init__(
            "br_netfilter module must be loaded for talosctl to create a working cluster."
        )


class TalosTooOldError(RuntimeError, PyK8sDevError):
    """talosctl version is older than supported."""

    def __init__(self) -> None:
        """Talosctl version is older than supported."""
        super(RuntimeError, self).__init__("talosctl version is older than supported.")
