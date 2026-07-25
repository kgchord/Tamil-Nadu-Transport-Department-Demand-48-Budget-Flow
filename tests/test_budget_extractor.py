import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from budget_extractor import HierarchyState, deduplicate_facts, process_page
from metadata import extract_major_heads


def _row(y, *cell_pairs):
    return (y, list(cell_pairs))


class TestProcessPage(unittest.TestCase):
    """Exercises the row classifier against hand-built rows shaped like the
    real PDF layout, since a live PDF fixture would be too large to check in.
    """

    def _base_rows(self):
        return [
            _row(100, (223.6, "43 01   Secretariat")),
            _row(150, (172.9, "2251-00 SECRETARIAT - SOCIAL SERVICES")),
            _row(160, (187.7, "090 Secretariat")),
            _row(170, (194.8, "I.Non-Plan")),
        ]

    def test_detailed_head_kept_object_head_children_skipped(self):
        rows = self._base_rows() + [
            _row(180, (191.8, "01 Salaries"), (315.8, " 2,72,75"), (360.8, " 2,77,29"),
                 (405.8, " 2,88,55"), (450.8, " 2,92,85"), (487.4, "2251 00 090 AX 0008")),
            _row(190, (196.7, "01 Pay"), (315.8, " 2,32,30"), (360.8, " 2,39,86"),
                 (405.8, " 2,46,06"), (450.8, " 2,50,43"), (487.4, "2251 00 090 AX 0106")),
            _row(200, (196.7, "02 Medical Allowance"), (332.2, " 77"), (377.1, " 78"),
                 (422.1, " 78"), (467.1, " 78"), (487.4, "2251 00 090 AX 0115")),
        ]
        state = HierarchyState()
        facts = process_page(15, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["detailed_head"], "Salaries")
        self.assertEqual(facts[0]["budget_amount"], 29285)
        self.assertEqual(facts[0]["major_head"], "2251")
        self.assertEqual(facts[0]["scheme_type"], "NON_PLAN")

    def test_wrapped_label_is_reassembled_before_amount_row(self):
        rows = self._base_rows() + [
            _row(180, (191.8, "33 Payments for")),
            _row(190, (204.9, "Professional and Special")),
            _row(200, (204.9, "Services"), (315.8, " 1,15,52"), (371.0, " 1,22"),
                 (411.9, " 44,17"), (461.0, " 1,22"), (487.4, "2251 00 090 AX 3309")),
        ]
        state = HierarchyState()
        facts = process_page(16, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["detailed_head"], "Payments for Professional and Special Services")
        self.assertEqual(facts[0]["budget_amount"], 122)

    def test_amount_less_group_header_does_not_poison_baseline(self):
        # "49 Festival Advances" carries a D.P. Code but no amount; the real
        # Detailed Head rows that follow sit ~5pt deeper and must not be
        # misread as its Object Head children just because it moved the
        # baseline first.
        rows = self._base_rows() + [
            _row(180, (191.8, "49 Festival Advances"), (487.4, "2251 00 090 AX 4915")),
            _row(190, (196.7, "01 Festival Advances-Debit"), (326.0, " 3,50"), (371.0, " 5,25"),
                 (416.0, " 5,25"), (461.0, " 5,25"), (487.4, "2251 00 090 AX 4916")),
        ]
        state = HierarchyState()
        facts = process_page(16, rows, state)

        # The bare header is dropped (no amount); its only "child" becomes
        # the first real leaf and is kept as the Detailed Head.
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["budget_amount"], 525)

    def test_negative_value_keeps_its_sign(self):
        rows = self._base_rows() + [
            _row(180, (191.8, "77 Deduct-Recoveries"), (313.2, "- 2,65,06"), (364.3, "- 31,20"),
                 (403.2, "- 1,00,00"), (448.2, "- 1,00,00"), (487.4, "2251 00 090 AA 7701")),
        ]
        state = HierarchyState()
        facts = process_page(16, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["budget_amount"], -10000)

    def test_dp_code_x0_variance_across_pages_does_not_corrupt_amount(self):
        # Some pages print the D.P. Code column ~13pt further left; it must
        # still be excluded from the value tokens rather than read as the
        # last "amount".
        rows = self._base_rows() + [
            _row(180, (191.3, "09 Others"), (327.0, "..."), (370.8, " 1"),
                 (414.5, " 1"), (458.3, " 1"), (474.0, "2202 02 107 SA 1292")),
        ]
        state = HierarchyState()
        facts = process_page(65, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["budget_amount"], 1)

    def test_repeated_page_banner_does_not_reset_baseline_mid_group(self):
        # A Detailed Head's own aggregate row can be the last row on one page,
        # with its Object Head children starting the next page. Every page
        # repeats the "43 03 Directorate of School Education" banner; if that
        # repeat were treated as a real department transition it would reset
        # the indentation baseline and the next page's children (same indent
        # as a fresh Detailed Head) would wrongly be kept as their own rows,
        # double-counting money already in the parent aggregate.
        state = HierarchyState()
        page1_rows = self._base_rows() + [
            _row(180, (191.8, "79 Salary Grants"), (301.6, " 22,18,83,40  22,44,85,58  25,37,39,67  24,77,99,68"),
                 (487.4, "2202 02 110 AA 7902")),
        ]
        process_page(79, page1_rows, state)

        page2_rows = self._base_rows() + [
            _row(150, (196.7, "01 Pay"), (301.6, " 11,77,97,36"),
                 (350.6, " 9,77,90,46  10,78,66,93  10,52,26,94"), (487.4, "2202 02 110 AA 7911")),
        ]
        facts = process_page(80, page2_rows, state)

        self.assertEqual(facts, [])

    def test_split_leaf_with_repeated_dp_code_is_reunited(self):
        # 2016-17 edition, "BH Loans to Secretariat ... Department" (p.18):
        # the D.P. Code prints on the label row with no amounts, then prints
        # AGAIN on the next row together with the 4 amounts and no label.
        # Both halves must produce exactly one fact.
        rows = self._base_rows() + [
            _row(264, (177.4, "Department "), (487.4, "7610 00 201 BH 0007")),
            _row(277, (336.2, "..."), (366.9, " 10,00"), (426.2, " 1"),
                 (456.9, " 10,01"), (487.4, "7610 00 201 BH 0007")),
        ]
        state = HierarchyState()
        facts = process_page(18, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["budget_amount"], 1001)
        self.assertEqual(facts[0]["major_head"], "7610")

    def test_letter_prefixed_wrapped_label_is_reassembled(self):
        # 2016-17 RBE edition, "AB Ways and Means Advance to Sarva Shiksha
        # Abhiyan" (p.52): the label wraps across two rows, both starting
        # with a letter scheme-code ("AB") rather than a digit, then the
        # D.P. Code prints alone with no amounts, then again with the 4
        # amounts and no label. Must round-trip to exactly one fact instead
        # of being dropped as "D.P. code with no label".
        rows = self._base_rows() + [
            _row(465, (178.7, "AB Ways and Means Advance to")),
            _row(478, (177.4, "Sarva Shiksha Abhiyan ")),
            _row(490, (487.4, "6202 01 201 AB 0005")),
            _row(503, (336.2, "..."), (356.7, " 97,05,00"), (426.2, "..."),
                 (471.2, "..."), (487.4, "6202 01 201 AB 0005")),
        ]
        state = HierarchyState()
        facts = process_page(52, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["detailed_head"], "AB Ways and Means Advance to Sarva Shiksha Abhiyan")
        self.assertEqual(facts[0]["major_head"], "6202")
        self.assertEqual(facts[0]["budget_estimate_py"], 970500)
        self.assertEqual(facts[0]["budget_amount"], 0)

    def test_pending_leaf_amounts_on_bare_charged_row_are_kept(self):
        # 2015-16 edition, "51 Compensation" (p.147): the label row is
        # followed by a row carrying only the D.P. Code (no amounts), then a
        # "Charged" row carrying the amounts but no code. The amounts belong
        # to the pending leaf and must not be dropped as a totals row.
        rows = self._base_rows() + [
            _row(541, (186.6, "51 Compensation ")),
            _row(551, (82.6, "சா"), (474.0, "2051 00 103 AC 5106")),
            _row(553, (243.0, "Charged"), (327.0, "..."), (370.8, "..."),
                 (414.5, " 1"), (458.3, " 1")),
        ]
        state = HierarchyState()
        facts = process_page(147, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["budget_amount"], 1)
        self.assertEqual(facts[0]["detailed_head"], "Compensation")

    def test_page_scale_change_does_not_promote_object_head(self):
        # 2015-16 prints some pages ~2.75% smaller (D.P. Code column at
        # x=474.0 instead of 487.4). An Object Head child on the shrunken
        # page ("03 Water Charges" at 191.3) then lands within a point of
        # the previous page's Detailed Head indent (191.8) and used to be
        # double-counted; comparing indents relative to the D.P. Code
        # column's x0 cancels the scale factor.
        state = HierarchyState()
        page1 = self._base_rows() + [
            _row(180, (191.8, "06 Rent, Rates and Taxes"), (336.2, "..."), (381.2, "..."),
                 (411.9, " 40,79"), (456.9, " 40,79"), (487.4, "2051 00 103 AC 0601")),
        ]
        facts1 = process_page(146, page1, state)
        self.assertEqual([f["budget_amount"] for f in facts1], [4079])

        page2 = [
            _row(217, (191.3, "03 Water Charges"), (327.0, "..."), (370.8, "..."),
                 (410.5, " 28"), (454.3, " 28"), (474.0, "2051 00 103 AC 0638")),
        ]
        facts2 = process_page(147, page2, state)
        self.assertEqual(facts2, [])

    def test_bare_charged_voted_aggregate_rows_are_kept_children_skipped(self):
        # 2019-20+ editions print a Charged/Voted-split Detailed Head as two
        # appropriation rows carrying the head's own 5-digit "...00" D.P.
        # Code; the marker's x0 (~250) means indentation cannot classify
        # them. Both aggregates must be kept, the object-head child's own
        # Charged row (non-"00" code) skipped, and the head's orphan name
        # row reattached.
        rows = self._base_rows() + [
            # normal Detailed Head establishing the block baseline
            _row(170, (191.8, "301 Salaries"), (322.0, " 1"), (381.2, " 1"),
                 (426.2, " 1"), (461.0, " 5,25"), (487.4, "2202 01 101 AC 30100")),
            _row(330, (187.7, "351 Compensation ")),
            _row(346, (249.9, "Charged"), (336.2, "..."), (381.2, " 1"), (426.2, " 1"),
                 (471.2, " 1"), (487.4, "2202 01 101 AC 35100")),
            _row(359, (249.9, "Voted"), (322.0, " 27,29"), (381.2, " 1"), (426.2, " 1"),
                 (471.2, " 1"), (487.4, "2202 01 101 AC 35100")),
            _row(380, (196.7, "02 Other Compensations  -"), (322.0, " 27,29"), (381.2, " 1"),
                 (426.2, " 1"), (471.2, " 1"), (487.4, "2202 01 101 AC 35102")),
            _row(413, (196.7, "52 Other Compensations ")),
            _row(426, (249.9, "Charged"), (336.2, "..."), (487.4, "2202 01 101 AC 35152")),
        ]
        state = HierarchyState()
        facts = process_page(30, rows, state)

        amounts = [(f["dp_code"][-8:], f["budget_amount"]) for f in facts]
        self.assertEqual(amounts, [("AC 30100", 525), ("AC 35100", 1), ("AC 35100", 1)])
        # "351 Compensation" mid-block is a Detailed Head, not a Minor Head
        self.assertEqual(state.minor_head, "090")

    def test_orphan_name_row_reattached_to_bare_appropriation_rows(self):
        # 2021-22+ editions: the Detailed Head's numeric code cell decodes as
        # Tamil-font noise, so its name row is a bare "Compensation" matching
        # no header/label pattern. The name must be reattached to the head's
        # Charged/Voted aggregate rows, keeping the two distinct for
        # duplicate detection.
        rows = self._base_rows() + [
            _row(592, (192.4, "Compensation")),
            _row(604, (260.8, "Charged"), (334.1, "..."), (381.1, "1"), (424.8, "1"),
                 (470.8, "1"), (478.3, "2202 02 108 AA 35100")),
            _row(617, (262.0, "Voted"), (333.6, "..."), (381.7, "1"), (425.3, "1"),
                 (471.2, "1"), (478.3, "2202 02 108 AA 35100")),
            _row(676, (201.5, "Other Compensations")),
            _row(693, (262.0, "Charged"), (333.8, "..."), (381.8, "1"), (425.5, "1"),
                 (471.5, "1"), (478.3, "2202 02 108 AA 35152")),
        ]
        state = HierarchyState()
        facts = process_page(107, rows, state)

        self.assertEqual(
            [(f["detailed_head"], f["budget_amount"]) for f in facts],
            [("Compensation (Charged)", 1), ("Compensation (Voted)", 1)],
        )

    def test_three_digit_row_is_minor_head_only_between_blocks(self):
        rows = self._base_rows()
        state = HierarchyState()
        process_page(15, rows, state)
        # baseline clear (no leaf block active): a 3-digit row IS a minor head
        self.assertEqual(state.minor_head, "090")

    def test_duplicate_detection_keys_on_dp_code(self):
        base = {
            "demand_no": "43", "department_code": "03", "department_name": "D",
            "major_head": "2202", "major_head_name": "M", "sub_major_head": "02",
            "sub_major_name": "", "minor_head": "793", "minor_head_name": "m",
            "scheme_type": "STATE_EXPENDITURE", "detailed_head": "Payments for",
            "accounts_amount": 0, "budget_estimate_py": 1, "revised_estimate_py": 1,
            "budget_amount": 1, "page_number": 86,
        }
        # identical rows from two different scheme groups: both are real money
        distinct = [dict(base, dp_code="2202 02 793 UA 33300"),
                    dict(base, dp_code="2202 02 793 UB 33300")]
        self.assertEqual(len(deduplicate_facts(distinct)), 2)
        # a truly repeated row (same D.P. Code) is still collapsed
        repeated = [dict(base, dp_code="2202 02 793 UA 33300"),
                    dict(base, dp_code="2202 02 793 UA 33300")]
        self.assertEqual(len(deduplicate_facts(repeated)), 1)

    def test_hierarchy_persists_across_page_breaks(self):
        state = HierarchyState()
        process_page(15, self._base_rows(), state)
        self.assertEqual(state.major_head, "2251")
        self.assertEqual(state.minor_head, "090")

        # A later page with no new headers should still know where it is.
        rows = [
            _row(100, (191.8, "01 Salaries"), (315.8, " 1"), (360.8, " 1"),
                 (405.8, " 1"), (450.8, " 1"), (487.4, "2251 00 090 AX 0008")),
        ]
        facts = process_page(16, rows, state)
        self.assertEqual(facts[0]["major_head_name"], "SECRETARIAT - SOCIAL SERVICES")
        self.assertEqual(facts[0]["minor_head_name"], "Secretariat")

    def test_dp_code_sub_major_wins_over_stale_tracked_state(self):
        # Real case (2018-19, "Directorate of Matriculation Schools"): a Sub
        # Major Head header ("02 Secondary Education") was never detected —
        # garbled text, an unmatched layout — so the tracked state stayed on
        # "01 Elementary Education" from earlier in the document. The leaf
        # row's own D.P. Code still correctly says submajor 02. The code must
        # win: the fact should report sub_major_head "02", not the stale "01",
        # and must not carry over "Elementary Education" as if it were 02's name.
        state = HierarchyState()
        process_page(15, self._base_rows(), state)
        state.sub_major_head = "01"
        state.sub_major_name = "Elementary Education"

        rows = [
            _row(100, (191.8, "01 Salaries"), (315.8, " 25,86"), (360.8, " 25,86"),
                 (405.8, " 25,86"), (450.8, " 25,86"), (487.4, "2202 02 101 AB 0102")),
        ]
        facts = process_page(170, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["sub_major_head"], "02")
        self.assertEqual(facts[0]["sub_major_name"], "")
        # The resync also applies to state, so a following row on the same
        # (still-undetected) block doesn't repeat the same stale mismatch.
        self.assertEqual(state.sub_major_head, "02")

    def test_major_head_code_and_name_in_separate_cells_is_detected(self):
        # 2021-26 templates print a Major Head's code and name as two
        # separate cells ("2202" | "GENERAL EDUCATION") rather than one
        # combined string. Before is_tamil_only stopped misreading a bare
        # numeric cell as Tamil noise, the "2202" cell was silently dropped,
        # the row no longer started with a code, MAJOR_HEADER_RE never
        # matched, and major_head_name stayed stuck on whatever major head
        # came before it for the rest of the document.
        rows = [
            _row(100, (223.6, "43 01   Secretariat")),
            _row(150, (197.4, "2202"), (221.4, "GENERAL EDUCATION")),
            _row(160, (187.7, "090 Secretariat")),
            _row(170, (194.8, "I.Non-Plan")),
            _row(180, (191.8, "01 Salaries"), (315.8, " 1"), (360.8, " 1"),
                 (405.8, " 1"), (450.8, " 1"), (487.4, "2202 00 090 AX 0008")),
        ]
        state = HierarchyState()
        facts = process_page(20, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["major_head"], "2202")
        self.assertEqual(facts[0]["major_head_name"], "GENERAL EDUCATION")

    def test_column_position_markers_do_not_reset_baseline(self):
        # The "(1)" .. "(7)" column-position headers printed above every
        # table are not real content. Once bare numeric cells stopped being
        # treated as Tamil noise, "( 3)" and friends started passing the
        # is_tamil_only filter too -- and tokenized as values, "( 3)" splits
        # into "(" and "3)", which could make this decorative row look like
        # an amount-bearing one and spuriously reset the indentation
        # baseline, promoting the next Object Head into its own Detailed
        # Head and double-counting money already in its parent's aggregate.
        rows = self._base_rows() + [
            _row(175, (120.0, "(1)"), (249.9, "(2)"), (324.8, "( 3)"), (369.8, "( 4)"),
                 (414.8, "( 5)"), (459.8, "( 6)"), (504.8, "( 7)")),
            _row(180, (191.8, "01 Salaries"), (315.8, " 2,72,75"), (360.8, " 2,77,29"),
                 (405.8, " 2,88,55"), (450.8, " 2,92,85"), (487.4, "2251 00 090 AX 0008")),
            _row(190, (196.7, "01 Pay"), (315.8, " 2,32,30"), (360.8, " 2,39,86"),
                 (405.8, " 2,46,06"), (450.8, " 2,50,43"), (487.4, "2251 00 090 AX 0106")),
        ]
        state = HierarchyState()
        facts = process_page(15, rows, state)

        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["detailed_head"], "Salaries")
        self.assertEqual(facts[0]["budget_amount"], 29285)


class TestExtractMajorHeads(unittest.TestCase):
    def test_column_split_across_two_visual_rows_keeps_column_order(self):
        # 2019-20 page 1, major head 7610: three of the four year-columns
        # print on the code row (x 359/459/509) and the second column's " 1"
        # prints on the English-name row below (x 423). Reading order would
        # rotate the columns and report 1 as the Budget Estimate; ordering
        # by x-position restores the true final column (29,50).
        rows = [
            _row(577, (23.8, "7610  Üó²Š ðEò£÷˜"), (359.5, " 29,50"),
                 (459.4, " 29,50"), (509.5, " 29,50")),
            _row(579, (200.0, "LOANS TO GOVERNMENT"), (423.8, " 1")),
            _row(589, (45.0, "èì¡èœ "), (204.9, " SERVANTS ETC. ")),
        ]
        heads = extract_major_heads(rows)

        self.assertEqual(len(heads), 1)
        self.assertEqual(heads[0]["major_head"], "7610")
        self.assertEqual(heads[0]["printed_total"], 2950)
        self.assertEqual(heads[0]["budget_estimate_py"], 1)


if __name__ == "__main__":
    unittest.main()
