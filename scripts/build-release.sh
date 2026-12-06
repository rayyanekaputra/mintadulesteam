#!/bin/sh
# Build the standalone linux binary: dist/mintadulesteam-linux-x86_64
#
#   ./scripts/build-release.sh            build on this machine
#   ./scripts/build-release.sh --container  build inside an old-glibc image (podman or docker),
#                                         so the binary also runs on older distros
set -eu
cd "$(dirname "$0")/.."
ARCH="$(uname -m)"
NAME="mintadulesteam-linux-$ARCH"

if [ "${1:-}" = "--container" ]; then
    ENGINE="$(command -v podman || command -v docker || true)"
    [ -n "$ENGINE" ] || { echo "need podman or docker for --container" >&2; exit 1; }
    # debian bullseye = glibc 2.31; runs on most distros from ~2020 on
    exec "$ENGINE" run --rm -v "$PWD:/src:Z" -w /src docker.io/library/python:3.12-slim-bullseye sh -c '
        apt-get update -qq && apt-get install -y -qq binutils curl >/dev/null &&
        curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null &&
        export PATH="$HOME/.local/bin:$PATH" UV_PROJECT_ENVIRONMENT=/tmp/venv &&
        ./scripts/build-release.sh'
fi

uv sync --frozen
uv run pytest -q
uv run pyinstaller --noconfirm --clean --onefile \
    --name "$NAME" \
    --add-data "src/mintadulesteam/assets:mintadulesteam/assets" \
    --collect-submodules mintadulesteam \
    scripts/entry.py
(cd dist && sha256sum "$NAME" > "$NAME.sha256")
echo "built dist/$NAME"
ldd --version | head -1 | sed 's/^/built against: /'
