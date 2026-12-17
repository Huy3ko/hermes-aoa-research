#!/usr/bin/env python3
"""Offline unit probes for the lab capability-lease plugin (no model calls)."""
import importlib.util, json, os, re, sys, tempfile, types
from pathlib import Path

PLUGIN = Path('<AOA_LAB_ROOT>/variants/lab-capability-lease/__init__.py')


def tool(name):
    return {'type': 'function', 'function': {'name': name, 'description': 'd', 'parameters': {}}}


ALL_TOOLS = ['terminal', 'read_file', 'write_file', 'patch', 'search_files', 'skills_list', 'skill_view',
             'clarify', 'tool_search', 'tool_describe', 'tool_call', 'execute_code', 'process_manage',
             'todo_list', 'session_search', 'lcm_recall', 'lcm_grep', 'lcm_load_session', 'web_search',
             'web_extract', 'lcm_expand', 'yantrikdb_recall', 'yantrikdb_remember', 'yantrikdb_tasks',
             'yantrikdb_conflicts', 'yantrikdb_relate', 'yantrikdb_links', 'yantrikdb_forget',
             'yantrikdb_correct', 'yantrikdb_reject_recalled', 'lcm_recent', 'skill_manage', 'unknown_tool']


def make_request():
    return {'messages': [{'role': 'system', 'content': 'SYSTEM'}, {'role': 'user', 'content': 'x'}],
            'tools': [tool(n) for n in ALL_TOOLS]}


def install_fake_registry(known=('web_search', 'web_extract'), fail=False):
    mod_tools = types.ModuleType('tools')
    mod_reg = types.ModuleType('tools.registry')

    class Reg:
        def get_schema(self, name):
            return {'name': name} if (not fail and name in known) else None

        def get_definitions(self, names, quiet=True):
            if fail:
                raise RuntimeError('registry offline')
            return [tool(n) for n in names if n in known]
    mod_reg.registry = Reg()
    mod_tools.registry = mod_reg
    sys.modules['tools'] = mod_tools
    sys.modules['tools.registry'] = mod_reg


def load_plugin(tmp):
    os.environ['LAB_CAPABILITY_LEASE'] = '1'
    os.environ['HERMES_HOME'] = tmp
    spec = importlib.util.spec_from_file_location('lease_under_test', PLUGIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def names(out):
    return [t['function']['name'] for t in out['request']['tools']]


def main():
    tmp = tempfile.mkdtemp(prefix='lease-unit-')
    install_fake_registry()
    mod = load_plugin(tmp)
    req = make_request()

    # 1. session isolation
    mod._on_pre_llm_call(session_id='s1', user_message='Analysiere die Datei foo.py')
    r1 = mod._on_llm_request(dict(req), session_id='s1')
    assert r1 and 'execute_code' in names(r1) and 'web_search' not in names(r1)
    mod._on_pre_llm_call(session_id='s2', user_message='Erinnere dich an eine frühere Präferenz')
    r2 = mod._on_llm_request(dict(req), session_id='s2')
    assert r2 and 'yantrikdb_recall' in names(r2) and 'execute_code' not in names(r2), names(r2)
    st = mod._load_state()
    assert set(st) == {'s1', 's2'} and 'anonymous' not in st, st.keys()
    assert st['s1']['profile'] == 'engineering' and st['s2']['profile'] == 'memory'
    r1b = mod._on_llm_request(dict(req), session_id='s1')
    assert r1b and 'execute_code' in names(r1b) and 'web_search' not in names(r1b)
    print('ok session_isolation')

    # 2. missing session key: no anonymous state, ephemeral core 11 tools
    keys_before = set(mod._load_state().keys())
    mod._on_pre_llm_call(session_id='', user_message='Analysiere die Datei foo.py')
    mod._on_pre_llm_call(session_id='anonymous', user_message='Analysiere die Datei foo.py')
    assert set(mod._load_state().keys()) == keys_before
    ranon = mod._on_llm_request(dict(req), session_id='')
    assert ranon and len(names(ranon)) == len(mod.BASE_TOOLS) and 'execute_code' not in names(ranon)
    assert 'profile="core"' in ranon['request']['messages'][0]['content']
    assert 'anonymous' not in mod._load_state()
    ev = mod._events_path().read_text()
    assert 'no_session_key' in ev
    print('ok anonymous_fail_safe')

    # 3. task_id fallback isolates from session keys
    mod._on_pre_llm_call(session_id='', task_id='task-9', user_message='Analysiere die Datei foo.py')
    assert 'task-9' in mod._load_state() and 'anonymous' not in mod._load_state()
    rt = mod._on_llm_request(dict(req), session_id='', task_id='task-9')
    assert rt and 'execute_code' in names(rt)
    print('ok task_id_fallback')

    # 4. registry failure: fail open, observable event, base tools remain
    s1 = mod._load_state()['s1']
    assert s1['profile'] == 'engineering'
    mod._on_pre_llm_call(session_id='s4', user_message='Analysiere die Datei foo.py')
    install_fake_registry(fail=True)
    req_base = {'messages': [{'role': 'system', 'content': 'SYSTEM'}, {'role': 'user', 'content': 'x'}],
                'tools': [tool(n) for n in mod.BASE_TOOLS]}
    r4 = mod._on_llm_request(req_base, session_id='s4')
    assert r4 is not None
    assert set(names(r4)) == set(mod.BASE_TOOLS), names(r4)
    block = r4['request']['messages'][0]['content']
    assert 'Registry lookup unavailable' in block
    assert 'registry_error' in mod._events_path().read_text()
    print('ok registry_failure_fail_open')

    # 5. on-demand extras: known tool persisted per session; unknown/anonymous ignored
    install_fake_registry()
    mod._on_post_tool_call(tool_name='tool_call', args={'calls': [{'name': 'web_search', 'arguments': {}}]},
                           result={'ok': True}, session_id='s1')
    assert 'web_search' in mod._load_state()['s1']['extras']
    # failed tool_call must not activate extras
    mod._on_post_tool_call(tool_name='tool_call', args={'calls': [{'name': 'web_extract', 'arguments': {}}]},
                           result={'error': 'not a known tool name'}, session_id='s1')
    assert 'web_extract' not in mod._load_state()['s1']['extras']
    mod._on_post_tool_call(tool_name='tool_call', args={'name': 'does_not_exist'}, result={'ok': True}, session_id='s1')
    assert 'does_not_exist' not in mod._load_state()['s1']['extras']
    mod._on_post_tool_call(tool_name='tool_call', args={'name': 'web_extract'}, result={'ok': True}, session_id='')
    assert 'web_extract' not in mod._load_state().get('s1', {}).get('extras', [])
    assert 'anonymous' not in mod._load_state()
    r1c = mod._on_llm_request(dict(req), session_id='s1')
    assert r1c and 'web_search' in names(r1c)
    print('ok on_demand_extras')

    # 6. release clears extras; Neue Aufgabe switches; 'wechseln' does not release
    mod._on_pre_llm_call(session_id='s1', user_message='Danke, die Aufgabe ist abgeschlossen.')
    s1 = mod._load_state()['s1']
    assert s1['profile'] == 'core' and s1['extras'] == []
    r1d = mod._on_llm_request(dict(req), session_id='s1')
    assert r1d and set(names(r1d)) <= set(mod.BASE_TOOLS)
    mod._on_pre_llm_call(session_id='s2', user_message='Neue Aufgabe: Recherchiere in den Quellen')
    assert mod._load_state()['s2']['profile'] == 'research'
    mod._on_pre_llm_call(session_id='s2', user_message='Wir wechseln die Perspektive und lesen weiter.')
    assert mod._load_state()['s2']['profile'] == 'research'
    print('ok release_and_switch')

    # 7. single lease block + idempotence
    r5 = mod._on_llm_request(dict(req), session_id='s2')
    assert r5 and len(re.findall(r'<capability-lease', r5['request']['messages'][0]['content'])) == 1
    r5b = mod._on_llm_request(r5['request'], session_id='s2')
    assert r5b is None
    print('ok single_block_idempotent')

    # 8. corrupt state recovers
    mod._state_path().write_text('{not json')
    mod._on_pre_llm_call(session_id='s6', user_message='Analysiere die Datei foo.py')
    assert mod._load_state()['s6']['profile'] == 'engineering'
    print('ok corrupt_state_recovery')

    print('ALL_LEASE_TESTS_PASSED', tmp)


if __name__ == '__main__':
    main()
