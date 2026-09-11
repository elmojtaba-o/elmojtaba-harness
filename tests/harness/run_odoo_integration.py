#!/usr/bin/env python3
"""Opt-in integration test: creates a NEW empty Odoo template, never copies company data.

Requires Odoo 17, PostgreSQL clients/access and an installed playwright package.
All database names are generated here; no existing template argument is accepted.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import urllib.request

SOURCE = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--odoo-bin', required=True)
    parser.add_argument('--odoo-python', required=True)
    parser.add_argument('--playwright-root', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    template = 'agent_harness_tpl_' + str(time.time_ns())
    assert template.startswith('agent_harness_tpl_')
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.update(PGHOST=env.get('PGHOST', '127.0.0.1'), PGPORT=env.get('PGPORT', '5432'), PGUSER=env.get('PGUSER', 'odoo'))
    pg_flags = ['-h', env['PGHOST'], '-p', env['PGPORT'], '-U', env['PGUSER']]
    checks = []
    with tempfile.TemporaryDirectory(prefix='agent-real-') as directory:
        root = Path(directory)
        repo = root / 'repo'
        repo.mkdir()
        shutil.copytree(SOURCE / 'scripts', repo / 'scripts')
        (repo / '.gitignore').write_text('node_modules/\nevidence/\n.agent-*\n')
        (repo / 'package.json').write_text('{"name":"agent-harness-integration","private":true}')
        (repo / 'playwright.config.cjs').write_text("module.exports={testDir:'./tests',use:{channel:'chrome',video:'on',viewport:{width:1280,height:800}},workers:1};\n")
        (repo / 'tests').mkdir()
        (repo / 'tests' / 'login.spec.cjs').write_text('''const {test,expect}=require('playwright/test');
test('isolated Odoo clone authenticates through the browser',async({page})=>{
  const base=process.env.ODOO_BASE_URL;
  const db=process.env.ODOO_DB;
  expect(db).toMatch(/^agent_harness_tpl_[0-9]+_i7$/);
  await page.goto(`${base}/web/login?db=${db}`);
  await page.locator('[name="login"]').fill('admin');
  await page.locator('[name="password"]').fill(process.env.ODOO_AGENT_ADMIN_PASSWORD || '123');
  await page.locator('button[type="submit"]').click();
  await expect(page).not.toHaveURL(/web\\/login/);
  const reply=await page.request.post(`${base}/web/session/get_session_info`,{data:{jsonrpc:'2.0',method:'call',params:{},id:1}});
  const session=(await reply.json()).result;
  expect(session.uid).toBeGreaterThan(0);
  expect(session.db).toBe(db);
  await expect(page.locator('.o_main_navbar')).toBeVisible({timeout:60000});
  await page.screenshot({path:'evidence/real-odoo-login.png'});
});
''')
        def run(command, **kwargs):
            result = subprocess.run(command, env=env, cwd=repo, text=True, capture_output=True, timeout=180, **kwargs)
            if result.returncode:
                raise RuntimeError('Command failed: ' + str(command[0]) + '\n' + result.stdout[-4000:] + result.stderr[-4000:])
            return result.stdout
        def mark(text):
            checks.append(text)
            print('PASS ' + text, flush=True)
        run(['git', 'init', '-b', 'main'])
        run(['git', 'add', '.'])
        run(['git', '-c', 'user.name=Harness', '-c', 'user.email=harness@example.invalid', 'commit', '-qm', 'Integration fixture'])
        run(['git', 'clone', '--bare', str(repo), str(root / 'origin.git')])
        run(['git', 'remote', 'add', 'origin', str(root / 'origin.git')])
        core = str(Path(args.odoo_bin).resolve().parent)
        addon_paths = core + '/addons,' + core + '/odoo/addons'
        env.update(ODOO_AGENT_CONFIG=str(root / 'no-user-config'), ODOO_REPO_ROOT=str(repo),
                   ODOO_WORKTREE_ROOT=str(root / 'worktrees'), ODOO_AGENT_STATE=str(root / 'state'),
                   ODOO_FILESTORE_ROOT=str(root / 'data' / 'filestore'), ODOO_BIN=args.odoo_bin,
                   ODOO_PYTHON=args.odoo_python, ODOO_ADDONS_EXTRA=addon_paths,
                   ODOO_TEMPLATE_DB=template, ODOO_BASE_PORT='18000', ODOO_PORT_SLOTS='50',
                   ODOO_AGENT_ADMIN_PASSWORD='123')
        script = lambda name: ['/bin/bash', str(repo / 'scripts' / ('odoo-agent-' + name + '.sh'))]
        created = False
        try:
            print('REAL ODOO: initializing a new empty template (base + web only)', flush=True)
            run(['createdb', *pg_flags, template])
            created = True
            startup = [args.odoo_python, args.odoo_bin, '--no-http', '--stop-after-init',
                       '--database', template, '--init', 'base,web', '--without-demo=all',
                       '--db_host', env['PGHOST'], '--db_port', env['PGPORT'], '--db_user', env['PGUSER'],
                       '--addons-path', addon_paths, '--data-dir', str(root / 'data'),
                       '--logfile', str(output / 'odoo-template-init.log')]
            run(startup)
            mark('fresh empty Odoo template initialized; no company database copied')
            run(script('up') + ['7', 'integration', '--odoo-version', '17'])
            mark('explicit Odoo 17 selection matches real runtime/template; issue instance is ready')
            worktree = root / 'worktrees' / 'issue-7'
            modules = worktree / 'node_modules'
            (modules / '.bin').mkdir(parents=True)
            (modules / 'playwright').symlink_to(Path(args.playwright_root).resolve())
            (modules / '.bin' / 'playwright').symlink_to(Path(args.playwright_root).resolve() / 'cli.js')
            print('REAL BROWSER: running login spec and recording the actual Odoo page', flush=True)
            print(run(script('evidence') + ['7', 'tests/login.spec.cjs']), flush=True)
            run(script('evidence') + ['7', '--verify'])
            mark('browser login passed; real video and commit/digest metadata verified')
            for artifact in (worktree / 'evidence').iterdir():
                shutil.copy2(artifact, output / artifact.name)
            run(script('down') + ['7', '--keep-worktree'])
            mark('suspend retains checkout and recovery state')
            run(script('up') + ['7', 'integration'])
            payload = json.dumps({'jsonrpc':'2.0','method':'call','params':{'db':template+'_i7','login':'admin','password':'123'},'id':1}).encode()
            request = urllib.request.Request('http://127.0.0.1:18014/web/session/authenticate', payload, {'Content-Type':'application/json'})
            with urllib.request.urlopen(request, timeout=20) as response:
                session = json.load(response)
            assert session['result']['uid'] > 0
            mark('resume recreates an authenticating Odoo runtime')
            run(script('down') + ['7'])
            assert not worktree.exists()
            assert not (root / 'state' / 'issue-7.env').exists()
            exists = run(['psql', '-X', *pg_flags, '-d', 'postgres', '-tAc', "SELECT count(*) FROM pg_database WHERE datname = '"+template+"_i7'"]).strip()
            assert exists == '0'
            mark('normal final cleanup removes worktree, state and issue database')
        finally:
            if (root / 'state' / 'issue-7.env').exists():
                print('CLEANUP: removing only this generated integration instance', flush=True)
                run(script('down') + ['7', '--force'])
            if created:
                run(['dropdb', *pg_flags, '--if-exists', template])
                print('CLEANUP: generated empty template removed', flush=True)
        (output / 'integration-results.json').write_text(json.dumps({'checks':checks,'count':len(checks),'company_data_used':False}, indent=2))
        print('REAL ODOO INTEGRATION: ' + str(len(checks)) + ' checks passed', flush=True)


if __name__ == '__main__':
    main()
