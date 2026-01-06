# tests/test_config_oauth.py
"""Tests for OAuth configuration in ralph.yml."""

import pytest
import tempfile
import yaml
from pathlib import Path

from ralph_orchestrator.main import RalphConfig


class TestOAuthConfig:
    """Tests for OAuth configuration in RalphConfig."""

    def test_oauth_fields_exist(self):
        """RalphConfig should have OAuth-related fields."""
        config = RalphConfig()
        assert hasattr(config, 'use_oauth')
        assert hasattr(config, 'oauth_token_env')
        assert hasattr(config, 'oauth_auto_setup')

    def test_default_oauth_settings(self):
        """Default OAuth settings should be sensible."""
        config = RalphConfig()
        assert config.use_oauth is False  # Default to API key for backwards compat
        assert config.oauth_token_env == "CLAUDE_CODE_OAUTH_TOKEN"
        assert config.oauth_auto_setup is True  # Auto-setup enabled by default

    def test_oauth_can_be_enabled(self):
        """OAuth can be enabled via constructor."""
        config = RalphConfig(use_oauth=True)
        assert config.use_oauth is True

    def test_custom_oauth_token_env(self):
        """Custom OAuth token environment variable can be set."""
        config = RalphConfig(oauth_token_env="MY_CUSTOM_TOKEN")
        assert config.oauth_token_env == "MY_CUSTOM_TOKEN"

    def test_oauth_auto_setup_can_be_disabled(self):
        """OAuth auto-setup can be disabled."""
        config = RalphConfig(oauth_auto_setup=False)
        assert config.oauth_auto_setup is False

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

    def test_load_oauth_disabled_from_yaml(self, tmp_path):
        """Should load OAuth disabled setting from YAML."""
        config_file = tmp_path / "ralph.yml"
        config_file.write_text("""
agent: claude
use_oauth: false
oauth_token_env: CLAUDE_CODE_OAUTH_TOKEN
""")
        config = RalphConfig.from_yaml(str(config_file))
        assert config.use_oauth is False
        assert config.oauth_token_env == "CLAUDE_CODE_OAUTH_TOKEN"

    def test_oauth_auto_setup_from_yaml(self, tmp_path):
        """Should load OAuth auto-setup setting from YAML."""
        config_file = tmp_path / "ralph.yml"
        config_file.write_text("""
agent: claude
use_oauth: true
oauth_auto_setup: false
""")
        config = RalphConfig.from_yaml(str(config_file))
        assert config.use_oauth is True
        assert config.oauth_auto_setup is False

    def test_oauth_with_full_config(self, tmp_path):
        """Should load OAuth settings alongside other config options."""
        config_file = tmp_path / "ralph.yml"
        config_file.write_text("""
agent: claude
max_iterations: 50
verbose: true
use_oauth: true
oauth_token_env: MY_TOKEN
oauth_auto_setup: true
adapters:
  claude:
    enabled: true
    timeout: 600
""")
        config = RalphConfig.from_yaml(str(config_file))
        # Verify OAuth settings
        assert config.use_oauth is True
        assert config.oauth_token_env == "MY_TOKEN"
        assert config.oauth_auto_setup is True
        # Verify other settings still work
        assert config.max_iterations == 50
        assert config.verbose is True

    def test_oauth_missing_from_yaml_uses_defaults(self, tmp_path):
        """Should use defaults when OAuth not specified in YAML."""
        config_file = tmp_path / "ralph.yml"
        config_file.write_text("""
agent: claude
max_iterations: 25
""")
        config = RalphConfig.from_yaml(str(config_file))
        # OAuth should use defaults
        assert config.use_oauth is False
        assert config.oauth_token_env == "CLAUDE_CODE_OAUTH_TOKEN"
        assert config.oauth_auto_setup is True


class TestOAuthConfigValidation:
    """Tests for OAuth configuration validation."""

    def test_oauth_config_validates_successfully(self):
        """OAuth config should pass validation."""
        config = RalphConfig(use_oauth=True)
        errors = config.validate()
        # OAuth fields don't add validation errors
        assert errors == []

    def test_oauth_config_no_warnings(self):
        """OAuth config should not produce warnings."""
        config = RalphConfig(use_oauth=True)
        warnings = config.get_warnings()
        # OAuth fields don't produce warnings
        assert warnings == []


class TestOAuthConfigEquality:
    """Tests for OAuth configuration equality and repr."""

    def test_oauth_config_equality(self):
        """Two configs with same OAuth settings should be equal."""
        config1 = RalphConfig(use_oauth=True, oauth_token_env="TOKEN")
        config2 = RalphConfig(use_oauth=True, oauth_token_env="TOKEN")
        assert config1 == config2

    def test_oauth_config_inequality(self):
        """Two configs with different OAuth settings should not be equal."""
        config1 = RalphConfig(use_oauth=True)
        config2 = RalphConfig(use_oauth=False)
        assert config1 != config2

    def test_oauth_fields_in_repr(self):
        """OAuth fields should appear in repr."""
        config = RalphConfig(use_oauth=True, oauth_token_env="MY_TOKEN")
        repr_str = repr(config)
        assert "use_oauth=True" in repr_str
        assert "oauth_token_env='MY_TOKEN'" in repr_str
