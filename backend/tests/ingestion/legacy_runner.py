"""TEST-ONLY runner for the ungated broker orchestration (no release gate, no claim registration).

`service.process` was removed in DEV-010 so no public service entry point can process an upload without the
release gate. Tests that exercise the orchestration itself (dispatch fences, quota, manifest and retry behaviour)
call it through here. Never import this module from non-test code (an AST guard in tools/tests checks repo Python files for imports, names and string references; it cannot stop dynamic access in-process).
"""
from functools import partial

from modules.ingestion import service


def legacy_process(upload_id, store, scanner, parser):
    service._require_autocommit_io()
    return service._process(upload_id, store, scanner, parser,
                            partial(service._legacy_process_transition, upload_id))
