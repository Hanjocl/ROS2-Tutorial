"""Scripting API (core.api) on a small mock assembly."""

import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace as NS
from unittest.mock import patch

from core import api


class JointOrigin:
    def __init__(self, name, token, occ=None):
        self.name, self.entityToken, self.assemblyContext = name, token, occ
        self.transform = None


def occurrence(name, grounded=False):
    return NS(name=name, fullPathName=name, entityToken=name, isGrounded=grounded, transform2=None,
              component=NS(name=name, jointOrigins=[]), childOccurrences=[], bRepBodies=[])


def make_design(with_joint=True):
    base, wheel = occurrence('Base:1', True), occurrence('Wheel:1')
    a, b = JointOrigin('Axle', 'a', base), JointOrigin('Axle', 'b', wheel)
    joint = NS(name='Spin', isSuppressed=False, occurrenceOne=wheel, occurrenceTwo=base,
               geometryOrOriginOne=b, geometryOrOriginTwo=a, isFlipped=False,
               jointMotion=NS(jointType='RevoluteJointType', rotationLimits=None))
    root = NS(name='My Robot v3', bRepBodies=[], occurrences=[base, wheel], jointOrigins=[],
              allJointOrigins=[a, b], allJoints=[joint] if with_joint else [], allAsBuiltJoints=[],
              asBuiltJoints=[], allRigidGroups=[], rigidGroups=[])
    design = NS(rootComponent=root, selectionSets=[])
    root.parentDesign = design
    return design


class TestApi(unittest.TestCase):
    def setUp(self):
        self.design = make_design()
        for name, value in (('_design', lambda: self.design), ('_log', lambda m: None)):
            p = patch.object(api, name, value)
            p.start()
            self.addCleanup(p.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.join(tmp.name, 'new')

    def test_get_info(self):
        info = api.get_info()
        json.dumps(info)
        self.assertEqual(info['default_robot_name'], 'my_robot_v3')
        self.assertEqual([o['path'] for o in info['top_level_occurrences']], ['Base:1', 'Wheel:1'])
        self.assertEqual(len(info['joint_origins']), 2)

    def test_check_writes_nothing(self):
        result = api.check()
        json.dumps(result)
        self.assertTrue(result['ok'])
        self.assertEqual(result['root_links'], ['base_link'])
        self.assertEqual([(j['parent'], j['child']) for j in result['joints']], [('base_link', 'wheel_link')])
        self.assertFalse(os.path.exists(self.folder))

    def test_export_writes_package(self):
        result = api.export(self.folder, robot_name='Rover 1')
        json.dumps(result)
        self.assertTrue(result['ok'])
        self.assertEqual(result['urdf'], os.path.join(self.folder, 'rover_1', 'rover_1.urdf'))
        self.assertEqual(ET.parse(result['urdf']).getroot().get('name'), 'rover_1')
        self.assertTrue(os.path.exists(result['diagnostics']))
        with self.assertRaisesRegex(ValueError, 'already exists'):
            api.export(self.folder, robot_name='Rover 1', overwrite=False)

    def test_errors_block_the_export(self):
        self.design = make_design(with_joint=False)
        result = api.export(self.folder)
        self.assertFalse(result['ok'])
        self.assertIn('NO_MOTION_JOINTS', [i['code'] for i in result['issues']])
        self.assertFalse(os.path.exists(self.folder))
        self.assertTrue(api.export(self.folder, ignore_errors=True)['exported'])

    def test_wrong_arguments(self):
        for kwargs, message in (
            ({'folder': 'relative'}, 'absolute'),
            ({'mesh_quality': 'Ultra'}, 'Medium'),
            ({'root_component': 'Nope:1'}, 'Base:1'),
            ({'base_origin': 'Axle'}, 'ambiguous'),
            ({'base_origin': 'Nope'}, 'Axle'),
            ({'base_origin': {'occurrence': 'Base:1'}}, 'base_origin must be'),
            ({'skip_invisible': 'no'}, 'skip_invisible'),
        ):
            with self.subTest(kwargs), self.assertRaisesRegex(ValueError, message):
                api.export(**{'folder': self.folder, **kwargs})
        self.assertFalse(os.path.exists(self.folder))

    def test_references_resolve(self):
        root = self.design.rootComponent
        self.assertIs(api._find_root_component(root, 'Wheel:1'), root.occurrences[1])
        origin = api._find_base_origin(root, {'joint_origin': 'Axle', 'occurrence': 'Wheel:1'})
        self.assertEqual(origin.entityToken, 'b')


if __name__ == '__main__':
    unittest.main()
