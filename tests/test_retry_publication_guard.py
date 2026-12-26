"""Focused regressions for the immutable release guard retry wrapper."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github/scripts/retry-publication-guard.py"
PUBLICATION_GUARD = types.ModuleType("publication_guard")
PUBLICATION_GUARD.publication_guard = lambda tag, sha: {"tag": tag, "sha": sha}
sys.modules["publication_guard"] = PUBLICATION_GUARD
SPEC = importlib.util.spec_from_file_location("retry_publication_guard", SCRIPT)
RETRY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RETRY)


def http_error(code):
    return HTTPError("https://example.test/release", code, "synthetic", {}, None)


class RetryPublicationGuard(unittest.TestCase):
    def test_503_recovers_with_bounded_backoff(self):
        outcomes = [http_error(503), http_error(503), {"immutable": True}]
        sleeps = []

        def guard(_tag, _sha):
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        self.assertEqual(
            RETRY.verify("v2.12.46", "a" * 40, guard=guard, sleep=sleeps.append),
            {"immutable": True},
        )
        self.assertEqual(sleeps, [2, 4])

    def test_503_exhaustion_fails_after_four_attempts(self):
        attempts = []
        sleeps = []

        def guard(_tag, _sha):
            attempts.append(1)
            raise http_error(503)

        with self.assertRaises(HTTPError) as raised:
            RETRY.verify("v2.12.46", "a" * 40, guard=guard, sleep=sleeps.append)
        self.assertEqual(raised.exception.code, 503)
        self.assertEqual(len(attempts), 4)
        self.assertEqual(sleeps, [2, 4, 8])

    def test_authorization_and_validation_fail_immediately(self):
        for error in (http_error(403), ValueError("release evidence changed")):
            with self.subTest(error=type(error).__name__):
                attempts = []
                sleeps = []

                def guard(_tag, _sha):
                    attempts.append(1)
                    raise error

                with self.assertRaises(type(error)):
                    RETRY.verify("v2.12.46", "a" * 40, guard=guard, sleep=sleeps.append)
                self.assertEqual(attempts, [1])
                self.assertEqual(sleeps, [])

    def test_workflow_uses_wrapper_in_prepare_and_pre_push_recheck(self):
        workflow = (ROOT / ".github/workflows/sync-release.yml").read_text()
        invocation = 'python3 .github/scripts/retry-publication-guard.py "$RELEASE_TAG" "$RELEASE_SHA"'
        self.assertEqual(workflow.count(invocation), 2)
        self.assertNotIn("python3 source/.github/scripts/publication_guard.py", workflow)


if __name__ == "__main__":
    unittest.main()
