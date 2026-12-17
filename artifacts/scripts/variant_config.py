#!/usr/bin/env python3
"""Phase 2 variant config switching for the isolated lab profile (no production paths)."""
import json, os, shutil
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
PROFILE = LAB / 'profile-home'
BASE_CFG = LAB / 'variants/config.base.yaml'
DEFER_FILE = LAB / 'variants/phase2_defer.json'
DEFER_D_FILE = LAB / 'variants/phase2_defer_D.json'

C_EAGER = {
    'terminal', 'read_file', 'write_file', 'patch', 'search_files',
    'skills_list', 'skill_view', 'skill_manage', 'clarify',
    'tool_search', 'tool_describe', 'tool_call',
    'yantrikdb_recall', 'yantrikdb_remember', 'yantrikdb_tasks',
}


def defer_block(names):
    return '    defer:\n' + ''.join(f'      - {n}\n' for n in names)


def apply_config(variant: str):
    v = variant.upper()
    live = PROFILE / 'config.yaml'
    if not BASE_CFG.exists():
        raise RuntimeError(f'base config missing: {BASE_CFG}')
    text = BASE_CFG.read_text()
    if v in ('C', 'D'):
        dfile = DEFER_D_FILE if v == 'D' else DEFER_FILE
        names = json.loads(dfile.read_text())
        old = '    defer: []\n'
        if old not in text:
            raise RuntimeError('defer placeholder not found in base config')
        text = text.replace(old, defer_block(names), 1)
    live.write_text(text)
    os.chmod(live, 0o600)
    return {'variant': v, 'defer_count': len(json.loads((DEFER_D_FILE if v == 'D' else DEFER_FILE).read_text())) if v in ('C', 'D') else 0}


if __name__ == '__main__':
    import sys
    print(apply_config(sys.argv[1]))
