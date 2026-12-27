"""Occurrences that share a fullPathName (linked designs whose root components share a name)."""

import unittest

from core.kinematic_builder import KinematicTreeBuilder
from core.rigid_resolver import RigidGroupResolver
from core.tree_walker import AssemblyTreeWalker, node_path


class Body:
    def __init__(self, name):
        self.name = name


class Occ:
    def __init__(self, path, token, children=(), grounded=False):
        self.fullPathName = path
        self.name = path.split('+')[-1]
        self.entityToken = token
        self.component = None
        self.isGrounded = grounded
        self.childOccurrences = list(children)
        self.bRepBodies = [Body(token)]


class Root:
    bRepBodies = ()
    name = 'robot'

    def __init__(self, occs):
        self.occurrences = occs


def case(token, grounded=False):
    return Occ('gasket:1', token, [Occ('gasket:1+Base:1', token + '_base')], grounded)


class TestSameNames(unittest.TestCase):
    def setUp(self):
        self.occs = [case('a'), case('b'), case('c')]
        self.root = Root(self.occs)
        self.walker = AssemblyTreeWalker(self.root)
        self.walker.walk()

    def test_every_occurrence_gets_its_own_node(self):
        nodes = self.walker.all_nodes
        self.assertEqual(len(nodes), 7)
        self.assertEqual([n.full_path for n in nodes.values()], list(nodes))

    def test_node_path_finds_the_right_one(self):
        # A fresh proxy object with the same token must resolve to the same node
        for i, tok in enumerate('abc'):
            key = node_path(case(tok), self.walker.all_nodes)
            self.assertIs(self.walker.all_nodes[key].occurrence, self.occs[i])

    def test_selected_base_is_the_right_one(self):
        w = AssemblyTreeWalker(self.root, selected_base_occ=self.occs[1])
        w.walk()
        self.assertIs(w.base_node.occurrence, self.occs[1])

    def test_no_body_is_lost(self):
        nodes, base = self.walker.all_nodes, self.walker.base_node
        RigidGroupResolver(self.root, nodes, base_node=base).resolve()
        builder = KinematicTreeBuilder(nodes, [], base_node=base)
        builder.build()
        got = sorted(b.name for link in builder.links for b in link.bodies)
        self.assertEqual(got, ['a', 'a_base', 'b', 'b_base', 'c', 'c_base'])


if __name__ == '__main__':
    unittest.main()
