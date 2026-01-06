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
