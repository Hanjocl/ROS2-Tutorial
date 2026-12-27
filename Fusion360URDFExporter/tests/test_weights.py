"""Known part weights from the URDF/mass_kg attribute (core.weights)."""

import unittest
from types import SimpleNamespace as NS

from core.geometry_filter import filter_link_bodies
from core.inertial_calc import InertialCalculator


class Attributes:
    def __init__(self, value):
        self.value = value

    def itemByName(self, group, name):
        return NS(value=self.value) if self.value and (group, name) == ('URDF', 'mass_kg') else None


def occurrence(name, token, kg=None, size=(10, 20, 30), at=(0, 0, 0)):
    box = NS(minPoint=NS(x=at[0] - size[0] / 2, y=at[1] - size[1] / 2, z=at[2] - size[2] / 2),
             maxPoint=NS(x=at[0] + size[0] / 2, y=at[1] + size[1] / 2, z=at[2] + size[2] / 2))
    return NS(name=name, entityToken=token, assemblyContext=None, attributes=Attributes(kg), boundingBox=box,
              transform=None)


def body(name, occ, volume=1.0, mass=1.0, visible=True):
    return NS(name=name, entityToken=occ.entityToken + name, assemblyContext=occ, volume=volume, mass=mass,
              isVisible=visible)


class TestWeights(unittest.TestCase):
    def compute(self, links, occs, selection):
        design = NS(rootComponent=NS(occurrences=occs), selectionSets=[NS(name='URDF_Geometry', entities=selection)])
        filter_link_bodies(links, design)
        for link in links:
            InertialCalculator().compute_link_inertial(link)

    def test_weight_counts_without_exported_geometry(self):
        frame, battery = occurrence('Frame:1', 'f'), occurrence('Case:1', 'b', '8.5', at=(100, 0, 0))
        plate = body('Plate', frame, mass=1.5)
        link = NS(bodies=[plate, body('Shell', battery, mass=99)])
        self.compute([link], [frame, battery], [plate])
        self.assertAlmostEqual(link.mass, 10.0)
        self.assertAlmostEqual(link.com[0], 0.85)  # 8.5 kg at 1 m, 1.5 kg at 0

    def test_box_inertia(self):
        occ = occurrence('Case:1', 'b', '12')
        shell = body('Shell', occ)
        link = NS(bodies=[shell])
        self.compute([link], [occ], [shell])
        self.assertAlmostEqual(link.mass, 12.0)
        self.assertAlmostEqual(link.inertia['ixx'], 0.2 ** 2 + 0.3 ** 2)
        self.assertAlmostEqual(link.inertia['izz'], 0.1 ** 2 + 0.2 ** 2)

    def test_split_over_links_by_visible_volume(self):
        motor = occurrence('Motor:1', 'm', '2')
        rotor, stator = body('Rotor', motor, volume=3), body('Stator', motor, volume=1)
        old_tire = body('Old', motor, volume=50, visible=False)
        wheel, base = NS(bodies=[rotor, old_tire]), NS(bodies=[stator])
        self.compute([wheel, base], [motor], [rotor])
        self.assertAlmostEqual(wheel.mass, 1.5)
        self.assertAlmostEqual(base.mass, 0.5)

    def test_same_named_parts_keep_their_own_weight(self):
        a, b = occurrence('Case:1', 'a', '1'), occurrence('Case:1', 'b', '3')
        ba, bb = body('S', a), body('S', b)
        links = [NS(bodies=[ba]), NS(bodies=[bb])]
        self.compute(links, [a, b], [ba, bb])
        self.assertEqual([round(link.mass, 6) for link in links], [1, 3])


if __name__ == '__main__':
    unittest.main()
