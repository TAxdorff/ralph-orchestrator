# ABOUTME: Authentication module for Ralph Orchestrator
# ABOUTME: Provides OAuth support for Claude Pro/Max subscription authentication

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
