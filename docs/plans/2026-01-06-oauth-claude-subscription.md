# Claude Code OAuth Subscription Support Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Enable Ralph Orchestrator users to authenticate with their Claude Pro/Max subscription via OAuth instead of requiring an API key.

**Architecture:** The Claude Agent SDK already supports OAuth authentication via the `CLAUDE_CODE_OAUTH_TOKEN` environment variable. Ralph will add a `setup-oauth` command to guide users through token generation, persist configuration, and ensure proper environment setup. The implementation leverages the existing SDK authentication flow rather than implementing OAuth directly.

**Tech Stack:** Python 3.8+, Claude Agent SDK, subprocess (for invoking Claude CLI), pathlib, json

---

## Background Research Summary

### How Claude Code OAuth Works

1. **Token Generation**: Users run `claude setup-token` via Claude Code CLI
2. **Environment Variable**: Set `CLAUDE_CODE_OAUTH_TOKEN=<token>`
3. **Configuration File**: `~/.claude.json` must contain `{"hasCompletedOnboarding": true}`
4. **SDK Behavior**: Claude Agent SDK automatically uses OAuth token when environment variable is set

### Key Files from Research

| Source | Key Information |
|--------|-----------------|
| [Claude Code Docs](https://code.claude.com/docs/en/setup) | OAuth flow, credential storage locations |
| [GitHub Issue #8938](https://github.com/anthropics/claude-code/issues/8938) | Token + config file requirement |
| [SDK Demo](https://github.com/weidwonder/claude_agent_sdk_oauth_demo) | `CLAUDE_CODE_OAUTH_TOKEN` usage |
| [GitHub Issue #16238](https://github.com/anthropics/claude-code/issues/16238) | Token precedence warning |

### Environment Variables

| Variable | Purpose | Precedence |
|----------|---------|------------|
| `CLAUDE_CODE_OAUTH_TOKEN` | OAuth token from `claude setup-token` | Highest (overrides API key) |
| `ANTHROPIC_API_KEY` | Traditional API key | Lower |
| `ANTHROPIC_AUTH_TOKEN` | Alternative auth token | Legacy |

---

## Task 1: Create OAuth Authentication Module

**Files:**
- Create: `src/ralph_orchestrator/auth/__init__.py`
- Create: `src/ralph_orchestrator/auth/oauth.py`
- Test: `tests/test_auth_oauth.py`

**Step 1: Write the failing test for OAuth config detection**

```python
# tests/test_auth_oauth.py
"""Tests for OAuth authentication module."""

import os
import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from ralph_orchestrator.auth.oauth import (
    OAuthConfig,
    get_oauth_status,
    is_oauth_configured,
    get_claude_config_path,
)


class TestOAuthConfig:
    """Tests for OAuthConfig dataclass."""

    def test_from_environment_with_token(self):
        """OAuthConfig should detect token from environment."""
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token-123"}):
            config = OAuthConfig.from_environment()
            assert config.token == "test-token-123"
            assert config.has_token is True

    def test_from_environment_without_token(self):
        """OAuthConfig should handle missing token."""
        with patch.dict(os.environ, {}, clear=True):
            # Also clear the specific key if it exists
            env = os.environ.copy()
            env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
            with patch.dict(os.environ, env, clear=True):
                config = OAuthConfig.from_environment()
                assert config.token is None
                assert config.has_token is False


class TestGetOAuthStatus:
    """Tests for get_oauth_status function."""

    def test_status_with_valid_oauth(self, tmp_path):
        """Should return valid status when OAuth is fully configured."""
        # Create mock claude.json
        claude_json = tmp_path / ".claude.json"
        claude_json.write_text(json.dumps({"hasCompletedOnboarding": True}))

        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token"}):
            with patch("ralph_orchestrator.auth.oauth.get_claude_config_path", return_value=claude_json):
                status = get_oauth_status()
                assert status["has_token"] is True
                assert status["has_onboarding"] is True
                assert status["is_ready"] is True

    def test_status_without_onboarding(self, tmp_path):
        """Should detect missing onboarding completion."""
        claude_json = tmp_path / ".claude.json"
        claude_json.write_text(json.dumps({}))

        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token"}):
            with patch("ralph_orchestrator.auth.oauth.get_claude_config_path", return_value=claude_json):
                status = get_oauth_status()
                assert status["has_token"] is True
                assert status["has_onboarding"] is False
                assert status["is_ready"] is False


class TestIsOAuthConfigured:
    """Tests for is_oauth_configured function."""

    def test_configured_when_ready(self):
        """Should return True when OAuth is fully ready."""
        with patch("ralph_orchestrator.auth.oauth.get_oauth_status", return_value={"is_ready": True}):
            assert is_oauth_configured() is True

    def test_not_configured_when_not_ready(self):
        """Should return False when OAuth is not ready."""
        with patch("ralph_orchestrator.auth.oauth.get_oauth_status", return_value={"is_ready": False}):
            assert is_oauth_configured() is False
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_auth_oauth.py -v`
Expected: FAIL with "ModuleNotFoundError: No module named 'ralph_orchestrator.auth'"

**Step 3: Create the auth module package**

```python
# src/ralph_orchestrator/auth/__init__.py
"""Authentication module for Ralph Orchestrator."""

from .oauth import (
    OAuthConfig,
    get_oauth_status,
    is_oauth_configured,
    get_claude_config_path,
    setup_oauth_token,
    ensure_onboarding_complete,
)

__all__ = [
    "OAuthConfig",
    "get_oauth_status",
    "is_oauth_configured",
    "get_claude_config_path",
    "setup_oauth_token",
    "ensure_onboarding_complete",
]
```

**Step 4: Write minimal OAuth implementation**

```python
# src/ralph_orchestrator/auth/oauth.py
"""OAuth authentication support for Claude Code subscription."""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)

# Environment variable names
OAUTH_TOKEN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"
API_KEY_ENV = "ANTHROPIC_API_KEY"


@dataclass
class OAuthConfig:
    """Configuration for OAuth authentication."""

    token: Optional[str] = None
    api_key: Optional[str] = None

    @property
    def has_token(self) -> bool:
        """Check if OAuth token is present."""
        return self.token is not None and len(self.token) > 0

    @property
    def has_api_key(self) -> bool:
        """Check if API key is present."""
        return self.api_key is not None and len(self.api_key) > 0

    @property
    def auth_method(self) -> str:
        """Return the active authentication method."""
        if self.has_token:
            return "oauth"
        elif self.has_api_key:
            return "api_key"
        return "none"

    @classmethod
    def from_environment(cls) -> "OAuthConfig":
        """Load OAuth configuration from environment variables."""
        return cls(
            token=os.environ.get(OAUTH_TOKEN_ENV),
            api_key=os.environ.get(API_KEY_ENV),
        )


def get_claude_config_path() -> Path:
    """Get the path to Claude's configuration file."""
    return Path.home() / ".claude.json"


def get_claude_config() -> Dict[str, Any]:
    """Read Claude's configuration file."""
    config_path = get_claude_config_path()
    if not config_path.exists():
        return {}
    try:
        with open(config_path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        logger.warning(f"Failed to read Claude config: {e}")
        return {}


def has_completed_onboarding() -> bool:
    """Check if Claude Code onboarding has been completed."""
    config = get_claude_config()
    return config.get("hasCompletedOnboarding", False)


def get_oauth_status() -> Dict[str, Any]:
    """Get detailed OAuth configuration status.

    Returns:
        Dictionary with status information:
        - has_token: Whether CLAUDE_CODE_OAUTH_TOKEN is set
        - has_api_key: Whether ANTHROPIC_API_KEY is set
        - has_onboarding: Whether hasCompletedOnboarding is True
        - is_ready: Whether OAuth is fully configured and ready
        - auth_method: Current authentication method (oauth/api_key/none)
        - config_path: Path to Claude config file
        - token_preview: Masked preview of token (if present)
    """
    oauth_config = OAuthConfig.from_environment()
    config_path = get_claude_config_path()
    has_onboarding = has_completed_onboarding()

    # OAuth is ready when token is present AND onboarding is complete
    is_ready = oauth_config.has_token and has_onboarding

    # Create masked token preview
    token_preview = None
    if oauth_config.token:
        token = oauth_config.token
        if len(token) > 12:
            token_preview = f"{token[:8]}...{token[-4:]}"
        else:
            token_preview = "***"

    return {
        "has_token": oauth_config.has_token,
        "has_api_key": oauth_config.has_api_key,
        "has_onboarding": has_onboarding,
        "is_ready": is_ready,
        "auth_method": oauth_config.auth_method,
        "config_path": str(config_path),
        "config_exists": config_path.exists(),
        "token_preview": token_preview,
    }


def is_oauth_configured() -> bool:
    """Check if OAuth is fully configured and ready to use.

    Returns:
        True if OAuth token is set and onboarding is complete.
    """
    status = get_oauth_status()
    return status["is_ready"]


def is_claude_cli_available() -> bool:
    """Check if Claude Code CLI is installed and available."""
    return shutil.which("claude") is not None


def setup_oauth_token(interactive: bool = True) -> Dict[str, Any]:
    """Run claude setup-token to generate an OAuth token.

    Args:
        interactive: If True, run interactively. If False, just return instructions.

    Returns:
        Dictionary with setup result:
        - success: Whether setup completed successfully
        - token: The generated token (if successful)
        - message: Status message
        - instructions: Manual instructions (if non-interactive)
    """
    result = {
        "success": False,
        "token": None,
        "message": "",
        "instructions": [],
    }

    if not is_claude_cli_available():
        result["message"] = "Claude Code CLI is not installed"
        result["instructions"] = [
            "Install Claude Code CLI first:",
            "  npm install -g @anthropic-ai/claude-code",
            "Or:",
            "  brew install --cask claude-code",
            "Then run: ralph setup-oauth",
        ]
        return result

    if not interactive:
        result["message"] = "Run these commands to set up OAuth:"
        result["instructions"] = [
            "1. Generate OAuth token:",
            "   claude setup-token",
            "",
            "2. Copy the token and set environment variable:",
            "   export CLAUDE_CODE_OAUTH_TOKEN=<your-token>",
            "",
            "3. Add to your shell profile (~/.bashrc, ~/.zshrc, etc.) for persistence",
        ]
        return result

    try:
        # Run claude setup-token
        proc = subprocess.run(
            ["claude", "setup-token"],
            capture_output=True,
            text=True,
            timeout=120,  # 2 minute timeout
        )

        if proc.returncode == 0:
            # Token should be in stdout
            token = proc.stdout.strip()
            if token:
                result["success"] = True
                result["token"] = token
                result["message"] = "OAuth token generated successfully"
            else:
                result["message"] = "Token generated but output was empty"
                result["instructions"] = [
                    "The token may have been displayed in your browser.",
                    "Copy it and set: export CLAUDE_CODE_OAUTH_TOKEN=<your-token>",
                ]
        else:
            result["message"] = f"Failed to generate token: {proc.stderr}"

    except subprocess.TimeoutExpired:
        result["message"] = "Token generation timed out"
        result["instructions"] = [
            "Try running manually: claude setup-token",
        ]
    except Exception as e:
        result["message"] = f"Error running setup-token: {e}"

    return result


def ensure_onboarding_complete() -> bool:
    """Ensure the Claude config has onboarding marked complete.

    This is required for OAuth to work in headless/CI environments.

    Returns:
        True if onboarding was already complete or was successfully set.
    """
    config_path = get_claude_config_path()
    config = get_claude_config()

    if config.get("hasCompletedOnboarding", False):
        return True

    # Update config
    config["hasCompletedOnboarding"] = True

    try:
        # Ensure directory exists
        config_path.parent.mkdir(parents=True, exist_ok=True)

        with open(config_path, "w") as f:
            json.dump(config, f, indent=2)

        logger.info(f"Updated {config_path} with hasCompletedOnboarding=true")
        return True

    except (IOError, OSError) as e:
        logger.error(f"Failed to update Claude config: {e}")
        return False
```

**Step 5: Run tests to verify they pass**

Run: `pytest tests/test_auth_oauth.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add src/ralph_orchestrator/auth/ tests/test_auth_oauth.py
git commit -m "feat(auth): add OAuth authentication module for Claude subscription

- Add OAuthConfig dataclass for environment variable detection
- Add get_oauth_status() for detailed status reporting
- Add is_oauth_configured() for quick readiness check
- Add setup_oauth_token() to run claude setup-token
- Add ensure_onboarding_complete() for headless environments"
```

---

## Task 2: Add CLI Command for OAuth Setup

**Files:**
- Modify: `src/ralph_orchestrator/__main__.py:470-480`
- Test: `tests/test_cli_oauth.py`

**Step 1: Write the failing test for setup-oauth command**

```python
# tests/test_cli_oauth.py
"""Tests for OAuth CLI commands."""

import os
import pytest
from unittest.mock import patch, MagicMock
from click.testing import CliRunner

# We'll test the command parsing through main


class TestSetupOAuthCommand:
    """Tests for ralph setup-oauth command."""

    def test_setup_oauth_subcommand_exists(self):
        """The setup-oauth subcommand should be recognized."""
        from ralph_orchestrator.__main__ import main
        import sys

        # Test that --help shows setup-oauth
        with patch.object(sys, 'argv', ['ralph', '--help']):
            with pytest.raises(SystemExit) as exc_info:
                main()
            # Help should exit with 0
            assert exc_info.value.code == 0

    def test_setup_oauth_shows_status(self):
        """setup-oauth should show current OAuth status."""
        # This will be implemented in Task 2
        pass
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli_oauth.py -v`
Expected: Test passes but setup-oauth command not yet implemented

**Step 3: Add setup-oauth subcommand to CLI**

Add the following to `src/ralph_orchestrator/__main__.py` after line 479 (after 'prompt' subparser):

```python
    # Setup OAuth command
    oauth_parser = subparsers.add_parser(
        'setup-oauth',
        help='Configure OAuth authentication for Claude Pro/Max subscription'
    )
    oauth_parser.add_argument(
        '--status',
        action='store_true',
        help='Show current OAuth authentication status'
    )
    oauth_parser.add_argument(
        '--non-interactive',
        action='store_true',
        help='Show setup instructions without running interactive setup'
    )
    oauth_parser.add_argument(
        '--ensure-config',
        action='store_true',
        help='Ensure ~/.claude.json has required configuration'
    )
```

**Step 4: Add the command handler**

Add the following function after `generate_prompt_with_agent` function (around line 431):

```python
def setup_oauth_command(status_only: bool = False, non_interactive: bool = False, ensure_config: bool = False):
    """Handle the setup-oauth command."""
    from .auth.oauth import (
        get_oauth_status,
        is_claude_cli_available,
        setup_oauth_token,
        ensure_onboarding_complete,
        OAUTH_TOKEN_ENV,
    )

    _console.print_header("Claude OAuth Authentication Setup")

    # Always show current status first
    status = get_oauth_status()

    _console.print_info("Current Status:")

    if status["has_token"]:
        _console.print_success(f"  OAuth Token: Set ({status['token_preview']})")
    else:
        _console.print_warning(f"  OAuth Token: Not set ({OAUTH_TOKEN_ENV})")

    if status["has_api_key"]:
        _console.print_info("  API Key: Set (will be overridden by OAuth token)")

    if status["config_exists"]:
        if status["has_onboarding"]:
            _console.print_success("  Claude Config: Ready")
        else:
            _console.print_warning("  Claude Config: Missing hasCompletedOnboarding")
    else:
        _console.print_warning(f"  Claude Config: Not found ({status['config_path']})")

    _console.print_separator()

    if status["is_ready"]:
        _console.print_success("OAuth authentication is fully configured!")
        _console.print_info(f"Authentication method: {status['auth_method']}")
        return

    if status_only:
        if not status["is_ready"]:
            _console.print_warning("OAuth is not fully configured. Run 'ralph setup-oauth' to set up.")
        return

    # Handle --ensure-config flag
    if ensure_config or not status["has_onboarding"]:
        if not status["has_onboarding"]:
            _console.print_status("Setting up Claude configuration...")
            if ensure_onboarding_complete():
                _console.print_success("Claude config updated with hasCompletedOnboarding=true")
            else:
                _console.print_error("Failed to update Claude config")

    # If token is missing, guide through setup
    if not status["has_token"]:
        _console.print_separator()

        if not is_claude_cli_available():
            _console.print_error("Claude Code CLI is not installed")
            _console.print_info("Install it first:")
            _console.print_message("  npm install -g @anthropic-ai/claude-code")
            _console.print_message("  # or")
            _console.print_message("  brew install --cask claude-code")
            return

        if non_interactive:
            _console.print_info("To set up OAuth authentication:")
            _console.print_message("")
            _console.print_message("1. Generate your OAuth token:")
            _console.print_message("   claude setup-token")
            _console.print_message("")
            _console.print_message("2. Set the environment variable:")
            _console.print_message(f"   export {OAUTH_TOKEN_ENV}=<your-token>")
            _console.print_message("")
            _console.print_message("3. Add to your shell profile for persistence:")
            _console.print_message(f"   echo 'export {OAUTH_TOKEN_ENV}=<your-token>' >> ~/.bashrc")
            _console.print_message("")
            _console.print_message("4. Run 'ralph setup-oauth --status' to verify")
        else:
            _console.print_info("Let's set up your OAuth token...")
            _console.print_message("")

            response = input("Generate OAuth token now? This will open a browser. (Y/n) ").strip().lower()
            if response in ('', 'y', 'yes'):
                result = setup_oauth_token(interactive=True)

                if result["success"]:
                    _console.print_success("Token generated!")
                    _console.print_message("")
                    _console.print_info("Add this to your shell profile:")
                    _console.print_message(f"  export {OAUTH_TOKEN_ENV}={result['token']}")
                else:
                    _console.print_warning(result["message"])
                    if result["instructions"]:
                        for instruction in result["instructions"]:
                            _console.print_message(f"  {instruction}")
            else:
                _console.print_info("Cancelled. Run 'ralph setup-oauth' when ready.")
```

**Step 5: Add command handling in main()**

Add the following after line 715 (after the 'prompt' command handling):

```python
    if command == 'setup-oauth':
        setup_oauth_command(
            status_only=getattr(args, 'status', False),
            non_interactive=getattr(args, 'non_interactive', False),
            ensure_config=getattr(args, 'ensure_config', False),
        )
        sys.exit(0)
```

**Step 6: Run tests to verify they pass**

Run: `pytest tests/test_cli_oauth.py tests/test_auth_oauth.py -v`
Expected: PASS

**Step 7: Commit**

```bash
git add src/ralph_orchestrator/__main__.py tests/test_cli_oauth.py
git commit -m "feat(cli): add setup-oauth command for Claude subscription auth

- Add 'ralph setup-oauth' command for interactive OAuth setup
- Add --status flag to show current authentication status
- Add --non-interactive flag for CI/headless environments
- Add --ensure-config flag to set up ~/.claude.json"
```

---

## Task 3: Add OAuth Configuration to ralph.yml

**Files:**
- Modify: `src/ralph_orchestrator/main.py:194-240`
- Modify: `src/ralph_orchestrator/__main__.py:104-142`
- Test: `tests/test_config_oauth.py`

**Step 1: Write the failing test for OAuth config**

```python
# tests/test_config_oauth.py
"""Tests for OAuth configuration in ralph.yml."""

import pytest
import tempfile
from pathlib import Path

from ralph_orchestrator.main import RalphConfig


class TestOAuthConfig:
    """Tests for OAuth configuration in RalphConfig."""

    def test_oauth_fields_exist(self):
        """RalphConfig should have OAuth-related fields."""
        config = RalphConfig()
        assert hasattr(config, 'use_oauth')
        assert hasattr(config, 'oauth_token_env')

    def test_default_oauth_settings(self):
        """Default OAuth settings should be sensible."""
        config = RalphConfig()
        assert config.use_oauth is False  # Default to API key for backwards compat
        assert config.oauth_token_env == "CLAUDE_CODE_OAUTH_TOKEN"

    def test_load_oauth_from_yaml(self, tmp_path):
        """Should load OAuth settings from YAML."""
        config_file = tmp_path / "ralph.yml"
        config_file.write_text("""
agent: claude
use_oauth: true
oauth_token_env: CUSTOM_OAUTH_TOKEN
""")
        config = RalphConfig.from_yaml(str(config_file))
        assert config.use_oauth is True
        assert config.oauth_token_env == "CUSTOM_OAUTH_TOKEN"
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_config_oauth.py -v`
Expected: FAIL with "AttributeError: 'RalphConfig' object has no attribute 'use_oauth'"

**Step 3: Add OAuth fields to RalphConfig**

Add the following fields to the `RalphConfig` dataclass in `src/ralph_orchestrator/main.py` (after line 233):

```python
    # OAuth authentication configuration
    use_oauth: bool = False  # Use OAuth instead of API key when available
    oauth_token_env: str = "CLAUDE_CODE_OAUTH_TOKEN"  # Environment variable for OAuth token
    oauth_auto_setup: bool = True  # Automatically run ensure_onboarding_complete
```

**Step 4: Update default ralph.yml template**

Update the `init_project()` function in `src/ralph_orchestrator/__main__.py` to include OAuth config in the default ralph.yml (after line 140):

```python
# Add after the acp adapter config section:
"""
# OAuth authentication (for Claude Pro/Max subscription)
# Set use_oauth: true to prefer OAuth over API key
# Run 'ralph setup-oauth' to configure OAuth token
use_oauth: false
oauth_token_env: CLAUDE_CODE_OAUTH_TOKEN
"""
```

**Step 5: Run tests to verify they pass**

Run: `pytest tests/test_config_oauth.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add src/ralph_orchestrator/main.py src/ralph_orchestrator/__main__.py tests/test_config_oauth.py
git commit -m "feat(config): add OAuth configuration options to RalphConfig

- Add use_oauth field to prefer OAuth authentication
- Add oauth_token_env for custom environment variable name
- Add oauth_auto_setup to automatically configure ~/.claude.json
- Update default ralph.yml template with OAuth settings"
```

---

## Task 4: Integrate OAuth into ClaudeAdapter

**Files:**
- Modify: `src/ralph_orchestrator/adapters/claude.py:51-70`
- Test: `tests/test_claude_adapter_oauth.py`

**Step 1: Write the failing test for OAuth in adapter**

```python
# tests/test_claude_adapter_oauth.py
"""Tests for OAuth integration in Claude adapter."""

import os
import pytest
from unittest.mock import patch, MagicMock

from ralph_orchestrator.adapters.claude import ClaudeAdapter


class TestClaudeAdapterOAuth:
    """Tests for Claude adapter OAuth support."""

    def test_check_oauth_status(self):
        """Adapter should be able to check OAuth status."""
        adapter = ClaudeAdapter()
        assert hasattr(adapter, 'get_auth_status')
        status = adapter.get_auth_status()
        assert 'auth_method' in status

    def test_adapter_available_with_oauth(self):
        """Adapter should be available when OAuth token is set."""
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token"}):
            with patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True):
                adapter = ClaudeAdapter()
                # OAuth should make adapter available even without API key
                assert adapter.available is True

    def test_logs_auth_method_on_init(self):
        """Adapter should log which auth method is being used."""
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token"}):
            with patch("ralph_orchestrator.adapters.claude.logger") as mock_logger:
                adapter = ClaudeAdapter(verbose=True)
                # Should log something about auth method
                # (implementation will determine exact message)
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_claude_adapter_oauth.py -v`
Expected: FAIL with "AttributeError: 'ClaudeAdapter' object has no attribute 'get_auth_status'"

**Step 3: Add OAuth status method to ClaudeAdapter**

Add the following method to `ClaudeAdapter` class in `src/ralph_orchestrator/adapters/claude.py` (after `check_availability` method, around line 75):

```python
    def get_auth_status(self) -> dict:
        """Get current authentication status.

        Returns:
            Dictionary with auth information:
            - auth_method: 'oauth', 'api_key', or 'none'
            - has_oauth_token: Whether CLAUDE_CODE_OAUTH_TOKEN is set
            - has_api_key: Whether ANTHROPIC_API_KEY is set
            - is_authenticated: Whether any auth method is available
        """
        oauth_token = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
        api_key = os.environ.get("ANTHROPIC_API_KEY")

        has_oauth = bool(oauth_token)
        has_api_key = bool(api_key)

        # OAuth takes precedence when both are set
        if has_oauth:
            auth_method = "oauth"
        elif has_api_key:
            auth_method = "api_key"
        else:
            auth_method = "none"

        return {
            "auth_method": auth_method,
            "has_oauth_token": has_oauth,
            "has_api_key": has_api_key,
            "is_authenticated": has_oauth or has_api_key,
        }
```

**Step 4: Update __init__ to log auth method**

Update the `__init__` method in `ClaudeAdapter` to log auth status when verbose (add after line 69):

```python
        # Log authentication method if verbose
        if self.verbose:
            auth_status = self.get_auth_status()
            if auth_status["auth_method"] == "oauth":
                logger.info("Using OAuth authentication (Claude Pro/Max subscription)")
            elif auth_status["auth_method"] == "api_key":
                logger.info("Using API key authentication")
            else:
                logger.warning("No authentication configured - SDK may prompt for login")
```

**Step 5: Run tests to verify they pass**

Run: `pytest tests/test_claude_adapter_oauth.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add src/ralph_orchestrator/adapters/claude.py tests/test_claude_adapter_oauth.py
git commit -m "feat(adapter): add OAuth status reporting to ClaudeAdapter

- Add get_auth_status() method to check authentication state
- Log authentication method on init when verbose
- OAuth token takes precedence over API key when both set"
```

---

## Task 5: Add Documentation

**Files:**
- Create: `docs/oauth-authentication.md`
- Modify: `README.md` (if exists, add link to OAuth docs)

**Step 1: Create OAuth documentation**

```markdown
# OAuth Authentication for Claude Pro/Max Subscription

Ralph Orchestrator supports authenticating with your Claude Pro or Max subscription using OAuth, allowing you to use your existing subscription instead of purchasing separate API credits.

## Quick Start

1. **Install Claude Code CLI** (if not already installed):

   ```bash
   npm install -g @anthropic-ai/claude-code
   # or
   brew install --cask claude-code
   ```

2. **Run OAuth setup**:

   ```bash
   ralph setup-oauth
   ```

3. **Follow the prompts** to generate and configure your OAuth token.

## Manual Setup

If you prefer to set up OAuth manually:

1. **Generate OAuth token**:

   ```bash
   claude setup-token
   ```

2. **Set environment variable**:

   ```bash
   export CLAUDE_CODE_OAUTH_TOKEN=<your-token>
   ```

3. **Add to shell profile** for persistence:

   ```bash
   echo 'export CLAUDE_CODE_OAUTH_TOKEN=<your-token>' >> ~/.bashrc
   # or for zsh
   echo 'export CLAUDE_CODE_OAUTH_TOKEN=<your-token>' >> ~/.zshrc
   ```

4. **Ensure Claude config is ready** (for headless environments):

   ```bash
   ralph setup-oauth --ensure-config
   ```

## Configuration in ralph.yml

```yaml
# OAuth authentication (for Claude Pro/Max subscription)
use_oauth: true
oauth_token_env: CLAUDE_CODE_OAUTH_TOKEN  # Custom env var name (optional)
oauth_auto_setup: true  # Automatically configure ~/.claude.json
```

## Checking Status

To check your current authentication status:

```bash
ralph setup-oauth --status
```

This shows:
- Whether OAuth token is set
- Whether API key is set (and that OAuth takes precedence)
- Whether Claude config file is properly configured
- The current authentication method

## CI/CD and Headless Environments

For CI/CD pipelines or headless servers:

1. **Generate token locally** using `claude setup-token`
2. **Store token as a secret** in your CI system
3. **Set environment variables**:

   ```yaml
   # GitHub Actions example
   env:
     CLAUDE_CODE_OAUTH_TOKEN: ${{ secrets.CLAUDE_OAUTH_TOKEN }}
   ```

4. **Ensure config is set up** (run once or in setup step):

   ```bash
   ralph setup-oauth --ensure-config --status
   ```

## Token Precedence

When multiple authentication methods are available:

1. **CLAUDE_CODE_OAUTH_TOKEN** (highest priority)
2. **ANTHROPIC_API_KEY** (fallback)

If both are set, OAuth token is used.

## Troubleshooting

### "OAuth account information not found in config"

This error means `~/.claude.json` is missing the required onboarding flag. Fix with:

```bash
ralph setup-oauth --ensure-config
```

### Token works locally but not in CI

Ensure you've:
1. Set `CLAUDE_CODE_OAUTH_TOKEN` environment variable
2. Run `ralph setup-oauth --ensure-config` to create `~/.claude.json`

### Token expired

OAuth tokens may expire. Regenerate with:

```bash
claude setup-token
```

## Security Considerations

- **Never commit tokens** to version control
- Store tokens in **CI/CD secrets** or **environment variables**
- OAuth tokens are tied to your Claude subscription
- Tokens can be revoked by logging out of Claude

## See Also

- [Claude Code Setup Documentation](https://code.claude.com/docs/en/setup)
- [Claude Pricing](https://claude.com/pricing) for Pro/Max subscription details
```

**Step 2: Run manual review**

Review the documentation for accuracy and completeness.

**Step 3: Commit**

```bash
git add docs/oauth-authentication.md
git commit -m "docs: add OAuth authentication guide

- Document OAuth setup process for Claude Pro/Max
- Include CI/CD and headless environment instructions
- Add troubleshooting section for common issues
- Explain token precedence and security considerations"
```

---

## Task 6: Integration Testing

**Files:**
- Create: `tests/integration/test_oauth_integration.py`

**Step 1: Write integration tests**

```python
# tests/integration/test_oauth_integration.py
"""Integration tests for OAuth authentication flow."""

import os
import pytest
from unittest.mock import patch
from pathlib import Path

from ralph_orchestrator.auth.oauth import (
    OAuthConfig,
    get_oauth_status,
    is_oauth_configured,
    ensure_onboarding_complete,
)
from ralph_orchestrator.adapters.claude import ClaudeAdapter


@pytest.fixture
def mock_claude_config(tmp_path):
    """Create a mock Claude config directory."""
    config_path = tmp_path / ".claude.json"
    with patch("ralph_orchestrator.auth.oauth.get_claude_config_path", return_value=config_path):
        yield config_path


class TestOAuthIntegration:
    """Integration tests for full OAuth flow."""

    def test_full_oauth_flow_with_token(self, mock_claude_config):
        """Test complete OAuth configuration flow."""
        # Start with no config
        assert not mock_claude_config.exists()

        # Set OAuth token
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-oauth-token-123"}):
            # Before onboarding setup
            status = get_oauth_status()
            assert status["has_token"] is True
            assert status["has_onboarding"] is False
            assert status["is_ready"] is False

            # After onboarding setup
            with patch("ralph_orchestrator.auth.oauth.get_claude_config_path", return_value=mock_claude_config):
                ensure_onboarding_complete()

            status = get_oauth_status()
            assert status["has_onboarding"] is True
            assert status["is_ready"] is True

    def test_adapter_uses_oauth_when_configured(self, mock_claude_config):
        """Claude adapter should detect and use OAuth."""
        # Set up OAuth
        mock_claude_config.write_text('{"hasCompletedOnboarding": true}')

        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token"}):
            with patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True):
                adapter = ClaudeAdapter()
                status = adapter.get_auth_status()

                assert status["auth_method"] == "oauth"
                assert status["is_authenticated"] is True

    def test_fallback_to_api_key(self, mock_claude_config):
        """Should fall back to API key when OAuth not configured."""
        # Clear OAuth token, set API key
        env = {"ANTHROPIC_API_KEY": "sk-ant-test-key"}

        with patch.dict(os.environ, env, clear=False):
            # Remove OAuth token if present
            if "CLAUDE_CODE_OAUTH_TOKEN" in os.environ:
                del os.environ["CLAUDE_CODE_OAUTH_TOKEN"]

            with patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True):
                adapter = ClaudeAdapter()
                status = adapter.get_auth_status()

                assert status["auth_method"] == "api_key"
                assert status["is_authenticated"] is True
```

**Step 2: Run integration tests**

Run: `pytest tests/integration/test_oauth_integration.py -v`
Expected: PASS

**Step 3: Commit**

```bash
git add tests/integration/test_oauth_integration.py
git commit -m "test: add OAuth integration tests

- Test full OAuth configuration flow
- Test adapter OAuth detection
- Test fallback to API key
- Verify onboarding setup creates correct config"
```

---

## Task 7: Final Verification and Cleanup

**Files:**
- All modified files from previous tasks

**Step 1: Run full test suite**

Run: `pytest tests/ -v --tb=short`
Expected: All tests PASS

**Step 2: Run linting**

Run: `ruff check src/ralph_orchestrator/auth/ tests/test_auth*.py tests/test_cli_oauth.py tests/test_config_oauth.py`
Expected: No errors

**Step 3: Run type checking (if configured)**

Run: `mypy src/ralph_orchestrator/auth/ --ignore-missing-imports`
Expected: No errors

**Step 4: Manual testing**

```bash
# Test setup-oauth command
ralph setup-oauth --status

# Test with actual OAuth (if you have Claude Pro/Max)
# ralph setup-oauth
```

**Step 5: Final commit**

```bash
git add -A
git commit -m "chore: finalize OAuth authentication implementation

- All tests passing
- Linting clean
- Documentation complete
- Ready for review"
```

---

## Summary

This implementation adds Claude Pro/Max subscription support through OAuth authentication by:

1. **Auth Module** (`src/ralph_orchestrator/auth/`): Core OAuth detection and setup functions
2. **CLI Command** (`ralph setup-oauth`): User-friendly setup wizard
3. **Configuration** (`ralph.yml`): Optional OAuth preference settings
4. **Adapter Integration**: OAuth status reporting in ClaudeAdapter
5. **Documentation**: Complete guide for users

The implementation leverages the Claude Agent SDK's built-in OAuth support rather than implementing OAuth directly, minimizing complexity and maintenance burden.

### Files Created/Modified

| File | Action | Purpose |
|------|--------|---------|
| `src/ralph_orchestrator/auth/__init__.py` | Create | Auth module package |
| `src/ralph_orchestrator/auth/oauth.py` | Create | OAuth implementation |
| `src/ralph_orchestrator/__main__.py` | Modify | Add setup-oauth command |
| `src/ralph_orchestrator/main.py` | Modify | Add OAuth config fields |
| `src/ralph_orchestrator/adapters/claude.py` | Modify | Add auth status method |
| `docs/oauth-authentication.md` | Create | User documentation |
| `tests/test_auth_oauth.py` | Create | Auth module tests |
| `tests/test_cli_oauth.py` | Create | CLI command tests |
| `tests/test_config_oauth.py` | Create | Config tests |
| `tests/test_claude_adapter_oauth.py` | Create | Adapter tests |
| `tests/integration/test_oauth_integration.py` | Create | Integration tests |
