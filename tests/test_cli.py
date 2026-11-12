"""Command dispatch without runtimes, models, or user data."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import cli
from local_harness.config import RuntimeConfig, saved_settings, save_settings

ROOT = Path(__file__).resolve().parents[1]

class CliTests(unittest.TestCase):
    def test_evaluation_requires_explicit_execution_and_preserves_quick_verify(self):
        from contextlib import redirect_stdout
        import io
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'unused-state'))
            with patch.object(cli.RuntimeConfig, 'from_env', return_value=config), patch(
                    'local_harness.deepseek_launch.launch') as launch, patch(
                    'local_harness.harness_evaluation._model_identity') as identity, redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.main(['harness', 'evaluate', '--suite', 'extended']), 0)
                self.assertIn('No model requests executed', output.getvalue())
                self.assertIn('Requires:', output.getvalue())
                self.assertFalse(Path(config.state_dir).exists())
                launch.assert_not_called()
                identity.assert_not_called()
            with patch.object(cli.RuntimeConfig, 'from_env', return_value=config), patch(
                    'local_harness.harness_verification.verify_harness', return_value=0) as verify:
                self.assertEqual(cli.main(['harness', 'verify', '--tools']), 0)
                verify.assert_called_once_with(config, 'deepseek', tools=True)
            with patch.object(cli.RuntimeConfig, 'from_env', return_value=config), patch(
                    'local_harness.harness_evaluation.evaluate_harness') as evaluate:
                self.assertEqual(cli.main(['harness', 'verify', '--execute-live']), 1)
                evaluate.assert_not_called()

    def test_skill_check_failure_status_and_native_session_dispatch(self):
        from contextlib import redirect_stdout
        import io
        config = RuntimeConfig()
        with patch.object(cli.RuntimeConfig, 'from_env', return_value=config), patch(
                'local_harness.skill_preflight.check_skill', return_value={'status': 'blocked'}) as offline, patch(
                'local_harness.skill_preflight.format_skill_check', return_value='blocked'), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['skills', 'check', 'fixture']), 1)
            offline.assert_called_once()
        with patch.object(cli.RuntimeConfig, 'from_env', return_value=config), patch(
                'local_harness.terminal_control.native_control_request',
                return_value={'result': {'status': 'limited'}}) as native, redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(['skills', 'check', 'fixture', '--session', 'native-session', '--json']), 0)
            self.assertEqual(json.loads(output.getvalue())['status'], 'limited')
            self.assertEqual(native.call_args.kwargs['operation'], 'skill-check')
            self.assertEqual(native.call_args.kwargs['session_id'], 'native-session')

    def test_default_terminal_enables_background_browser_without_opening_tab(self):
        with patch.object(cli.RuntimeConfig, "from_env", return_value=RuntimeConfig()), patch("local_harness.terminal_chat.run_terminal", return_value=0) as terminal, patch("local_harness.deepseek_launch.launch") as launch:
            self.assertEqual(cli.main([]), 0)
            terminal.assert_called_once()
            self.assertTrue(terminal.call_args.kwargs['start_browser'])
            launch.assert_not_called()

    def test_web_chat_and_resume_dispatch(self):
        for args, expected in [(["chat", "hello"], {"web": False, "prompt": "hello"}),
                               (["hello"], {"web": False, "prompt": "hello"}),
                               (["resume", "session-123", "--prompt", "continue"], {"web": False, "session_id": "session-123"})]:
            with self.subTest(args=args), patch.object(cli.RuntimeConfig, "from_env", return_value=RuntimeConfig()), patch("local_harness.deepseek_launch.launch", return_value=0) as launch:
                self.assertEqual(cli.main(args), 0)
                for key, value in expected.items(): self.assertEqual(launch.call_args.kwargs[key], value)

    def test_browser_controls_and_web_opt_out_dispatch(self):
        for args, expected in [(['web', '--no-open', '--port', '9123'], {'port': 9123, 'no_open': True}),
                               (['web', '--stop'], {'stop': True}), (['web', '--status'], {'status': True}),
                               (['web', '--foreground'], {'foreground': True})]:
            with self.subTest(args=args), patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                    'local_harness.web_commands.run_web', return_value=0) as run:
                self.assertEqual(cli.main(args), 0)
                for key, value in expected.items(): self.assertEqual(run.call_args.kwargs[key], value)
        with patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                'local_harness.terminal_chat.run_terminal', return_value=0) as terminal:
            self.assertEqual(cli.main(['--no-web']), 0)
            self.assertFalse(terminal.call_args.kwargs['start_browser'])

    def test_plain_terminal_is_explicit(self):
        with patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch('local_harness.terminal_chat.run_terminal', return_value=0) as terminal:
            self.assertEqual(cli.main(['--plain']), 0)
            self.assertTrue(terminal.call_args.kwargs['plain'])

    def test_resume_and_slash_alias_open_terminal_without_sending_a_prompt(self):
        for args, initial in [(['resume'], '/chats'), (['/resume'], '/chats'),
                              (['resume', 'session-123'], '/resume session-123'),
                              (['--no-web', '/resume', 'session-123', '--plain'], '/resume session-123')]:
            with self.subTest(args=args), patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                    'local_harness.terminal_chat.run_terminal', return_value=0) as terminal, patch(
                    'local_harness.deepseek_launch.launch') as launch:
                self.assertEqual(cli.main(args), 0)
                self.assertEqual(terminal.call_args.kwargs['initial_command'], initial)
                self.assertEqual(terminal.call_args.kwargs['start_browser'], '--no-web' not in args)
                launch.assert_not_called()

    def test_model_details_do_not_launch_a_harness(self):
        with patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                'local_harness.model_commands.run_model_command', return_value=0) as models, patch(
                'local_harness.deepseek_launch.launch') as launch:
            self.assertEqual(cli.main(['models', '--details']), 0)
            self.assertEqual(models.call_args.args[1], 'models')
            self.assertTrue(models.call_args.kwargs['details'])
            launch.assert_not_called()

    def test_unsupported_features_are_explicit_and_do_not_launch(self):
        for args in (["--image", "x.png"], ["resume", "../invalid"], ["resume", "--last"], ["resume", "--json"], ["resume", "--prompt", "hello"], ["chat"], ["chat", " "], ["--json"]):
            with self.subTest(args=args), patch.object(cli.RuntimeConfig, "from_env", return_value=RuntimeConfig()), patch("local_harness.deepseek_launch.launch") as launch:
                self.assertEqual(cli.main(args), 1)
                launch.assert_not_called()

    def test_config_before_command_and_command_named_prompt(self):
        with patch.object(cli.RuntimeConfig, "from_env", return_value=RuntimeConfig()) as load, patch("local_harness.deepseek_launch.launch", return_value=0) as launch:
            cli.main(["--config", "fixture.json", "chat", "--", "web"])
            load.assert_called_once_with("fixture.json")
            self.assertEqual(launch.call_args.kwargs["prompt"], "web")

    def test_help_without_configuration_or_installation(self):
        for command in ([], ["web"], ["chat"], ["resume"], ["harness"], ["setup"]):
            result = subprocess.run([str(ROOT / 'qode'), *command, '--help'], cwd='/tmp', capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('usage: qode', result.stdout)

    def test_schema_two_migration_preserves_settings_and_backs_up_on_save(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'config.json'
            old={'schema_version':2,'executable':'/old/codex','terminal_harness':'codex','model_load_options':{'gpu':{'ratio':.3}},'context_tokens':65536}
            original=json.dumps(old);path.write_text(original)
            new=saved_settings(path)
            self.assertEqual(new.schema_version,3)
            self.assertEqual(new.terminal_harness,'deepseek')
            self.assertEqual(new.legacy_codex_executable,'/old/codex')
            self.assertEqual(new.model_load_options,old['model_load_options'])
            self.assertEqual(new.context_tokens,65536)
            self.assertEqual(path.read_text(),original)
            backup=save_settings(new,path)
            self.assertEqual(backup.read_text(),original)
            self.assertEqual(saved_settings(path),new)
