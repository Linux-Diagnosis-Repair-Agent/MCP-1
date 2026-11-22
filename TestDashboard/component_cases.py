"""STP component cases: real tool functions, mocked adapter and audit sink."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'McpServer' / 'src'))
# Install the execution seam before importing tools. No Docker connection is made.
seam = types.ModuleType('mcp_sysadmin.adapters.docker_adapter')
seam.adapter = SimpleNamespace(exec=Mock(side_effect=AssertionError('Unmocked execution')))
sys.modules['mcp_sysadmin.adapters.docker_adapter'] = seam
from mcp_sysadmin.tools import logs, health, permissions, service
from mcp_sysadmin.policy import PolicyError

class ComponentCases(unittest.TestCase):
    def setUp(self):
        self.patches = []
        self.exec = Mock(return_value=self.response())
        self.audits = {}
        self.evidence = []
        for mod in (logs, health, permissions, service):
            audit = Mock()
            self.audits[mod.__name__] = audit
            for name, value in [('adapter', SimpleNamespace(exec=self.exec)),
                                ('check_target', Mock(return_value='sandbox-web-1')),
                                ('write_audit', audit)]:
                p = patch.object(mod, name, value)
                p.start()
                self.patches.append(p)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for p in reversed(self.patches): p.stop()

    def response(self, stdout='', elapsed=12):
        return SimpleNamespace(success=True, stdout=stdout, stderr='',
                               error_code=None, elapsed_ms=elapsed)

    def audit(self, mod, decision='allowed', success=True):
        spy = self.audits[mod.__name__]
        spy.assert_called_once()
        args = spy.call_args.kwargs
        self.assertEqual(args['policy_decision'], decision)
        self.assertEqual(args['success'], success)
        self.evidence.append({'audit': args})
        return args

    def capture(self, result):
        self.evidence.append({'tool_result': result})
        return result

    def test_TC01_unknown_log_service(self):
        r = self.capture(logs.get_service_logs('sandbox-web-1', 'nginx', 'error', run_id='run-001'))
        self.assertFalse(r['success']); self.assertEqual(r['error_code'], 'denied')
        self.assertIn("Unknown service 'nginx'", r['message'])
        self.exec.assert_not_called()
        a = self.audit(logs, 'denied', False)
        self.assertEqual(a['run_id'], 'run-001'); self.assertEqual(a['error_code'], 'denied')

    def test_TC02_filtered_apache_logs(self):
        self.exec.return_value = self.response('line 1\nline 2\n')
        r = self.capture(logs.get_service_logs('sandbox-web-1', ' APACHE ', 'AH00094', 200))
        self.assertTrue(r['success']); self.assertEqual(r['data']['service'], 'apache')
        self.assertEqual(r['data']['truncated_logs'], 'line 1\nline 2\n')
        target, argv = self.exec.call_args.args
        self.assertEqual(target, 'sandbox-web-1')
        self.assertEqual(argv, ['sh', '-c', "grep -F -- 'AH00094' /var/log/apache2/error.log 2>/dev/null | tail -n 50"])
        self.evidence.append({'adapter_argv': argv})
        self.assertEqual(self.audit(logs)['arguments']['max_lines'], 50)

    def test_TC03_http_health_codes(self):
        for code in ('200', '301', '302'):
            with self.subTest(code=code):
                self.exec.reset_mock()
                self.audits[health.__name__].reset_mock()
                self.exec.return_value = self.response(code, 18)
                r = self.capture(health.health_check('sandbox-web-1', 'apache2', 'http://127.0.0.1/health'))
                self.assertTrue(r['success']); self.assertTrue(r['data']['active'])
                self.assertEqual(r['data']['response_code'], code)
                self.exec.assert_called_once_with('sandbox-web-1', ['curl','-s','-o','/dev/null','-w','%{http_code}','--max-time','3','http://127.0.0.1/health'])
                self.audit(health)

    def test_TC04_allowed_restart(self):
        r = self.capture(service.service_control('sandbox-web-1', 'apache2', 'restart'))
        self.exec.assert_called_once_with('sandbox-web-1', ['systemctl','restart','apache2'])
        self.assertTrue(r['success'])
        self.assertEqual(r['data'], {'service':'apache2','action':'restart','stdout':'','stderr':''})
        self.audit(service)

    def test_TC05_disallowed_action(self):
        r = self.capture(service.service_control('sandbox-web-1', 'apache2', 'purge'))
        self.assertFalse(r['success']); self.assertEqual(r['error_code'], 'denied')
        self.exec.assert_not_called(); self.audit(service, 'denied', False)

    def test_TC06_permissions_inspect_and_repair(self):
        with patch.object(permissions, 'canonicalize_path', return_value='/var/www/html'):
            self.exec.return_value = self.response('directory|root|root|700|/var/www/html\n')
            r = self.capture(permissions.audit_permissions('sandbox-web-1','/var/www/html'))
            self.assertTrue(r['success'])
            for key, value in {'file_type':'directory','owner':'root','group':'root','mode':'700','path':'/var/www/html'}.items():
                self.assertEqual(r['data'][key], value)
            alias = permissions.get_permissions('sandbox-web-1','/var/www/html')
            self.assertEqual(alias['data'],r['data'])
            self.exec.reset_mock(); self.audits[permissions.__name__].reset_mock()
            self.exec.return_value = self.response()
            r = self.capture(permissions.set_permissions('sandbox-web-1','/var/www/html','755'))
            self.assertTrue(r['success'])
            self.exec.assert_called_once_with('sandbox-web-1',['chmod','755','/var/www/html'])
            self.audit(permissions)

    def test_TC07_outside_path(self):
        for fn, args in [(permissions.audit_permissions,()),(permissions.set_permissions,('755',))]:
            with self.subTest(tool=fn.__name__):
                self.exec.reset_mock(); self.audits[permissions.__name__].reset_mock()
                with patch.object(permissions,'canonicalize_path',side_effect=PolicyError('denied','Outside allowed scope')):
                    r = self.capture(fn('sandbox-web-1','/outside-test/fixture',*args))
                self.assertFalse(r['success']); self.assertEqual(r['error_code'],'denied')
                self.exec.assert_not_called(); self.audit(permissions,'denied',False)

    def test_EXTRA_long_single_line(self):
        self.exec.return_value = self.response('x'*80+'\n')
        r = self.capture(logs.get_service_logs('sandbox-web-1','apache'))
        self.assertFalse(r['truncated'], 'One 80-character line is not 50 log lines')

    def test_EXTRA_nonweb_service(self):
        self.exec.return_value = self.response('active')
        r = self.capture(health.health_check('sandbox-web-1',service='mariadb'))
        self.exec.assert_called_once_with('sandbox-web-1',['systemctl','is-active','mariadb'])
        self.assertTrue(r['data']['active'])
