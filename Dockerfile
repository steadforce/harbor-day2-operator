# uv for the build host. A plain `COPY --from=<image>` would take the target platform's
# binary, which the build host cannot run without emulation.
FROM --platform=$BUILDPLATFORM ghcr.io/astral-sh/uv:0.13.14@sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8 AS uv

# Runs on the build host for every target platform: uv downloads the target's wheels
# directly, so multi-arch builds need no emulation. Keep the Python minor version in
# sync with the runtime image and with .python-version.
FROM --platform=$BUILDPLATFORM python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS build
COPY --from=uv /uv /usr/local/bin/uv

ARG TARGETARCH
WORKDIR /src
COPY pyproject.toml uv.lock ./
# Every dependency, also the transitive ones, comes from uv.lock as a hash-pinned wheel: --require-hashes
# refuses anything else and --only-binary refuses a source build (no compiler in this stage or in the image).
RUN case "$TARGETARCH" in \
      amd64) platform=x86_64-manylinux_2_28 ;; \
      arm64) platform=aarch64-manylinux_2_28 ;; \
      *) echo "unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac \
 && uv export --frozen --no-dev --no-emit-project --output-file requirements.txt \
 && uv pip install --target /app --no-deps --require-hashes --only-binary :all: \
      --python-version 3.13 --python-platform "$platform" -r requirements.txt

COPY src/harbor_day2_operator /app/harbor_day2_operator
RUN python -m compileall -q --invalidation-mode unchecked-hash /app

# No shell, no package manager: only the Python interpreter, its libraries and the program.
FROM gcr.io/distroless/python3-debian13:nonroot@sha256:ea9e345788506e3b546f48ac256f461ab4c98bd08360878ae27fb1ec500304f0
COPY --from=build /app /app
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1 JSON_LOGGING=True
ARG HARBOR_OPERATOR_VERSION=0.0.0-dev
ENV HARBOR_OPERATOR_VERSION=${HARBOR_OPERATOR_VERSION}
ENTRYPOINT ["python3", "-m", "harbor_day2_operator.harbor"]
