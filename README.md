# pyk8sdev

> A development tool for creating Kubernetes clusters and syncing code changes to the cluster

This tool is similar to the functionality of [pytest-kubernetes](https://github.com/Blueshoe/pytest-kubernetes), adding
support for caching container images, a CLI tool for spinning up a cluster during development, and support for
automatically syncing changes to the cluster.

## Features

- Creates Kubernetes clusters with container caching to speed up development cycles
- Watches for code changes and syncs changes to the cluster
- talosctl provider for pytest-kubernetes
- Provides pytest fixtures
- Standalone CLI tool
- Optional TUI tool

> Only supports talosctl and kind providers

## Installation

Install pyk8sdev for use as a pytest fixture or with the simple CLI in your project:

```bash
uv add pyk8sdev
```

To install the full TUI tool:

```bash
uv tool install "pyk8sdev[tui]"
```

To use the `talosctl-qemu` provider, you must ensure the following `/etc/sudoers.d/talosctl` exists:

```text
# Preserve HOME so ~/.talos and ~/.kube are used instead of /root
Defaults!/usr/bin/talosctl env_keep += "HOME KUBECONFIG TALOSCONFIG"

# Allow passwordless execution of talosctl for QEMU cluster lifecycle for members of wheel group
%wheel ALL=(root) NOPASSWD: /usr/bin/talosctl cluster create qemu*, /usr/bin/talosctl cluster destroy*, /usr/bin/talosctl cluster show*
```

To use the `talosctl-dev` provider, you must ensure the following `/etc/sudoers.d/talosctl` exists:

```text
# Preserve HOME so ~/.talos and ~/.kube are used instead of /root
Defaults!/usr/bin/talosctl env_keep += "HOME KUBECONFIG TALOSCONFIG"

# Allow passwordless execution of talosctl for dev cluster lifecycle for members of wheel group
%wheel ALL=(root) NOPASSWD: /usr/bin/talosctl cluster create dev*, /usr/bin/talosctl cluster destroy*, /usr/bin/talosctl cluster show*
```

## Usage

### Standalone CLI

```bash
pyk8sdev
```

### As pytest plugin

```python
from pyk8sdev import ClusterManager


def test_cluster(cached_k8s_cluster: ClusterManager):
    nodes = cached_k8s_cluster.kubectl(["get", "nodes"])
    assert len(nodes.get("items", [])) > 0
```

## Configuration

Configuration is managed through `.pyk8sdev.yaml` in your project root:

```yaml
cluster_name: test
provider: kind
api_version: 1.37.0
provider_config: tests/kind.yaml
containers:
  - name: my-app
    tag: latest
    containerfile: Containerfile
    directory: .
resources:
  - source: |-
      https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.7.1/standard-install.yaml
  - name: cilium
    namespace: kube-system
    version: 1.20.6
    repository_url: oci://quay.io/cilium/charts/cilium
    values_override: |-
      ---
      image:
        pullPolicy: IfNotPresent
      ipam:
        mode: kubernetes
  - source: tests/manifests.yaml
  - name: my-app
    directory: charts/my-app
    values_file: tests/values.yaml
  - command: /usr/local/bin/telepresence helm install
```

All relative paths are relative to the configuration file's directory. Containers are built before resources are
applied. Containers and resources are applied in the order they are listed. A schema can be created to assist in
managing the config using:

```shell
pyk8sdev --schema
```

The schema will have the same path and name as the config you provide, but with the `.schema.json` extension.

## License

This project is licensed under the Apache-2.0 License - see the [LICENSE](./LICENSE) file for details.

## Contributing

PRs are welcome!
