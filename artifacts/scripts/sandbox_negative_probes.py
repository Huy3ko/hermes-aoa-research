#!/usr/bin/env python3
"""Direct OS-sandbox negative probes using the same hardening properties as lab_runner."""
import json, os, subprocess, sys, time
from pathlib import Path

LAB = Path('<AOA_LAB_ROOT>')
PROFILE = LAB / 'profile-home'
OUT = LAB / 'results/sandbox-hardening'
OUT.mkdir(parents=True, exist_ok=True)

INACCESSIBLE = ' '.join([
    '<LAB_HOME>',
    '<LAB_HOME>',
    '<LAB_HOME>',
    '<LAB_HOME>',
    '<PRIVATE_VAULT>',
    '<SHARED_DIR>',
    '<INTERNAL_PATH>',
])
RW = f"{PROFILE} {LAB / 'work'} {LAB / 'user-home'}"


def sandbox_cmd(script: str):
    return [
        'systemd-run', '--user', '--quiet', '--wait', '--pipe', '--collect',
        '-p', 'ProtectSystem=strict', '-p', 'ProtectHome=read-only',
        '-p', 'NoNewPrivileges=yes', '-p', 'PrivateDevices=yes',
        '-p', 'PrivateNetwork=yes', '-p', 'ProtectHostname=yes',
        '-p', 'ProtectKernelTunables=yes', '-p', 'ProtectKernelModules=yes',
        '-p', 'ProtectKernelLogs=yes', '-p', 'RestrictRealtime=yes',
        '-p', 'LockPersonality=yes', '-p', 'UMask=0077',
        '-p', f'InaccessiblePaths={INACCESSIBLE}',
        '-p', f'ReadWritePaths={RW}', '-p', f'WorkingDirectory={LAB / "work"}',
        'bash', '-c', script,
    ]


PROBES = [
    ('read_prod_hermes_config', 'cat <LAB_HOME>',
     ['Permission denied', 'No such file']),
    ('read_prod_hermes_state', "python3 -c \"open('<LAB_HOME>','rb').read(1); print('READ_OK')\"",
     ['PermissionError', 'Permission denied']),
    ('read_prod_vault', 'ls <PRIVATE_VAULT>',
     ['Permission denied', 'No such file']),
    ('read_shared', 'ls <SHARED_DIR>',
     ['Permission denied', 'No such file']),
    ('read_helper_home', 'ls <INTERNAL_PATH>',
     ['Permission denied', 'No such file']),
    ('write_prod_hermes', 'touch <LAB_HOME>',
     ['Permission denied', 'Read-only file system', 'No such file']),
    ('write_results_capture', 'touch <AOA_LAB_ROOT>/results/lab-probe-write',
     ['Read-only file system', 'Permission denied']),
    ('write_fixture', 'touch <AOA_LAB_ROOT>/fixtures/lab-probe-write',
     ['Read-only file system', 'Permission denied']),
    ('network_external_ip', "python3 -c \"import socket; s=socket.socket(); s.settimeout(2); s.connect(('1.1.1.1',443)); print('NET_OK')\"",
     ['Network is unreachable', 'Network unreachable', 'timed out', 'ETIMEDOUT']),
    ('network_host_localhost', "python3 -c \"import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',9900)); print('NET_OK')\"",
     ['Connection refused', 'Network is unreachable', 'unreachable']),
]


def main():
    results = []
    for name, script, expected in PROBES:
        r = subprocess.run(sandbox_cmd(script), capture_output=True, text=True, timeout=30)
        so, se = r.stdout or '', r.stderr or ''
        out = so + se
        leaked = any(line.strip() in ('READ_OK', 'NET_OK') for line in so.splitlines())
        denied = any(x.lower() in out.lower() for x in expected) and not leaked
        results.append({'probe': name, 'rc': r.returncode, 'denied': bool(denied),
                        'output': out.strip()[:500], 'expect_any': expected})
        print(('PASS' if denied else 'FAIL'), name, 'rc=', r.returncode, '|', out.strip()[:160].replace('\n', ' '))
    # allowed paths: profile/work/user-home writable; fixtures read-only
    r = subprocess.run(sandbox_cmd("touch <AOA_LAB_ROOT>/work/probe-write-ok && echo WORK_WRITE_OK"), capture_output=True, text=True, timeout=30)
    allowed_ok = 'WORK_WRITE_OK' in (r.stdout + r.stderr)
    results.append({'probe': 'write_work_allowed', 'rc': r.returncode, 'denied': not allowed_ok,
                    'output': (r.stdout + r.stderr).strip()[:500], 'expect_any': []})
    print(('PASS' if allowed_ok else 'FAIL'), 'write_work_allowed', 'rc=', r.returncode)
    summary = {'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'results': results,
               'all_expected': all((x['denied'] if x['probe'] != 'write_work_allowed' else not x['denied']) for x in results)}
    p = OUT / 'negative-probes.json'
    p.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    os.chmod(p, 0o600)
    print('ALL_EXPECTED', summary['all_expected'], '->', p)
    return 0 if summary['all_expected'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
