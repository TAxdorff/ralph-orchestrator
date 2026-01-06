# tests/test_auth_oauth.py
"""Tests for OAuth authentication module."""

import json
import os
from unittest.mock import patch

from ralph_orchestrator.auth.oauth import (
    OAuthConfig,
    get_oauth_status,
    is_oauth_configured,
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
