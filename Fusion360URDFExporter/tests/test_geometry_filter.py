"""Export limited to the 'URDF_Geometry' selection set (core.geometry_filter)."""

import unittest
from types import SimpleNamespace as NS

from core.geometry_filter import filter_link_bodies


def body(name, token, occ=None):
    return NS(name=name, entityToken=token, assemblyContext=occ)


class TestGeometryFilter(unittest.TestCase):
    def setUp(self):
        self.case = NS(name='case:1', fullPathName='case:1', entityToken='occ', assemblyContext=None)
        inner = NS(name='pcb:1', fullPathName='case:1+pcb:1', entityToken='inner', assemblyContext=self.case)
        self.links = [
            NS(bodies=[body('Body1', 'a'), body('Body1', 'b'), body('Chip', 'c', inner)]),
            NS(bodies=[body('Imu', 'd')]),
        ]

    def run_with(self, entities, name='URDF_Geometry'):
        design = NS(selectionSets=[NS(name=name, entities=entities)])
        result = filter_link_bodies(self.links, design)
        return result, [[b.entityToken for b in link.bodies] for link in self.links]

    def test_only_the_selected_body_stays(self):
        self.assertEqual(self.run_with([body('Body1', 'b')]), ((1, 4), [['b'], []]))

    def test_component_includes_nested_bodies(self):
        self.assertEqual(self.run_with([self.case]), ((1, 4), [['c'], []]))

    def test_without_the_set_nothing_changes(self):
        self.assertEqual(self.run_with([], name='Other'), (None, [['a', 'b', 'c'], ['d']]))

    def test_set_without_robot_bodies_is_an_error(self):
        with self.assertRaises(ValueError):
            self.run_with([])


if __name__ == '__main__':
    unittest.main()
