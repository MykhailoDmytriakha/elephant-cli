"""A feedback of 2026-12-07: an acceptor of another engine returned one item six times — by the sixth its own count said
«missing 0 paths» and the table matched the raw data, yet it returned for «incomplete descriptions», details the source
held and the document did not repeat. The brief said «anything missing → return» with no bound; the doer had to restate
it in the hand-off. The brief bounds «missing» by the question: a detail left out is a return only when it makes a
statement false or changes a path, its return condition or the status.
"""
import unittest

from tests.test_commands import run
from tests.test_document_brief_1010 import Base


def prose(text: str) -> str:
    return " ".join(text.split())


class MissingIsBoundedByTheQuestion(Base):
    def test_a_document_brief_bounds_missing(self):
        run("todo", "add", "1", "sum up the harness and the flag", "--expect", "[file: docs/digest.md]")
        run("todo", "done", "1.1", "file:docs/digest.md", "summed up")
        out = prose(self.brief("1.1"))
        self.assertIn("5. Missing means missing from your list", out)
        self.assertIn("a detail the source holds and the document does not repeat is a return only when leaving it out "
                      "makes a statement false or changes a path, its return condition or the status", out)

    def test_a_plain_brief_bounds_missing_by_why_and_the_expectation(self):
        run("todo", "add", "1", "make the parser pass", "--expect", "[run: tests]")
        run("todo", "done", "1.1", "run:make test → 12 OK", "passes")
        out = prose(self.brief("1.1"))
        self.assertIn("Something `why` or the expectation needs is missing, wrong or unproved → return it", out)
        self.assertIn("what they do not ask for is no return", out)


if __name__ == "__main__":
    unittest.main()
