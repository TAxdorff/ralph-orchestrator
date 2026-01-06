# ABOUTME: OAuth authentication support for Claude Code subscription
# ABOUTME: Handles environment variable detection, Claude config file management, and token setup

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
