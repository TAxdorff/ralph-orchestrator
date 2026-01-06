# ABOUTME: Tests for OAuth integration in Claude adapter
# ABOUTME: Validates get_auth_status() method and verbose auth logging

"""Tests for OAuth integration in Claude adapter."""

import os
from unittest.mock import patch

from ralph_orchestrator.adapters.claude import ClaudeAdapter


class TestClaudeAdapterOAuth:
    """Tests for Claude adapter OAuth support."""

    def test_get_auth_status_method_exists(self):
        """Adapter should have get_auth_status method."""
        adapter = ClaudeAdapter()
        assert hasattr(adapter, 'get_auth_status')

    def test_get_auth_status_returns_dict(self):
        """get_auth_status should return a dictionary with required keys."""
        adapter = ClaudeAdapter()
        status = adapter.get_auth_status()

        assert isinstance(status, dict)
        assert 'auth_method' in status
        assert 'has_oauth_token' in status
        assert 'has_api_key' in status
        assert 'is_authenticated' in status

    def test_auth_status_with_oauth_token(self):
        """Should detect OAuth token when set."""
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-oauth-token-123"}, clear=False):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["has_oauth_token"] is True
            assert status["auth_method"] == "oauth"
            assert status["is_authenticated"] is True

    def test_auth_status_with_api_key(self):
        """Should detect API key when set and no OAuth token."""
        # Create environment with API key but without OAuth token
        env = os.environ.copy()
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        env["ANTHROPIC_API_KEY"] = "sk-ant-test-key"

        with patch.dict(os.environ, env, clear=True):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["has_api_key"] is True
            assert status["has_oauth_token"] is False
            assert status["auth_method"] == "api_key"
            assert status["is_authenticated"] is True

    def test_auth_status_no_auth(self):
        """Should report no auth when neither OAuth nor API key is set."""
        # Create empty environment
        env = os.environ.copy()
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        env.pop("ANTHROPIC_API_KEY", None)

        with patch.dict(os.environ, env, clear=True):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["has_oauth_token"] is False
            assert status["has_api_key"] is False
            assert status["auth_method"] == "none"
            assert status["is_authenticated"] is False

    def test_oauth_takes_precedence_over_api_key(self):
        """OAuth should take precedence when both OAuth and API key are set."""
        with patch.dict(os.environ, {
            "CLAUDE_CODE_OAUTH_TOKEN": "test-oauth-token",
            "ANTHROPIC_API_KEY": "sk-ant-test-key"
        }, clear=False):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["has_oauth_token"] is True
            assert status["has_api_key"] is True
            assert status["auth_method"] == "oauth"
            assert status["is_authenticated"] is True

    @patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True)
    def test_adapter_available_with_oauth(self):
        """Adapter should be available when OAuth token is set."""
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token"}, clear=False):
            adapter = ClaudeAdapter()
            # OAuth should make adapter available even without API key
            assert adapter.available is True

    @patch("ralph_orchestrator.adapters.claude.logger")
    def test_logs_oauth_auth_method_on_init_verbose(self, mock_logger):
        """Adapter should log OAuth auth method when verbose=True."""
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token"}, clear=False):
            _adapter = ClaudeAdapter(verbose=True)  # noqa: F841

            # Should log OAuth authentication message
            mock_logger.info.assert_called()
            # Check that the OAuth message was logged
            calls = [str(call) for call in mock_logger.info.call_args_list]
            assert any("OAuth" in str(call) or "oauth" in str(call) for call in calls)

    @patch("ralph_orchestrator.adapters.claude.logger")
    def test_logs_api_key_auth_method_on_init_verbose(self, mock_logger):
        """Adapter should log API key auth method when verbose=True."""
        # Create environment with API key but without OAuth token
        env = os.environ.copy()
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        env["ANTHROPIC_API_KEY"] = "sk-ant-test-key"

        with patch.dict(os.environ, env, clear=True):
            _adapter = ClaudeAdapter(verbose=True)  # noqa: F841

            # Should log API key authentication message
            mock_logger.info.assert_called()
            calls = [str(call) for call in mock_logger.info.call_args_list]
            assert any("API key" in str(call) or "api_key" in str(call) for call in calls)

    @patch("ralph_orchestrator.adapters.claude.logger")
    def test_logs_warning_no_auth_on_init_verbose(self, mock_logger):
        """Adapter should log warning when no auth is configured and verbose=True."""
        # Create empty environment (no auth)
        env = os.environ.copy()
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        env.pop("ANTHROPIC_API_KEY", None)

        with patch.dict(os.environ, env, clear=True):
            _adapter = ClaudeAdapter(verbose=True)  # noqa: F841

            # Should log warning about no auth
            mock_logger.warning.assert_called()
            calls = [str(call) for call in mock_logger.warning.call_args_list]
            assert any("No authentication" in str(call) or "configured" in str(call) for call in calls)

    def test_no_logging_when_not_verbose(self):
        """Adapter should not log auth method when verbose=False."""
        with patch("ralph_orchestrator.adapters.claude.logger") as mock_logger:
            with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token"}, clear=False):
                _adapter = ClaudeAdapter(verbose=False)  # noqa: F841

                # Should NOT have called info for auth method
                # Note: other things might still log, but auth logging should be skipped
                info_calls = mock_logger.info.call_args_list
                # Check that no OAuth-related info logs were made
                oauth_logs = [c for c in info_calls if "OAuth" in str(c) or "oauth" in str(c)]
                assert len(oauth_logs) == 0


class TestClaudeAdapterOAuthIntegration:
    """Integration tests for OAuth in Claude adapter."""

    @patch("ralph_orchestrator.adapters.claude.CLAUDE_SDK_AVAILABLE", True)
    def test_adapter_works_with_oauth_configuration(self):
        """Claude adapter should work correctly with OAuth configuration."""
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-oauth-token"}, clear=False):
            adapter = ClaudeAdapter(verbose=True)

            # Verify adapter is properly configured
            assert adapter.available is True

            # Verify auth status is correct
            status = adapter.get_auth_status()
            assert status["auth_method"] == "oauth"
            assert status["is_authenticated"] is True

    def test_auth_status_empty_token_treated_as_missing(self):
        """Empty OAuth token should be treated as missing."""
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": ""}, clear=False):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["has_oauth_token"] is False

    def test_auth_status_empty_api_key_treated_as_missing(self):
        """Empty API key should be treated as missing."""
        env = os.environ.copy()
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        env["ANTHROPIC_API_KEY"] = ""

        with patch.dict(os.environ, env, clear=True):
            adapter = ClaudeAdapter()
            status = adapter.get_auth_status()

            assert status["has_api_key"] is False
