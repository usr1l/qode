"""Pure/default and opt-in controlled native source-hint verification."""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.deepseek_runtime import patch_runtime
from local_harness.executables import default_deepseek_executable, linux_node
from test_deepseek import fixture_manager
import test_tool_discovery as discovery_fixture

ROOT=Path(__file__).resolve().parents[1]
PROMPT='Use web_search to find NBA scores for November 8, 2026, then reply DISCOVERY_DONE.'
PAIRS=(('NBA scores November 8 2026','NBA games results Sunday November 8 2026 final score'),
       ('NBA scores November 8 2026 final','NBA games results Sunday November 8 2026'))
LABEL='Official ESPN dated-scoreboard JSON endpoint candidate inferred from query; not a search-engine hit; not fetched; scores require fetching'
EXPECTED_HINT='\n\n['+LABEL+']\n'+json.dumps({'kind':'inferred-endpoint-candidate',
    'candidateUrl':'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261108',
    'requestedDate':'2026-11-08','fetched':False},separators=(',',':'))

class ScoreboardSourceTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node unavailable')
    def test_pure_parser_projection_and_agent_scope(self):
        subprocess.run(['node',str(ROOT/'tests/test_scoreboard_sources.mjs')],
                       check=True,capture_output=True,text=True,timeout=15)


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def normalize(value):
    encoded=json.dumps(value,sort_keys=True)
    encoded=re.sub(r'/[^"\s]*dsh-spill-[^"\s]*?/session-[^/"\s]+/[^"\s]+?\.txt',
                   'FULL_SPILL_LOCATOR',encoded)
    return json.loads(encoded)


def overlay(root, baseline, mode):
    def apply(*args, **kwargs):
        entries=launch_patch(*args, **kwargs)
        if baseline:
            source=ROOT/'scripts/deepseek_runtime/retrieval-policy'
            target=root/'source-baseline'
            target.mkdir(exist_ok=True)
            code=(source/'index.mjs').read_text()
            for line in ("import {applyScoreboardSourceProjection} from './scoreboard-sources.mjs';\n",
                         '  applyScoreboardSourceProjection(ctx, local);\n'):
                assert code.count(line)==1
                code=code.replace(line,'')
            (target/'index.mjs').write_text(code)
            for name in ('policy.mjs','web-images.mjs','scoreboards.mjs','web-focus.mjs'):
                shutil.copy(source/name,target/name)
            for entry in entries:
                for plugin in entry.get('insert',[]):
                    if plugin['id']=='qode-retrieval-policy':plugin['name']=str(target/'index.mjs')
        return entries+[
            {'id':'web','config':{'searchProvider':'qode-bing-rss','fetchProvider':'qode-fixture-scoreboard-sources'}},
            {'insert':[{'id':'fixture-scoreboard-sources','name':str(ROOT/'tests/fixtures/scoreboard_sources.mjs'),
                        'config':{'root':str(root),'mode':mode}}]}]
    return apply


def web_worker(config_path, port, baseline, mode):
    config=RuntimeConfig.from_env(config_path)
    patch_runtime(config.executable,apply=False)
    with patch('local_harness.model_relay.ModelManager',return_value=fixture_manager(config)), \
            patch('local_harness.deepseek_launch.launch_patch',side_effect=overlay(Path(config_path).parent,baseline,mode)):
        return launch(config,web=True,port=int(port),no_open=True)


def run_web(fixture, baseline, mode):
    from local_harness.browser import executable,runtime_directory
    from measure_efficiency import browser_driver
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    environment={**os.environ,'PYTHONPATH':str(ROOT/'tests')+os.pathsep+str(ROOT)}
    with (fixture.root/'source-web.log').open('w') as log:
        process=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--worker',
            str(fixture.root/'config.json'),str(port),str(int(baseline)),mode],
            env=environment,cwd=fixture.root,stdout=log,stderr=log)
        try:
            deadline=time.monotonic()+30;url=None
            while time.monotonic()<deadline and process.poll() is None:
                found=re.search(r'http://127.0.0.1:\d+/\?token=\S+',(fixture.root/'source-web.log').read_text())
                if found:url=found.group(0);break
                time.sleep(.1)
            if url is None:raise RuntimeError('Private source-hint web fixture did not start')
            options={'url':url,'package':str(runtime_directory()/'package.json'),'executable':executable(),
                     'profile':str(fixture.root/'source-viewer'),'workspace':str(fixture.root),'prompt':PROMPT}
            result=browser_driver([linux_node(),str(ROOT/'tests/measure_efficiency_ui.mjs')],options)
            if result.returncode:raise RuntimeError('Private source-hint web fixture failed: '+result.stderr[-1500:])
        finally:
            if process.poll() is None:process.send_signal(signal.SIGTERM)
            try:process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill();process.wait();raise RuntimeError('Private source-hint web fixture failed graceful shutdown')


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK')=='1','requires installed native runtime')
class NativeScoreboardSourceTests(unittest.TestCase):
    def trial(self, surface, queries=PAIRS[0], *, baseline=False, mode='valid', searches=1):
        patch_runtime(default_deepseek_executable(),apply=False)
        fixture=discovery_fixture.NativeToolDiscoveryTests('runTest');fixture.setUp()
        try:
            fixture.responses=[[('web_search',{'queries':list(queries)})] for _ in range(searches)]
            before=fixture.manager.adapter.call('snapshot')
            if surface=='web':run_web(fixture,baseline,mode)
            else:
                with patch('test_tool_discovery.launch_patch',side_effect=overlay(fixture.root,baseline,mode)):
                    fixture.run_turn(prompt=PROMPT)
            self.assertEqual(len(fixture.requests),searches+1)
            self.assertEqual(fixture.manager.adapter.call('snapshot'),before)
            self.assertTrue(all('reasoning_effort' not in request for request in fixture.requests))
            final_request=fixture.requests[-1]
            tools=[message['content'] for message in final_request['messages'] if message['role']=='tool']
            self.assertEqual(len(tools),searches)
            canonical=rows(fixture.root/'source-canonical.jsonl')
            final=rows(fixture.root/'source-final.jsonl')
            rss=rows(fixture.root/'source-rss.jsonl')
            if mode=='denied':
                self.assertFalse(rss)
                self.assertTrue(all('SCOREBOARD_SOURCE_NATIVE_GUARD_DENIED' in text for text in tools))
                self.assertTrue(all(LABEL not in text for text in tools));return
            if mode=='failure':
                self.assertTrue(all(LABEL not in text for text in tools));return
            self.assertEqual(len(canonical),searches)
            self.assertEqual(len(final),searches)
            self.assertEqual(len(rss),len(queries)*searches)
            self.assertTrue(all(row['body']==rss[0]['body'] for row in rss))
            self.assertTrue(all('www.bing.com' in row['url'] for row in rss))
            for record in canonical:
                self.assertEqual(len(record['value']['sources']),8)
                self.assertTrue(all(source['url'].startswith('https://engine.example.test/')
                                    for source in record['value']['sources']))
                self.assertNotIn(LABEL,json.dumps(record))
            for text,record in zip(tools,final):
                self.assertEqual(text,''.join(block['text'] for block in record['content']))
            all_spills=[];pending=[]
            for text in tools:pending.extend(re.findall(r'Full formatted result stored at: (.*?)\. ',text))
            visited=set()
            while pending:
                path=Path(pending.pop())
                if path in visited:continue
                visited.add(path);self.addCleanup(path.unlink,missing_ok=True)
                self.assertTrue(path.is_absolute());self.assertTrue(path.parent.parent.name.startswith('dsh-spill-'))
                self.assertEqual(path.stat().st_mode & 0o777,0o600)
                content=path.read_text();all_spills.append(content)
                pending.extend(re.findall(r'Full formatted result stored at: (.*?)\. ',content))
            self.assertTrue(all(LABEL not in content for content in all_spills))
            full=''.join(block['text'] for block in canonical[0]['content'])
            self.assertIn(full,all_spills)
            return {'texts':normalize(tools),'canonical':canonical,'spills':sorted(normalize(all_spills)),
                    'rss':rss,'tool_schemas':fixture.requests[0]['tools']}
        finally:fixture.doCleanups()

    def compare(self, surface, queries):
        baseline=self.trial(surface,queries,baseline=True)
        candidate=self.trial(surface,queries)
        self.assertEqual(baseline['canonical'],candidate['canonical'])
        self.assertEqual(baseline['spills'],candidate['spills'])
        self.assertEqual(baseline['rss'],candidate['rss'])
        self.assertEqual(baseline['tool_schemas'],candidate['tool_schemas'])
        self.assertNotIn(LABEL,baseline['texts'][0])
        self.assertEqual(candidate['texts'][0],baseline['texts'][0]+EXPECTED_HINT)

    def test_headless_actual_pairs_match_private_v3_wire_and_preserve_source(self):
        for pair in PAIRS:
            with self.subTest(pair=pair):self.compare('terminal',pair)

    def test_headless_repeated_search_is_single_scoped_append(self):
        result=self.trial('terminal',searches=2)
        self.assertTrue(all(text.count(LABEL)==1 and text.endswith(EXPECTED_HINT) for text in result['texts']))

    def test_headless_unrelated_and_native_denial_are_unchanged(self):
        unrelated=('NFL scores November 8 2026',)
        before=self.trial('terminal',unrelated,baseline=True);after=self.trial('terminal',unrelated)
        self.assertEqual(before,after)
        self.trial('terminal',mode='denied')
        self.trial('terminal',mode='failure')

    def test_native_context_disposes_scoped_hooks(self):
        root=patch_runtime(default_deepseek_executable(),apply=False)
        subprocess.run([linux_node(),str(ROOT/'tests/test_scoreboard_sources.mjs'),
                        str(root/'@deepseek-ai/dsh/package.json')],
                       check=True,capture_output=True,text=True,timeout=15)

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER')=='1','requires isolated native web browser')
    def test_standard_web_matches_private_v3_wire_and_preserves_source(self):
        self.compare('web',PAIRS[1])

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER')=='1','requires isolated native web browser')
    def test_standard_web_unrelated_and_native_denial_are_unchanged(self):
        unrelated=('NFL scores November 8 2026',)
        before=self.trial('web',unrelated,baseline=True);after=self.trial('web',unrelated)
        self.assertEqual(before,after)
        self.trial('web',mode='denied')


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--worker':
        raise SystemExit(web_worker(sys.argv[2],sys.argv[3],sys.argv[4]=='1',sys.argv[5]))
    unittest.main()
