"""Limit the export to the bodies in the design's 'URDF_Geometry' selection set.

If the design has a selection set with this name, only the bodies in it (or in the
components in it) are used for meshes and inertia, whether they are visible or not.
Links and joints are not affected. Without the set, all bodies are used.
"""

from config.defaults import GEOMETRY_SET_NAME
from .tree_walker import same_occurrence
from .weights import assign_weights


def find_geometry_set(design):
    """Return the entities of the selection set, or None if the design has no such set."""
    for sel_set in getattr(design, 'selectionSets', None) or []:
        if sel_set.name.strip().lower() == GEOMETRY_SET_NAME.lower():
            return list(sel_set.entities)
    return None


def _body_key(body):
    """Body name and component path: cheap to read, and nearly unique."""
    occ = getattr(body, 'assemblyContext', None)
    return getattr(body, 'name', None), getattr(occ, 'fullPathName', None)


def _matcher(entities):
    """Return a function that tells if a body is in the set.

    Reading an entityToken takes about 1 ms, so only bodies with the same name and path are compared.
    """
    occurrences, bodies_by_key = [], {}
    for entity in entities:
        if hasattr(entity, 'fullPathName'):
            occurrences.append(entity)
        else:
            bodies_by_key.setdefault(_body_key(entity), []).append(entity)

    def contains(body):
        if any(same_occurrence(entity, body) for entity in bodies_by_key.get(_body_key(body), ())):
            return True
        occ = getattr(body, 'assemblyContext', None) if occurrences else None
        while occ is not None:  # a selected component counts with everything inside it
            if any(same_occurrence(entity, occ) for entity in occurrences):
                return True
            occ = getattr(occ, 'assemblyContext', None)
        return False

    return contains


def filter_link_bodies(links, design):
    """Drop the bodies that are not in the set. Returns (kept, total), or None if there is no set."""
    assign_weights(links, design)  # needs the bodies that are dropped below
    entities = find_geometry_set(design)
    if entities is None:
        return None
    contains = _matcher(entities)
    total = sum(len(link.bodies) for link in links)
    for link in links:
        link.bodies = [b for b in link.bodies if contains(b)]
    kept = sum(len(link.bodies) for link in links)
    if kept == 0:
        raise ValueError(f"The selection set '{GEOMETRY_SET_NAME}' contains no bodies of this robot.")
    return kept, total
