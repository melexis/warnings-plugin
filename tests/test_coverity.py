import filecmp
import os
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import pytest

from mlx.warnings import Finding, WarningsPlugin, warnings_wrapper
from mlx.warnings.regex_checker import coverity_pattern

TEST_IN_DIR = Path(__file__).parent / "test_in"
TEST_OUT_DIR = Path(__file__).parent / "test_out"


def ordered(obj):
    if isinstance(obj, dict):
        return sorted((k, ordered(v)) for k, v in obj.items())
    if isinstance(obj, list):
        return sorted(ordered(x) for x in obj)
    else:
        return obj


@patch.dict(os.environ, {
    "MIN_UNCLASSIFIED": "8", "MAX_UNCLASSIFIED": "8",
    "MIN_INTENTIONAL": "1", "MAX_INTENTIONAL": "1",
    "MIN_FALSE_POSITIVE": "2", "MAX_FALSE_POSITIVE": "2",
})
class TestCoverityWarnings(TestCase):
    @pytest.fixture(autouse=True)
    def caplog(self, caplog):
        self.caplog = caplog

    def setUp(self):
        Finding.fingerprints = {}
        self.warnings = WarningsPlugin()
        self.warnings.activate_checker_name("coverity", True, None)

    def test_no_warning_normal_text(self):
        dut = "This should not be treated as warning"
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 0)

    def test_no_warning_but_still_command_output(self):
        dut = "src/something/src/somefile.c:82: 1. misra_violation: Essential type of the left hand operand \"0U\" "\
              "(unsigned) is not the same as that of the right operand \"1U\"(signed)."
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 0)

    def test_single_warning(self):
        dut = "/src/somefile.c:82: CID 113396 (#2 of 2): Coding standard violation (MISRA C-2012 Rule 10.1): "\
              "Unclassified, Unspecified, Undecided, owner is nobody, first detected on 2017-07-27."
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 1)
        self.assertEqual([f"{dut}"], self.caplog.messages)

    def test_single_warning_count_one(self):
        dut1 = "/src/somefile.c:80: CID 113396 (#1 of 2): Coding standard violation (MISRA C-2012 Rule 10.1): "\
               "Unclassified, Unspecified, Undecided, owner is nobody, first detected on 2017-07-27."
        dut2 = "/src/somefile.c:82: CID 113396 (#2 of 2): Coding standard violation (MISRA C-2012 Rule 10.1): "\
               "Unclassified, Unspecified, Undecided, owner is nobody, first detected on 2017-07-27."
        self.warnings.check(dut1)
        self.warnings.check(dut2)
        self.assertEqual(self.warnings.return_count(), 1)
        self.assertEqual([f"{dut2}"], self.caplog.messages)

    def test_single_warning_real_output(self):
        dut1 = "/src/somefile.c:80: CID 113396 (#1 of 2): Coding standard violation (MISRA C-2012 Rule 10.1): "\
               "Unclassified, Unspecified, Undecided, owner is nobody, first detected on 2017-07-27."
        dut2 = "/src/somefile.c:82: CID 113396 (#2 of 2): Coding standard violation (MISRA C-2012 Rule 10.1): "\
               "Unclassified, Unspecified, Undecided, owner is nobody, first detected on 2017-07-27."
        dut3 = "src/something/src/somefile.c:82: 1. misra_violation: Essential type of the left hand operand \"0U\" "\
               "(unsigned) is not the same as that of the right operand \"1U\"(signed)."
        self.warnings.check(dut1)
        self.warnings.check(dut2)
        self.warnings.check(dut3)
        self.assertEqual(self.warnings.return_count(), 1)
        self.assertEqual([f"{dut2}"], self.caplog.messages)

    def test_code_quality_without_config(self):
        filename = "coverity_cq.json"
        out_file = str(TEST_OUT_DIR / filename)
        ref_file = str(TEST_IN_DIR / filename)
        retval = warnings_wrapper([
            "--coverity",
            "--code-quality", out_file,
            str(TEST_IN_DIR / "coverity_full.txt"),
        ])
        self.assertEqual(11, retval)
        self.assertTrue(filecmp.cmp(out_file, ref_file))

    def test_code_quality_with_config_pass(self):
        filename = "coverity_cq.json"
        out_file = str(TEST_OUT_DIR / filename)
        ref_file = str(TEST_IN_DIR / filename)
        retval = warnings_wrapper([
            "--code-quality", out_file,
            "--config", str(TEST_IN_DIR / "config_example_coverity.yml"),
            str(TEST_IN_DIR / "coverity_full.txt"),
        ])
        self.assertEqual(0, retval)
        self.assertTrue(filecmp.cmp(out_file, ref_file))

    @patch.dict(os.environ, {
        "MIN_UNCLASSIFIED": "11", "MAX_UNCLASSIFIED": "-1",
        "MIN_FALSE_POSITIVE": "0", "MAX_FALSE_POSITIVE": "1",
    })
    def test_code_quality_with_config_fail(self):
        filename = "coverity_cq.json"
        out_file = str(TEST_OUT_DIR / filename)
        ref_file = str(TEST_IN_DIR / filename)
        retval = warnings_wrapper([
            "--code-quality", out_file,
            "--config", str(TEST_IN_DIR / "config_example_coverity.yml"),
            str(TEST_IN_DIR / "coverity_full.txt"),
        ])
        self.assertEqual(10, retval)  # 8 + 2 not within range 6 and 7
        self.assertTrue(filecmp.cmp(out_file, ref_file))

    def test_windows_and_unix_path_variants(self):
        cases = [
            (
                r"C:\Program Files (x86)\My App\src\main.c:12:4: CID 100 (#1 of 1): "
                r"Null pointer (FORWARD_NULL): Bug, High, Fix, owner is dev.",
                {
                    "path": r"C:\Program Files (x86)\My App\src\main.c",
                    "line": "12",
                    "column": "4",
                    "cid": "100",
                    "curr": "1",
                    "max": "1",
                    "checker": "Null pointer (FORWARD_NULL)",
                    "classification": "Bug",
                },
            ),
            (
                "C:/dir with spaces/c++/foo.cpp:42: CID 101 (#1 of 2): "
                "Dead code: Pending, Medium, Fix.",
                {
                    "path": "C:/dir with spaces/c++/foo.cpp",
                    "line": "42",
                    "column": None,
                    "cid": "101",
                    "curr": "1",
                    "max": "2",
                    "checker": "Dead code",
                    "classification": "Pending",
                },
            ),
            (
                r"C:\src\file.c: CID 102 (#2 of 2): Uninit: Intentional, Low, Ignore.",
                {
                    "path": r"C:\src\file.c",
                    "line": None,
                    "column": None,
                    "cid": "102",
                    "curr": "2",
                    "max": "2",
                    "checker": "Uninit",
                    "classification": "Intentional",
                },
            ),
            (
                r"\\server\share\dir\file.c:5:9:CID 103 (#1 of 1): "
                r"Overrun: False Positive, Minor, Ignore.",
                {
                    "path": r"\\server\share\dir\file.c",
                    "line": "5",
                    "column": "9",
                    "cid": "103",
                    "curr": "1",
                    "max": "1",
                    "checker": "Overrun",
                    "classification": "False Positive",
                },
            ),
            (
                "  /src/with space/file.c:82:CID 104 (#1 of 1): "
                "Check: Unclassified, Unspecified, Undecided.",
                {
                    "path": "/src/with space/file.c",
                    "line": "82",
                    "column": None,
                    "cid": "104",
                    "curr": "1",
                    "max": "1",
                    "checker": "Check",
                    "classification": "Unclassified",
                },
            ),
        ]
        for line, expected in cases:
            with self.subTest(line=line):
                match = coverity_pattern.search(line)
                self.assertIsNotNone(match)
                self.assertEqual(match.groupdict(), expected)

    def test_checker_and_description_with_colons(self):
        line_colon_in_desc = (
            "some/path/boot.c:32:5: CID 446411 (#1 of 1): "
            "Infinite loop (INFINITE_LOOP): "
            "Unclassified, Unspecified, Undecided, owner is a, note: foo bar, baz."
        )
        match = coverity_pattern.search(line_colon_in_desc)
        self.assertIsNotNone(match)
        self.assertEqual(match.group("checker"), "Infinite loop (INFINITE_LOOP)")
        self.assertEqual(match.group("classification"), "Unclassified")

        line_colon_in_checker = (
            "some/path/boot.c:32:5: CID 446412 (#1 of 1): "
            "MISRA C-2012 Directive 4.10: Precautions shall be taken: "
            "Unclassified, Unspecified, Undecided."
        )
        match = coverity_pattern.search(line_colon_in_checker)
        self.assertIsNotNone(match)
        self.assertEqual(match.group("checker"), "MISRA C-2012 Directive 4.10: Precautions shall be taken")
        self.assertEqual(match.group("classification"), "Unclassified")

        self.warnings.check(f"{line_colon_in_desc}\n{line_colon_in_checker}")
        self.assertEqual(self.warnings.return_count(), 2)

    def test_crlf_line_endings(self):
        line = (
            "src/file.c:10:2: CID 200 (#1 of 1): "
            "Check: Unclassified, Unspecified, Undecided.\r\n"
        )
        match = coverity_pattern.search(line)
        self.assertIsNotNone(match)
        self.assertFalse(match.group(0).endswith("\r"))

    def test_non_matching_lines(self):
        non_matching = [
            "Coverity: unclassified   | some/path/boot.c:32:5: CID 446411 (#1 of 1): "
            "Infinite loop (INFINITE_LOOP): Unclassified, Unspecified, Undecided.",
            "Note: see src/file.c:82: CID 113396 (#1 of 1): Checker: Unclassified, details.",
            "src/file.c:82: CID 113396: Checker: Unclassified, details.",
            "src/file.c:82: CID 113396 (#1 of 1): Checker: Unclassified without comma",
            "src/file.c:82: CID 113396 (#1 of 1): Checker: Unclassified,",
            "src/file.c:82: : CID 113396 (#1 of 1): Checker: Unclassified, details.",
        ]
        for line in non_matching:
            with self.subTest(line=line):
                self.assertIsNone(coverity_pattern.search(line))
                self.warnings.check(line)
        self.assertEqual(self.warnings.return_count(), 0)

    def test_unrecognized_classification_logs_warning(self):
        dut = (
            "src/file.c:10:1: CID 300 (#1 of 1): "
            "Check: Unknown Class, Unspecified, Undecided."
        )
        self.warnings.check(dut)
        self.assertEqual(self.warnings.return_count(), 0)
        self.assertIn("Unrecognized classification 'Unknown Class'", self.caplog.text)

    def test_coverity_regex_linear_time(self):
        n = 20000
        adversarial_inputs = [
            "a" * n,
            "a " * (n // 2),
            " " * n,
            "a:1:2:" * (n // 6),
            "a.c:1: CID 1 (#1 of 1): " + "a: " * (n // 3),
            "a.c:1: CID 1 (#1 of 1): foo: " + "a " * (n // 2),
            "a.c:1: CID 1 (#1 of 1): " + ("a: " * (n // 6)) + "b" * (n // 2),
            "C:\\" + "dir with space\\" * (n // 15),
        ]
        for content in adversarial_inputs:
            start = time.perf_counter()
            result = coverity_pattern.search(content)
            elapsed = time.perf_counter() - start
            self.assertIsNone(result)
            self.assertLess(elapsed, 0.25, f"Regex took too long ({elapsed:.3f}s) on input length {len(content)}")
