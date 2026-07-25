import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from utils import clean_number, is_tamil_only, normalize_scheme, split_value_tokens


class TestCleanNumber(unittest.TestCase):
    def test_indian_comma_grouping_is_concatenated_not_reparsed(self):
        # SRS section 15 worked example.
        self.assertEqual(clean_number("20,174,39,49"), 201743949)

    def test_placeholders_are_zero(self):
        for token in ("...", "-", "Nil", "nil", "--"):
            self.assertEqual(clean_number(token), 0)

    def test_negative_value(self):
        self.assertEqual(clean_number("-5,25"), -525)

    def test_plain_integer(self):
        self.assertEqual(clean_number(" 49"), 49)

    def test_unparsable_returns_none(self):
        self.assertIsNone(clean_number("abc"))


class TestSplitValueTokens(unittest.TestCase):
    def test_sign_stays_attached_to_its_number(self):
        # A cell can print "- 1,00,00" with a space after the minus sign;
        # naive text.split() would silently turn this positive.
        self.assertEqual(split_value_tokens("- 1,00,00"), ["-1,00,00"])

    def test_multiple_values_in_one_cell(self):
        self.assertEqual(
            split_value_tokens(" 20,503,69,90  432,74,95"),
            ["20,503,69,90", "432,74,95"],
        )

    def test_single_value(self):
        self.assertEqual(split_value_tokens(" 5,94,91"), ["5,94,91"])


class TestIsTamilOnly(unittest.TestCase):
    def test_english_label_is_not_tamil(self):
        self.assertFalse(is_tamil_only("Directorate of Elementary Education"))

    def test_legacy_font_tamil_is_detected_despite_stray_ascii_letters(self):
        # This legacy 8-bit Tamil font occasionally reuses a plain ASCII
        # letter slot (e.g. 'M') for a glyph, so a "no letters at all" rule
        # would misclassify it as English; density-based detection catches it.
        self.assertTrue(is_tamil_only("ªî£ì‚è‚ è™M Þò‚èè‹ "))

    def test_empty_string_is_not_tamil(self):
        self.assertFalse(is_tamil_only("   "))

    def test_bare_numeric_code_is_not_tamil(self):
        # A Major Head code sometimes prints in its own cell, separate from
        # its name ("2202" | "GENERAL EDUCATION" as two cells). A bare number
        # has 0% letter density -- the same signature the density check uses
        # for Tamil noise -- but is unambiguously not Tamil: legacy-font
        # Tamil glyphs are never plain ASCII digits. Filtering it out here
        # breaks the "NN Label" pattern the Major Head header regex requires.
        self.assertFalse(is_tamil_only("2202"))
        self.assertFalse(is_tamil_only("090"))


class TestNormalizeScheme(unittest.TestCase):
    def test_non_plan(self):
        self.assertEqual(normalize_scheme("I.Non-Plan"), "NON_PLAN")

    def test_state_plan(self):
        self.assertEqual(normalize_scheme("II.State Plan"), "STATE_PLAN")

    def test_centrally_sponsored(self):
        self.assertEqual(normalize_scheme("III.Centrally Sponsored Scheme"), "CSS")

    def test_unrecognized_returns_none(self):
        self.assertIsNone(normalize_scheme("Some Other Heading"))


if __name__ == "__main__":
    unittest.main()
