#!/usr/bin/env python3
"""Sanitize the isolated Hermes Adaptive Lab profile (never the default profile)."""
import os, sys, yaml
from pathlib import Path

HOME = Path(sys.argv[1] if len(sys.argv) > 1 else '<LAB_HOME>')
CFG = HOME / 'config.yaml'
cfg = yaml.safe_load(CFG.read_text())

# Same model/provider, local capture proxy only; no fallback provider.
cfg['model']['base_url'] = 'http://127.0.0.1:8765/v1'
cfg['model'].pop('fallback_providers', None)
cfg.pop('fallback_providers', None)
if isinstance(cfg.get('delegation'), dict):
    cfg['delegation'].pop('fallback_providers', None)
# No messaging/gateway/external intake.
cfg['gateway'] = {'platforms': {}, 'multiplex_profiles': False}
cfg['platforms'] = {}
cfg['mcp_servers'] = {}
cfg['a2a_agents'] = {}
cfg['bot_peers'] = {}
cfg.pop('webhook', None)
# Disable external write / messaging / heartbeat / watchdog / research-gate plugins.
banned = {
    'companion-tracing', 'dashboard_auth/basic', 'google', 'heartbeat2',
    'hermes-mobile-app-connector', 'lab-watchdog', 'lab-service', 'lab-service',
    'lab-research-gate', 'lab-research-nudge', 'lab-mail',
}
cfg.setdefault('plugins', {})['enabled'] = [
    p for p in cfg.get('plugins', {}).get('enabled', []) if p not in banned
]
# Remove plugin-level production DB path / cron writing if present.
ms = (cfg.get('plugins') or {}).get('hermes-memory-store')
if isinstance(ms, dict):
    ms['db_path'] = str(HOME / 'memory-store.db')
    ms['cron_writes'] = False
# Secret command (would dump production secrets) is disabled; no secret sources.
cfg['secrets'] = {
    'sources': [],
    'command': {'command': '', 'helper_timeout_seconds': 6, 'enabled': False},
}
# Remove dashboard credentials / public endpoints; disable webapp and MoA fanout.
dash = cfg.get('dashboard')
if isinstance(dash, dict):
    dash.pop('basic_auth', None)
    dash.pop('public_url', None)
    dash.pop('secret', None)
if isinstance(cfg.get('webapp'), dict):
    cfg['webapp']['enabled'] = False
    cfg['webapp'].pop('public_url', None)
if isinstance(cfg.get('moa'), dict):
    cfg['moa']['enabled'] = False
# No cron schedules / telemetry.
cfg['cron'] = {'wrap_response': False}
if isinstance(cfg.get('telemetry'), dict):
    cfg['telemetry']['enabled'] = False
else:
    cfg['telemetry'] = False
# Remove latent capabilities/entries for disabled plugins and external accounts.
if isinstance(cfg.get('skills'), dict):
    am = cfg['skills'].get('lab-mail')
    if isinstance(am, dict):
        am['enabled'] = False
    cfg['skills'].pop('lab-mail', None)
entries = (cfg.get('plugins') or {}).get('entries')
if isinstance(entries, dict):
    for name in list(entries):
        if name in banned or name.startswith('hear') or name in ('lab-watchdog', 'lab-service'):
            entries.pop(name, None)
if isinstance(cfg.get('platform_toolsets'), dict):
    bad = {'heartbeat2', 'lab-watchdog', 'lab-service'}
    for k, v in list(cfg['platform_toolsets'].items()):
        if isinstance(v, list):
            cfg['platform_toolsets'][k] = [x for x in v if x not in bad]
if isinstance(cfg.get('wake_word'), dict):
    cfg['wake_word']['enabled'] = False
if isinstance(cfg.get('moa'), dict):
    cfg['moa'] = {'enabled': False}
if isinstance(cfg.get('local_runtime'), dict):
    cfg['local_runtime']['enabled'] = False
if isinstance(cfg.get('skills'), dict):
    cfg['skills']['write_approval'] = True
cfg['lab'] = {'name': 'hermes-adaptive-lab', 'production_isolated': True, 'baseline_menu': 'safe-plugin-subset'}
CFG.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))

# Minimal allowlist of provider / read-only search environment variables.
ALLOW = {
    'OPENCODE_GO_API_KEY', 'DEEPSEEK_API_KEY', 'PARALLEL_API_KEY',
    'TAVILY_API_KEY', 'EXA_API_KEY', 'BRAVE_SEARCH_API_KEY',
    'FIRECRAWL_API_KEY', 'BFL_API_KEY', 'IMAGE_TOOLS_DEBUG',
    'WEB_TOOLS_DEBUG', 'VISION_TOOLS_DEBUG', 'BROWSER_INACTIVITY_TIMEOUT',
    'BROWSER_SESSION_TIMEOUT', 'TERMINAL_TIMEOUT', 'TERMINAL_LIFETIME_SECONDS',
    'LCM_ENABLE_SLASH_COMMAND', 'LCM_SENSITIVE_PATTERNS_ENABLED',
    'YANTRIKDB_RECALL_RERANK',
}
env_path = HOME / '.env'
kept = []
for line in env_path.read_text().splitlines():
    s = line.strip()
    if not s or s.startswith('#') or '=' not in s:
        continue
    key = s.split('=', 1)[0].strip()
    if key in ALLOW:
        kept.append(line)
for kv in (
    f'LCM_DATABASE_PATH={HOME / "lcm-x.db"}',
    f'YANTRIKDB_DB_PATH={HOME / "yantrikdb-memory.db"}',
    'API_SERVER_ENABLED=false',
    'COMPANION_WORKSPACE_UPLOADS_ENABLED=false',
    'HERMES_ATTACHMENT_PRODUCER_ENABLED=false',
):
    key = kv.split('=', 1)[0]
    kept = [l for l in kept if not l.strip().startswith(key + '=')]
    kept.append(kv)
env_path.write_text('\n'.join(kept) + '\n')
os.chmod(env_path, 0o600)
print('sanitized', HOME, 'plugins=', cfg['plugins']['enabled'], 'env_keys=', len(kept))
