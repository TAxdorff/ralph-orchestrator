# ABOUTME: Integration tests for OAuth authentication flow
# ABOUTME: Tests full OAuth configuration, adapter integration, and fallback behavior

"""Integration tests for OAuth authentication flow."""

import json
import os
import pytest
from unittest.mock import patch

from ralph_orchestrator.auth.oauth import (
    OAuthConfig,
    get_oauth_status,
    is_oauth_configured,
    ensure_onboarding_complete,
    OAUTH_TOKEN_ENV,
    API_KEY_ENV,
)
from ralph_orchestrator.adapters.claude import ClaudeAdapter


@pytest.fixture
def mock_claude_config(tmp_path):
    """Create a mock Claude config directory."""
    config_path = tmp_path / ".claude.json"
    with patch("ralph_orchestrator.auth.oauth.get_claude_config_path", return_value=config_path):
        yield config_path


@pytest.fixture
def clean_oauth_env():
    """Fixture to ensure clean environment for OAuth tests."""
    # Store original values
    original_oauth_token = os.environ.get(OAUTH_TOKEN_ENV)
    original_api_key = os.environ.get(API_KEY_ENV)

    # Remove OAuth-related env vars for clean state
    if OAUTH_TOKEN_ENV in os.environ:
        del os.environ[OAUTH_TOKEN_ENV]
    if API_KEY_ENV in os.environ:
        del os.environ[API_KEY_ENV]

    yield

    # Restore original values
    if original_oauth_token is not None:
        os.environ[OAUTH_TOKEN_ENV] = original_oauth_token
    elif OAUTH_TOKEN_ENV in os.environ:
        del os.environ[OAUTH_TOKEN_ENV]

    if original_api_key is not None:
        os.environ[API_KEY_ENV] = original_api_key
    elif API_KEY_ENV in os.environ:
        del os.environ[API_KEY_ENV]


class TestOAuthIntegration:
    """Integration tests for full OAuth flow."""

    def test_full_oauth_flow_with_token(self, mock_claude_config, clean_oauth_env):
        """Test complete OAuth configuration flow.

        This test verifies the end-to-end OAuth setup process:
        1. Start with no config file
        2. Set OAuth token in environment
        3. Verify OAuth is not ready without onboarding
        4. Run ensure_onboarding_complete()
        5. Verify OAuth is now fully ready
        """
        # Start with no config
        assert not mock_claude_config.exists(), "Config file should not exist initially"

        # Set OAuth token
        os.environ[OAUTH_TOKEN_ENV] = "test-oauth-token-123"

        # Before onboarding setup - should detect token but not be ready
        status = get_oauth_status()
        assert status["has_token"] is True, "Should detect OAuth token from environment"
        assert status["has_onboarding"] is False, "Onboarding should not be complete yet"
        assert status["is_ready"] is False, "OAuth should not be ready without onboarding"
        assert status["auth_method"] == "oauth", "Auth method should be oauth"

        # After onboarding setup
        result = ensure_onboarding_complete()
        assert result is True, "ensure_onboarding_complete() should succeed"

        # Config file should now exist with correct content
        assert mock_claude_config.exists(), "Config file should be created"
        with open(mock_claude_config) as f:
            config_data = json.load(f)
        assert config_data.get("hasCompletedOnboarding") is True, "Config should have hasCompletedOnboarding=true"

        # Now OAuth should be fully ready
        status = get_oauth_status()
        assert status["has_onboarding"] is True, "Onboarding should now be complete"
        assert status["is_ready"] is True, "OAuth should now be ready"
        assert is_oauth_configured() is True, "is_oauth_configured() should return True"

    def test_oauth_status_with_existing_config(self, mock_claude_config, clean_oauth_env):
        """Test OAuth status when config file already exists."""
        # Create config with onboarding already complete
        mock_claude_config.write_text(json.dumps({
            "hasCompletedOnboarding": True,
            "someOtherSetting": "value"
        }))

        # Set OAuth token
        os.environ[OAUTH_TOKEN_ENV] = "test-oauth-token-456"

        # Should be immediately ready
        status = get_oauth_status()
        assert status["has_token"] is True
        assert status["has_onboarding"] is True
        assert status["is_ready"] is True
        assert status["config_exists"] is True

    def test_oauth_not_ready_without_token(self, mock_claude_config, clean_oauth_env):
        """Test that OAuth is not ready when token is missing."""
        # Create config with onboarding complete
        mock_claude_config.write_text(json.dumps({"hasCompletedOnboarding": True}))

        # No token set
        status = get_oauth_status()
        assert status["has_token"] is False
        assert status["has_onboarding"] is True
        assert status["is_ready"] is False, "Should not be ready without token"
        assert status["auth_method"] == "none"

    def test_oauth_token_preview_masking(self, mock_claude_config, clean_oauth_env):
        """Test that OAuth token is properly masked in status."""
        mock_claude_config.write_text(json.dumps({"hasCompletedOnboarding": True}))

        # Test with long token
        os.environ[OAUTH_TOKEN_ENV] = "very-long-oauth-token-string-12345"
        status = get_oauth_status()
        assert status["token_preview"] is not None
        assert "very-lon" in status["token_preview"]  # First 8 chars
        assert "2345" in status["token_preview"]  # Last 4 chars
        assert "..." in status["token_preview"]  # Mask indicator

        # Verify full token is NOT exposed
        assert "very-long-oauth-token-string-12345" not in status["token_preview"]


class TestClaudeAdapterOAuthIntegration:
    """Integration tests for Claude adapter with OAuth."""

    def test_adapter_uses_oauth_when_configured(self, mock_claude_config, clean_oauth_env):
        """Claude adapter should detect and use OAuth authentication."""
        # Set up OAuth
        mock_claude_config.write_text(json.dumps({"hasCompletedOnboarding": True}))
        os.environ[OAUTH_TOKEN_ENV] = "test-oauth-adapter-token"

        # Create adapter and check auth status
        with patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["auth_method"] == "oauth", "Should use OAuth when token is set"
            assert status["has_oauth_token"] is True
            assert status["is_authenticated"] is True

    def test_adapter_fallback_to_api_key(self, mock_claude_config, clean_oauth_env):
        """Should fall back to API key when OAuth not configured."""
        # Only set API key, no OAuth token
        os.environ[API_KEY_ENV] = "sk-ant-test-api-key"

        with patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["auth_method"] == "api_key", "Should use API key as fallback"
            assert status["has_oauth_token"] is False
            assert status["has_api_key"] is True
            assert status["is_authenticated"] is True

    def test_oauth_takes_precedence_over_api_key(self, mock_claude_config, clean_oauth_env):
        """OAuth should take precedence when both are configured."""
        # Set both OAuth token and API key
        os.environ[OAUTH_TOKEN_ENV] = "oauth-token"
        os.environ[API_KEY_ENV] = "sk-ant-api-key"

        with patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["auth_method"] == "oauth", "OAuth should take precedence"
            assert status["has_oauth_token"] is True
            assert status["has_api_key"] is True

    def test_adapter_no_auth_configured(self, mock_claude_config, clean_oauth_env):
        """Adapter should report no auth when nothing is configured."""
        # No tokens or keys set (clean_oauth_env ensures this)
        with patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["auth_method"] == "none"
            assert status["has_oauth_token"] is False
            assert status["has_api_key"] is False
            assert status["is_authenticated"] is False

    def test_adapter_availability_with_sdk(self, clean_oauth_env):
        """Adapter should be available when SDK is present."""
        with patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True):
            adapter = ClaudeAdapter()
            assert adapter.check_availability() is True

    def test_adapter_unavailable_without_sdk(self, clean_oauth_env):
        """Adapter should be unavailable when SDK is missing."""
        with patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", False):
            adapter = ClaudeAdapter()
            assert adapter.check_availability() is False


class TestOAuthConfigDataclass:
    """Integration tests for OAuthConfig dataclass."""

    def test_oauth_config_from_environment_integration(self, clean_oauth_env):
        """Test OAuthConfig correctly reads environment variables."""
        # Set both vars
        os.environ[OAUTH_TOKEN_ENV] = "oauth-test-token"
        os.environ[API_KEY_ENV] = "api-test-key"

        config = OAuthConfig.from_environment()

        assert config.token == "oauth-test-token"
        assert config.api_key == "api-test-key"
        assert config.has_token is True
        assert config.has_api_key is True
        assert config.auth_method == "oauth"  # OAuth takes precedence

    def test_oauth_config_with_only_api_key(self, clean_oauth_env):
        """Test OAuthConfig with only API key set."""
        os.environ[API_KEY_ENV] = "only-api-key"

        config = OAuthConfig.from_environment()

        assert config.token is None
        assert config.api_key == "only-api-key"
        assert config.has_token is False
        assert config.has_api_key is True
        assert config.auth_method == "api_key"

    def test_oauth_config_with_empty_values(self, clean_oauth_env):
        """Test OAuthConfig handles empty string values."""
        os.environ[OAUTH_TOKEN_ENV] = ""
        os.environ[API_KEY_ENV] = ""

        config = OAuthConfig.from_environment()

        # Empty strings should be treated as "no value"
        assert config.has_token is False
        assert config.has_api_key is False
        assert config.auth_method == "none"


class TestEnsureOnboardingComplete:
    """Integration tests for ensure_onboarding_complete function."""

    def test_creates_config_when_missing(self, mock_claude_config, clean_oauth_env):
        """Should create config file when it doesn't exist."""
        assert not mock_claude_config.exists()

        result = ensure_onboarding_complete()

        assert result is True
        assert mock_claude_config.exists()

        with open(mock_claude_config) as f:
            data = json.load(f)
        assert data["hasCompletedOnboarding"] is True

    def test_updates_existing_config(self, mock_claude_config, clean_oauth_env):
        """Should update existing config file without losing other settings."""
        # Create config with other settings but no onboarding
        mock_claude_config.write_text(json.dumps({
            "otherSetting": "should-persist",
            "anotherSetting": 123
        }))

        result = ensure_onboarding_complete()

        assert result is True

        with open(mock_claude_config) as f:
            data = json.load(f)

        assert data["hasCompletedOnboarding"] is True
        assert data["otherSetting"] == "should-persist"
        assert data["anotherSetting"] == 123

    def test_idempotent_when_already_complete(self, mock_claude_config, clean_oauth_env):
        """Should return True without modifying if already complete."""
        original_data = {
            "hasCompletedOnboarding": True,
            "preserveThis": "value"
        }
        mock_claude_config.write_text(json.dumps(original_data))

        result = ensure_onboarding_complete()

        assert result is True

        with open(mock_claude_config) as f:
            data = json.load(f)

        assert data == original_data


class TestOAuthStatusReporting:
    """Integration tests for comprehensive OAuth status reporting."""

    def test_status_includes_all_fields(self, mock_claude_config, clean_oauth_env):
        """Status dictionary should include all expected fields."""
        mock_claude_config.write_text(json.dumps({"hasCompletedOnboarding": True}))
        os.environ[OAUTH_TOKEN_ENV] = "test-token"
        os.environ[API_KEY_ENV] = "test-key"

        status = get_oauth_status()

        # Verify all expected fields exist
        expected_fields = [
            "has_token",
            "has_api_key",
            "has_onboarding",
            "is_ready",
            "auth_method",
            "config_path",
            "config_exists",
            "token_preview",
        ]

        for field in expected_fields:
            assert field in status, f"Missing field: {field}"

    def test_status_reports_config_path(self, mock_claude_config, clean_oauth_env):
        """Status should report the correct config file path."""
        status = get_oauth_status()

        assert "config_path" in status
        assert status["config_path"] == str(mock_claude_config)

    def test_is_oauth_configured_matches_status(self, mock_claude_config, clean_oauth_env):
        """is_oauth_configured() should match status['is_ready']."""
        mock_claude_config.write_text(json.dumps({"hasCompletedOnboarding": True}))
        os.environ[OAUTH_TOKEN_ENV] = "test-token"

        status = get_oauth_status()
        configured = is_oauth_configured()

        assert configured == status["is_ready"]
