import hashlib
import json
import time
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from component_cases import ComponentCases

class Results(unittest.TestResult):
    def __init__(self):
        super().__init__(); self.rows = []; self.bad = {}; self.started = {}
    def startTest(self, test):
        super().startTest(test); self.started[test.id()] = time.monotonic()
    def addFailure(self,test,err):
        super().addFailure(test,err); self.bad[test.id()] = ('fail',self._exc_info_to_string(err,test))
    def addError(self,test,err):
        super().addError(test,err); self.bad[test.id()] = ('error',self._exc_info_to_string(err,test))
    def addSubTest(self,test,subtest,err):
        super().addSubTest(test,subtest,err)
        if err: self.bad[test.id()] = ('fail',self._exc_info_to_string(err,test))
    def stopTest(self,test):
        status,detail = self.bad.get(test.id(),('pass','All assertions passed'))
        self.rows.append({'id':test._testMethodName.removeprefix('test_'), 'status':status,
                          'detail':detail,'evidence':getattr(test,'evidence',[]),
                          'elapsed_ms':round((time.monotonic()-self.started[test.id()])*1000)})
        super().stopTest(test)

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    fingerprint = hashlib.sha256()
    for p in sorted((root/'McpServer'/'src').rglob('*.py')):
        fingerprint.update(str(p.relative_to(root)).encode()); fingerprint.update(p.read_bytes())
    start=time.monotonic(); result=Results()
    unittest.defaultTestLoader.loadTestsFromTestCase(ComponentCases).run(result)
    result.rows.append({'id':'TC08_sandbox_permission_recovery','status':'blocked',
        'detail':'Not implemented: supplied fault injector is empty and no bounded recovery orchestrator is included. A passing component suite does not establish Phase 1 acceptance.', 'evidence':[]})
    report={'run_id':str(uuid.uuid4()),'timestamp':datetime.now(timezone.utc).isoformat(),
            'source_sha256':fingerprint.hexdigest(),'mode':'mocked-component',
            'elapsed_ms':round((time.monotonic()-start)*1000),'results':result.rows,
            'limitations':['No live Docker execution, MCP transport, model inference or sandbox recovery is tested.',
             'TC02 verifies the current expected command for the benign fixture. It does not establish shell-injection safety.',
             'Additional >50-line execution coverage and audit persistence/failure coverage remain required.']}
    print(json.dumps(report))
