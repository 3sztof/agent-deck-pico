# agent-deck devcontainer: edit, test, lint, commit and push. Based on 3sztofs-devcontainer.
# The board stays on the Mac: Docker Desktop can't pass USB through, so flashing, deploying
# and the bridge (`make deck`, the menu bar app) run on the host.
FROM mcr.microsoft.com/devcontainers/base:debian-12

ARG DEBIAN_FRONTEND=noninteractive

# ---- System packages, GitHub CLI, Node.js LTS ----
# gnupg: commits are signed with the host's key through a forwarded gpg-agent (no secret key
# inside the container). Node runs the OpenCode reporter's tests (node --test).
RUN apt-get update \
    && apt-get -y install --no-install-recommends \
        git curl ca-certificates unzip make jq ripgrep fd-find fzf bat gnupg \
    && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
        | dd of=/usr/share/keyrings/githubcli-archive-keyring.gpg \
    && chmod go+r /usr/share/keyrings/githubcli-archive-keyring.gpg \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
        > /etc/apt/sources.list.d/github-cli.list \
    && curl -fsSL https://deb.nodesource.com/setup_lts.x | bash - \
    && apt-get -y install --no-install-recommends gh nodejs \
    && apt-get clean -y && rm -rf /var/lib/apt/lists/*

# ---- uv + Python, system-wide ----
RUN curl -LsSf https://astral.sh/uv/install.sh | UV_INSTALL_DIR=/usr/local/bin sh \
    && UV_PYTHON_INSTALL_DIR=/usr/local/share/uv/python uv python install 3.13 --default \
    && PYTHON_BIN="$(find /usr/local/share/uv/python -path '*/bin/python3.[0-9]*' -not -name '*-config' -type f | sort -V | tail -1)" \
    && ln -sf "$PYTHON_BIN" /usr/local/bin/python3 \
    && ln -sf "$PYTHON_BIN" /usr/local/bin/python

ENV UV_PYTHON_INSTALL_DIR=/usr/local/share/uv/python \
    UV_TOOL_BIN_DIR=/usr/local/bin \
    UV_TOOL_DIR=/usr/local/share/uv/tools

# pre-commit runs the secret / PII scans before every commit (.pre-commit-config.yaml);
# its gitleaks hook uses this binary.
ARG GITLEAKS_VERSION=8.30.1
RUN uv tool install pre-commit \
    && ARCH=$(dpkg --print-architecture) \
    && case "$ARCH" in amd64) GL=x64 ;; arm64) GL=arm64 ;; *) echo "unsupported $ARCH" && exit 1 ;; esac \
    && curl -fsSL "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_${GL}.tar.gz" \
        | tar -xz -C /usr/local/bin gitleaks \
    && gitleaks version

# ---- OpenCode + zsh plugins, as the vscode user ----
USER vscode

RUN curl -fsSL https://opencode.ai/install | bash \
    && echo 'export PATH="/home/vscode/.opencode/bin:$PATH"' >> /home/vscode/.bashrc \
    && ZSH_CUSTOM="/home/vscode/.oh-my-zsh/custom" \
    && git clone --depth=1 https://github.com/zsh-users/zsh-autosuggestions \
        "$ZSH_CUSTOM/plugins/zsh-autosuggestions" \
    && git clone --depth=1 https://github.com/zsh-users/zsh-syntax-highlighting \
        "$ZSH_CUSTOM/plugins/zsh-syntax-highlighting" \
    && sudo chsh -s /usr/bin/zsh vscode

ENV PATH="/home/vscode/.opencode/bin:${PATH}"

USER root
