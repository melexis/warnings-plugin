from unittest import TestCase

import pytest

from mlx.warnings import WarningsPlugin


class TestDoxygenWarnings(TestCase):
    @pytest.fixture(autouse=True)
    def caplog(self, caplog):
        self.caplog = caplog

    def setUp(self):
        self.warnings = WarningsPlugin()
        self.warnings.activate_checker_name("doxygen", True, None)

    def test_no_warning(self):
        dut = "This should not be treated as warning"
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 0)

    def test_sphinx_pseudo_files_in_mixed_log(self):
        warnings = WarningsPlugin(cq_enabled=True)
        sphinx = warnings.activate_checker_name("sphinx", True, None)
        doxygen = warnings.activate_checker_name("doxygen", True, None)
        warnings.check(
            "<rst_prolog>:9: WARNING: Field list ends without a blank line\n"
            "<unknown>:7: Warning: Found unknown command\n"
            "<rst_epilog>:2: ERROR: Unexpected indentation\n"
            "<unknown>:1: Detected potential recursive class relation\n"
        )

        self.assertEqual(warnings.return_count(), 4)
        self.assertEqual(sphinx.count, 2)
        self.assertEqual(doxygen.count, 2)
        self.assertEqual([entry["location"]["path"] for entry in sphinx.cq_findings],
                         ["<rst_prolog>", "<rst_epilog>"])
        self.assertEqual([entry["description"] for entry in doxygen.cq_findings],
                         ["Found unknown command", "Detected potential recursive class relation"])

    def test_sphinx_pseudo_file_with_only_doxygen_enabled(self):
        self.warnings.check("<rst_prolog>:9: WARNING: Unexpected unindent")
        self.assertEqual(self.warnings.return_count(), 0)
        self.assertEqual(self.caplog.messages, [])

    def test_sphinx_severity_in_doxygen_description(self):
        dut = "<unknown>:5: Warning: Unsupported tag <b>: ERROR: text"
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 1)
        self.assertEqual(self.caplog.messages, [dut])

    def test_single_warning(self):
        dut = "testfile.c:6: warning: group test: ignoring title \"Some test functions\" that does not match "\
              "old title \"Some freaky test functions\""
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 1)
        self.assertEqual([f"{dut}"], self.caplog.messages)

    def test_single_warning_mixed(self):
        dut1 = "This1 should not be treated as warning"
        dut2 = "testfile.c:6: warning: group test: ignoring title \"Some test functions\" that does not match "\
               "old title \"Some freaky test functions\""
        dut3 = "This should not be treated as warning2"
        self.warnings.check(dut1)
        self.warnings.check(dut2)
        self.warnings.check(dut3)
        self.assertEqual(self.warnings.return_count(), 1)
        self.assertEqual([f"{dut2}"], self.caplog.messages)

    def test_multiline(self):
        duterr1 = "testfile.c:6: warning: group test: ignoring title \"Some test functions\" that does not match "\
                  "old title \"Some freaky test functions\"\n"
        duterr2 = "testfile.c:8: warning: group test: ignoring title \"Some test functions\" that does not match "\
                  "old title \"Some freaky test functions\"\n"
        dut = "This1 should not be treated as warning\n"
        dut += duterr1
        dut += "This should not be treated as warning2\n"
        dut += duterr2
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 2)
        self.assertEqual([f"{duterr1.strip()}", f"{duterr2.strip()}"], self.caplog.messages)

    def test_indented_parameters_are_part_of_the_finding(self):
        checker = self.warnings.get_checker("doxygen")
        checker.cq_enabled = True
        description = "The following parameters of handleMessage() are not documented:\n" \
                      "  parameter 'message'\n\tparameter 'dispose'"
        self.warnings.check(f"src/input.c:485: warning: {description}\n"
                            "  src/next.c:9: error: a separate error\n"
                            "Unrelated build output\n")

        self.assertEqual(self.warnings.return_count(), 2)
        first, second = checker.cq_findings
        self.assertEqual(first["description"], description)
        self.assertEqual(first["location"]["positions"]["begin"]["line"], 485)
        self.assertEqual(second["description"], "a separate error")
        self.assertEqual(second["severity"], "critical")

    def test_indented_diagnostics_stay_separate(self):
        self.warnings.check("main.c:2: warning: first\r\n"
                            "  parameter 'value'\r\n"
                            "  <unknown>:3: Warning: second\r\n"
                            "  warning: third\r\n")
        self.assertEqual(self.warnings.return_count(), 3)
        self.assertEqual(self.caplog.messages, [
            "main.c:2: warning: first\r\n  parameter 'value'",
            "<unknown>:3: Warning: second",
            "warning: third",
        ])

    def test_indented_diagnostics_without_line_number_stay_separate(self):
        self.warnings.check("main.c:2: warning: first\n"
                            "  void ns::error::handle(int)\n"
                            "  C:/src/main.h(12): warning: second\n"
                            "  dot: error: third\n")
        self.assertEqual(self.warnings.return_count(), 3)
        self.assertEqual(self.caplog.messages[0], "main.c:2: warning: first\n  void ns::error::handle(int)")

    def test_exclude_pattern_anchored_to_first_line(self):
        checker = self.warnings.get_checker("doxygen")
        checker.add_patterns([r"^main\.c:2: .+ not documented:$"], checker.exclude_patterns)
        self.warnings.check("main.c:2: warning: The following parameters of f() are not documented:\n"
                            "  parameter 'x'\n"
                            "main.c:5: warning: The following parameters of g() are not documented:\n"
                            "  parameter 'y'\n")
        self.assertEqual(self.warnings.return_count(), 1)

    def test_git_warning(self):
        duterr1 = "testfile.c:6: warning: group test: ignoring title \"Some test functions\" that does not match "\
                  "old title \"Some freaky test functions\"\n"
        duterr2 = "testfile.c:8: warning: group test: ignoring title \"Some test functions\" that does not match "\
                  "old title \"Some freaky test functions\"\n"
        dut = "warning: notes ref refs/notes/review is invalid should not be treated as warning\n"
        dut += duterr1
        dut += "This should not be treated as warning2\n"
        dut += duterr2
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 2)
        self.assertEqual([f"{duterr1.strip()}", f"{duterr2.strip()}"], self.caplog.messages)

    def test_sphinx_deprecation_warning(self):
        duterr1 = "testfile.c:6: warning: group test: ignoring title \"Some test functions\" that does not match "\
                  "old title \"Some freaky test functions\"\n"
        dut = "/usr/local/lib/python3.5/dist-packages/sphinx/application.py:402: RemovedInSphinx20Warning: "\
              "app.info() is now deprecated. Use sphinx.util.logging instead. RemovedInSphinx20Warning)\n"
        dut += duterr1
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 1)
        self.assertEqual([f"{duterr1.strip()}"], self.caplog.messages)

    def test_doxygen_warnings_txt(self):
        dut_file = "tests/test_in/doxygen_warnings.txt"
        with open(dut_file) as open_file:
            self.warnings.check(open_file.read())
        self.assertEqual(self.warnings.return_count(), 22)
