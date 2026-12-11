ARG BASE_IMAGE=flyingrobots/rust-dev:1.96.0
FROM ${BASE_IMAGE}

USER root
ARG TARGETARCH
ARG NODE_VERSION=24.24.0
ARG PNPM_VERSION=10.30.0
ARG PLAYWRIGHT_VERSION=1.65.1
LABEL org.flyingrobots.role="browser-image"
ENV COREPACK_HOME=/usr/local/share/corepack \
    PLAYWRIGHT_BROWSERS_PATH=/scratch/ms-playwright

RUN set -eu; \
    case "$TARGETARCH" in \
      amd64) arch=x64; sum=e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17 ;; \
      arm64) arch=arm64; sum=1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31 ;; \
      *) echo "unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    curl -fsSL "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-${arch}.tar.xz" -o /tmp/node.tar.xz; \
    echo "$sum  /tmp/node.tar.xz" | sha256sum -c -; \
    tar -xJf /tmp/node.tar.xz --strip-components=1 -C /usr/local; \
    rm /tmp/node.tar.xz; \
    corepack enable pnpm; \
    corepack install --global "pnpm@${PNPM_VERSION}"; \
    npm install --global --ignore-scripts --no-audit --no-fund "playwright-core@${PLAYWRIGHT_VERSION}"; \
    playwright-core install-deps chromium firefox webkit; \
    chmod -R a+rX "$COREPACK_HOME"; \
    rm -rf /var/lib/apt/lists/* /tmp/home/.npm; \
    test ! -e "$PLAYWRIGHT_BROWSERS_PATH"

ENV COREPACK_ENABLE_NETWORK=0
USER 10001:10001
