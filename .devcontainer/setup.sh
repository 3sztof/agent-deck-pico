#!/usr/bin/env bash
# postCreateCommand: idempotent. Opencode config, zsh, gpg forwarding, git, pre-commit.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "--- opencode ---"
if ! command -v opencode &>/dev/null; then
    curl -fsSL https://opencode.ai/install | bash  # the image has it; safety net
fi
OPENCODE_CONFIG_DIR="$HOME/.config/opencode"
mkdir -p "$OPENCODE_CONFIG_DIR/skills"
[ -f "$OPENCODE_CONFIG_DIR/AGENTS.md" ] || cp "$SCRIPT_DIR/opencode/AGENTS.md" "$OPENCODE_CONFIG_DIR/"
for skill_dir in "$SCRIPT_DIR/opencode/skills"/*/; do
    name="$(basename "$skill_dir")"
    [ -d "$OPENCODE_CONFIG_DIR/skills/$name" ] || cp -r "$skill_dir" "$OPENCODE_CONFIG_DIR/skills/$name"
done
# The repo's own skill (pico-display-micropython) is found in .agents/skills by OpenCode.

echo "--- zsh ---"
cp "$SCRIPT_DIR/zshrc" "$HOME/.zshrc"

echo "--- gpg ---"
# VS Code forwards the host's gpg-agent; gpg here only needs the public key to sign with it.
# Import it from GitHub by the key id in the repo's git config (no secret key in here).
KEY_ID="$(git -C "$WORKSPACE" config --get user.signingkey || true)"
if [ -n "$KEY_ID" ] && ! gpg --list-keys "$KEY_ID" &>/dev/null; then
    OWNER="$(git -C "$WORKSPACE" remote get-url origin 2>/dev/null | sed -E 's#.*github.com[:/]([^/]+)/.*#\1#')"
    if [ -n "$OWNER" ] && curl -fsSL "https://github.com/$OWNER.gpg" | gpg --import 2>/dev/null; then
        echo "  imported the public keys of $OWNER from GitHub"
    else
        echo "  could not import public key $KEY_ID: signing will fail until you do"
    fi
fi
gpg --list-keys "$KEY_ID" &>/dev/null && echo "  signing key $KEY_ID available"

echo "--- git ---"
git config --global --add safe.directory "$WORKSPACE" 2>/dev/null || true
# Identity and signing come from the repo's own .git/config (mounted from the host).

echo "--- pre-commit ---"
(cd "$WORKSPACE" && pre-commit install --install-hooks) || echo "  pre-commit install failed"

cat <<'EOF'

  devcontainer ready
    opencode          (then /connect)
    gh auth login     (to push)
    make check        lint + compile device code
    make test-host    host tests (bridge, tray, reporter)

EOF
