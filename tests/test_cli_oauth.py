# ABOUTME: Tests for OAuth CLI commands
# ABOUTME: Covers ralph setup-oauth subcommand with all flag combinations

"""Tests for OAuth CLI commands."""

import json
import os
import sys
from unittest.mock import patch

import pytest

# Patch target for Claude config path
CLAUDE_CONFIG_PATCH = "ralph_orchestrator.auth.oauth.get_claude_config_path"
CLI_AVAILABLE_PATCH = "ralph_orchestrator.auth.oauth.is_claude_cli_available"


class TestSetupOAuthCommand:
    """Tests for ralph setup-oauth command."""

    def test_setup_oauth_subcommand_exists(self):
        """The setup-oauth subcommand should be recognized."""
        from ralph_orchestrator.__main__ import main

        # Test that --help shows setup-oauth
        with patch.object(sys, 'argv', ['ralph', '--help']):
            with pytest.raises(SystemExit) as exc_info:
                main()
            # Help should exit with 0
            assert exc_info.value.code == 0

    def test_setup_oauth_help_available(self):
        """setup-oauth --help should work."""
        from ralph_orchestrator.__main__ import main

        with patch.object(sys, 'argv', ['ralph', 'setup-oauth', '--help']):
            with pytest.raises(SystemExit) as exc_info:
                main()
            # Help should exit with 0
            assert exc_info.value.code == 0

    def test_setup_oauth_shows_status_when_not_configured(self, tmp_path):
        """setup-oauth --status should show status when OAuth not configured."""
        from ralph_orchestrator.__main__ import setup_oauth_command

        # Create a mock claude.json without onboarding
        claude_json = tmp_path / ".claude.json"
        claude_json.write_text(json.dumps({}))

        # Clear OAuth token from environment
        env = os.environ.copy()
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        env.pop("ANTHROPIC_API_KEY", None)

        with patch.dict(os.environ, env, clear=True):
            with patch(CLAUDE_CONFIG_PATCH, return_value=claude_json):
                # This should run without error
                setup_oauth_command(status_only=True)

    def test_setup_oauth_shows_configured_status(self, tmp_path):
        """setup-oauth --status should show success when OAuth is configured."""
        from ralph_orchestrator.__main__ import setup_oauth_command

        # Create a mock claude.json with onboarding complete
        claude_json = tmp_path / ".claude.json"
        claude_json.write_text(json.dumps({"hasCompletedOnboarding": True}))

        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token-123"}):
            with patch(CLAUDE_CONFIG_PATCH, return_value=claude_json):
                # This should run without error and show success
                setup_oauth_command(status_only=True)

    def test_setup_oauth_non_interactive_mode(self, tmp_path):
        """setup-oauth --non-interactive should show instructions without prompting."""
        from ralph_orchestrator.__main__ import setup_oauth_command

        # Create a mock claude.json
        claude_json = tmp_path / ".claude.json"
        claude_json.write_text(json.dumps({"hasCompletedOnboarding": True}))

        # Clear OAuth token but have Claude CLI available
        env = os.environ.copy()
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)

        with patch.dict(os.environ, env, clear=True):
            with patch(CLAUDE_CONFIG_PATCH, return_value=claude_json):
                with patch(CLI_AVAILABLE_PATCH, return_value=True):
                    # This should run without prompting for input
                    setup_oauth_command(non_interactive=True)

    def test_setup_oauth_ensure_config_creates_onboarding(self, tmp_path):
        """setup-oauth --ensure-config should create hasCompletedOnboarding."""
        from ralph_orchestrator.__main__ import setup_oauth_command

        # Create empty claude.json
        claude_json = tmp_path / ".claude.json"
        claude_json.write_text(json.dumps({}))

        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "test-token"}):
            with patch(CLAUDE_CONFIG_PATCH, return_value=claude_json):
                # Note: ensure_config without status_only to allow the modification
                # The command will return early since OAuth is "ready" after config update
                setup_oauth_command(ensure_config=True, status_only=False)

                # Verify config was updated
                config = json.loads(claude_json.read_text())
                assert config.get("hasCompletedOnboarding") is True

    def test_setup_oauth_command_integration(self):
        """Test setup-oauth command through main() function."""
        from ralph_orchestrator.__main__ import main

        with patch.object(sys, 'argv', ['ralph', 'setup-oauth', '--status']):
            with patch("ralph_orchestrator.__main__.setup_oauth_command") as mock_cmd:
                with pytest.raises(SystemExit) as exc_info:
                    main()
                # Should call setup_oauth_command with status_only=True
                mock_cmd.assert_called_once_with(
                    status_only=True,
                    non_interactive=False,
                    ensure_config=False,
                )
                assert exc_info.value.code == 0

    def test_setup_oauth_shows_cli_install_instructions(self, tmp_path):
        """When Claude CLI not available, should show install instructions."""
        from ralph_orchestrator.__main__ import setup_oauth_command

        # Create a mock claude.json
        claude_json = tmp_path / ".claude.json"
        claude_json.write_text(json.dumps({"hasCompletedOnboarding": True}))

        # Clear OAuth token and mock CLI as unavailable
        env = os.environ.copy()
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)

        with patch.dict(os.environ, env, clear=True):
            with patch(CLAUDE_CONFIG_PATCH, return_value=claude_json):
                with patch(CLI_AVAILABLE_PATCH, return_value=False):
                    # This should run and show CLI install instructions
                    setup_oauth_command(non_interactive=True)


class TestSetupOAuthArgParsing:
    """Tests for setup-oauth argument parsing."""

    def test_status_flag_parsing(self):
        """--status flag should be parsed correctly."""
        from ralph_orchestrator.__main__ import main

        # Capture the args by patching setup_oauth_command
        captured_args = {}

        def capture_args(status_only, non_interactive, ensure_config):
            captured_args['status_only'] = status_only
            captured_args['non_interactive'] = non_interactive
            captured_args['ensure_config'] = ensure_config

        with patch.object(sys, 'argv', ['ralph', 'setup-oauth', '--status']):
            with patch("ralph_orchestrator.__main__.setup_oauth_command", side_effect=capture_args):
                with pytest.raises(SystemExit):
                    main()

        assert captured_args.get('status_only') is True
        assert captured_args.get('non_interactive') is False
        assert captured_args.get('ensure_config') is False

    def test_non_interactive_flag_parsing(self):
        """--non-interactive flag should be parsed correctly."""
        from ralph_orchestrator.__main__ import main

        captured_args = {}

        def capture_args(status_only, non_interactive, ensure_config):
            captured_args['status_only'] = status_only
            captured_args['non_interactive'] = non_interactive
            captured_args['ensure_config'] = ensure_config

        with patch.object(sys, 'argv', ['ralph', 'setup-oauth', '--non-interactive']):
            with patch("ralph_orchestrator.__main__.setup_oauth_command", side_effect=capture_args):
                with pytest.raises(SystemExit):
                    main()

        assert captured_args.get('status_only') is False
        assert captured_args.get('non_interactive') is True
        assert captured_args.get('ensure_config') is False

    def test_ensure_config_flag_parsing(self):
        """--ensure-config flag should be parsed correctly."""
        from ralph_orchestrator.__main__ import main

        captured_args = {}

        def capture_args(status_only, non_interactive, ensure_config):
            captured_args['status_only'] = status_only
            captured_args['non_interactive'] = non_interactive
            captured_args['ensure_config'] = ensure_config

        with patch.object(sys, 'argv', ['ralph', 'setup-oauth', '--ensure-config']):
            with patch("ralph_orchestrator.__main__.setup_oauth_command", side_effect=capture_args):
                with pytest.raises(SystemExit):
                    main()

        assert captured_args.get('status_only') is False
        assert captured_args.get('non_interactive') is False
        assert captured_args.get('ensure_config') is True

    def test_multiple_flags_parsing(self):
        """Multiple flags should be parsed correctly."""
        from ralph_orchestrator.__main__ import main

        captured_args = {}

        def capture_args(status_only, non_interactive, ensure_config):
            captured_args['status_only'] = status_only
            captured_args['non_interactive'] = non_interactive
            captured_args['ensure_config'] = ensure_config

        with patch.object(sys, 'argv', ['ralph', 'setup-oauth', '--status', '--ensure-config']):
            with patch("ralph_orchestrator.__main__.setup_oauth_command", side_effect=capture_args):
                with pytest.raises(SystemExit):
                    main()

        assert captured_args.get('status_only') is True
        assert captured_args.get('non_interactive') is False
        assert captured_args.get('ensure_config') is True
