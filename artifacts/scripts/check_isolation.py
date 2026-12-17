#!/usr/bin/env python3
"""Local isolation audit for Hermes Adaptive Lab (no network, no production writes)."""
import json, os, re, sys, time
from pathlib import Path
import yaml

LAB = Path('<AOA_LAB_ROOT>')
PROFILE = Path('<AOA_LAB_ROOT>/profile-home')
checks = []

def check(name, ok, detail=''):
    checks.append({'name': name, 'ok': bool(ok), 'detail': str(detail)[:400]})

cfg = yaml.safe_load((PROFILE/'config.yaml').read_text())
check('profile isolated outside shared profiles root', PROFILE.parent == LAB and PROFILE.name == 'profile-home')
check('gateway standalone (no multiplexer sharing)', (cfg.get('gateway') or {}).get('standalone') is True)
check('no gateway platforms', not (cfg.get('gateway') or {}).get('platforms'))
check('no mcp servers', not cfg.get('mcp_servers'))
check('no a2a agents/peers', not cfg.get('a2a_agents') and not cfg.get('bot_peers'))
check('no fallback providers', not cfg.get('fallback_providers') and not (cfg.get('model') or {}).get('fallback_providers') and not (cfg.get('delegation') or {}).get('fallback_providers'))
sec = cfg.get('secrets') or {}
check('secret command disabled', not (sec.get('sources') or []) and not (sec.get('command') or {}).get('enabled'))
dash = cfg.get('dashboard') or {}
check('no dashboard credentials', 'basic_auth' not in dash and 'secret' not in dash)
check('webapp disabled', not (cfg.get('webapp') or {}).get('enabled'))
check('moa disabled', cfg.get('moa') in (False, {'enabled': False}))
check('local_runtime disabled', not (cfg.get('local_runtime') or {}).get('enabled'))
check('wake_word disabled', not (cfg.get('wake_word') or {}).get('enabled'))
plugins = (cfg.get('plugins') or {}).get('enabled') or []
banned = {'companion-tracing','dashboard_auth/basic','google','heartbeat2','hermes-mobile-app-connector','lab-watchdog','lab-service','lab-service','lab-research-gate','lab-research-nudge','lab-mail'}
check('banned plugins not enabled', not (set(plugins) & banned), sorted(set(plugins) & banned))
check('no lab-mail skill config', 'lab-mail' not in (cfg.get('skills') or {}))
ms = (cfg.get('plugins') or {}).get('hermes-memory-store') or {}
check('hermes-memory-store path isolated', str(ms.get('db_path','')).startswith(str(PROFILE)) and ms.get('cron_writes') is False, ms.get('db_path'))
# Production paths in resolved config values (ignore placeholders/URLs/docs)
raw = (PROFILE/'config.yaml').read_text()
prod_refs = [m for m in re.findall(r'<LAB_HOME>"\']+', raw)]
check('no production DB paths in config', all(not p.startswith('<LAB_HOME>') for p in prod_refs), prod_refs[:5])
env = {}
for line in (PROFILE/'.env').read_text().splitlines():
    s=line.strip()
    if s and not s.startswith('#') and '=' in s:
        k,v=s.split('=',1); env[k.strip()]=v
bad_env = [k for k in env if any(t in k for t in ('TELEGRAM','DISCORD','SLACK','A2A','HEARTBEAT','AGENTMAIL','GOOGLE','GITHUB','MOBILE','WHATSAPP','PEER','REDDIT','LIVEKIT','NOTION','DESTATIS','MINIMAX','XAI','GLM','NOUS','GEMINI'))]
check('no messaging/account env keys', not bad_env, bad_env)
allowed = {'OPENCODE_GO_API_KEY','DEEPSEEK_API_KEY','PARALLEL_API_KEY','TAVILY_API_KEY','EXA_API_KEY','BRAVE_SEARCH_API_KEY','FIRECRAWL_API_KEY','BFL_API_KEY','IMAGE_TOOLS_DEBUG','WEB_TOOLS_DEBUG','VISION_TOOLS_DEBUG','BROWSER_INACTIVITY_TIMEOUT','BROWSER_SESSION_TIMEOUT','TERMINAL_TIMEOUT','TERMINAL_LIFETIME_SECONDS','LCM_ENABLE_SLASH_COMMAND','LCM_SENSITIVE_PATTERNS_ENABLED','YANTRIKDB_RECALL_RERANK','LCM_DATABASE_PATH','YANTRIKDB_DB_PATH','API_SERVER_ENABLED','COMPANION_WORKSPACE_UPLOADS_ENABLED','HERMES_ATTACHMENT_PRODUCER_ENABLED'}
check('env allowlist exact', set(env) <= allowed, sorted(set(env)-allowed))
check('lab DB paths inside profile', env.get('LCM_DATABASE_PATH','').startswith(str(PROFILE)) and env.get('YANTRIKDB_DB_PATH','').startswith(str(PROFILE)))
check('API server disabled', env.get('API_SERVER_ENABLED','false').lower() == 'false')
for rel in ['hermes-agent', 'runtime/venv', 'runtime/python', 'scripts/capture_proxy.py', 'scripts/hermes-lab']:
    check(f'lab artifact exists: {rel}', (LAB/rel).exists())
# production config hash snapshot (read only)
import hashlib
prod_cfg = Path('<LAB_HOME>')
if prod_cfg.exists():
    check('production config untouched timestamp (informational)', True, time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(prod_cfg.stat().st_mtime)))
result = {'time': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'profile': str(PROFILE), 'checks': checks, 'ok': all(c['ok'] for c in checks)}
out = LAB/'results/phase0/isolation-check.json'
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
for c in checks:
    if not c['ok']:
        print('FAIL', c['name'], c['detail'])
print('ISOLATION_OK', result['ok'], 'checks', len(checks), 'failed', sum(not c['ok'] for c in checks), '->', out)
