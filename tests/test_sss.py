import unittest

from examples.check_sss import STUDY, check_branch


class CatalogTests(unittest.TestCase):
    def test_only_the_matching_study_and_panels(self):
        baseline = dict(id="ascii-school.level0.v1", cases=675)
        routing = dict(id=STUDY, level=1, size=192)
        catalog = dict(baseline=baseline, branches=[routing, dict(id="dnpa.v6")])
        panels = dict(heldout=dict(tables=192), long=dict(tables=192))
        self.assertEqual(check_branch(catalog, panels), 1)
        for branches in ([], [routing, routing], [dict(routing, level=0)]):
            with self.assertRaises(ValueError):
                check_branch(dict(catalog, branches=branches), panels)
        for key in panels:
            with self.assertRaises(ValueError):
                check_branch(catalog, {**panels, key: dict(tables=675)})
