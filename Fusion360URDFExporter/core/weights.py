"""Known part weights, set in the assembly, that replace the weight from CAD materials.

A top-level occurrence with the attribute URDF / mass_kg counts with exactly that weight,
even if (some of) its bodies are not exported as geometry:
- all its visible bodies in one link: a uniform box the size of the part;
- bodies spread over several links (e.g. a hub motor): divided over the visible bodies by volume.
"""

from .tree_walker import same_occurrence

ATTRIBUTE_GROUP = 'URDF'
ATTRIBUTE_NAME = 'mass_kg'


def _weighted_occurrences(design):
    root = getattr(design, 'rootComponent', None)
    result = []
    for occ in getattr(root, 'occurrences', None) or []:
        attributes = getattr(occ, 'attributes', None)
        attribute = attributes.itemByName(ATTRIBUTE_GROUP, ATTRIBUTE_NAME) if attributes else None
        if attribute:
            result.append((occ, float(attribute.value)))
    return result


def _top_occurrence(body):
    occ = getattr(body, '_source_occ', None) or getattr(body, 'assemblyContext', None)
    while occ is not None and getattr(occ, 'assemblyContext', None) is not None:
        occ = occ.assemblyContext
    return occ


def assign_weights(links, design):
    """Set link.known_masses and link.known_bodies. Call before bodies are filtered.

    known_masses: ('box', kg, bounding_box) or ('body', kg, body)
    known_bodies: bodies whose material weight must not be counted
    """
    weighted = _weighted_occurrences(design)
    for link in links:
        link.known_masses, link.known_bodies = [], []
    if not weighted:
        return

    names = {occ.name for occ, _ in weighted}
    found = [[] for _ in weighted]  # per weighted occurrence: (link, body)
    for link in links:
        for body in link.bodies:
            top = _top_occurrence(body)
            if top is None or top.name not in names:
                continue
            for i, (occ, _) in enumerate(weighted):
                if occ.name == top.name and same_occurrence(occ, top):
                    found[i].append((link, body))
                    link.known_bodies.append(body)
                    break

    for (occ, kg), members in zip(weighted, found):
        visible = [(link, body) for link, body in members if getattr(body, 'isVisible', True)]
        if not visible:
            continue
        if all(link is visible[0][0] for link, _ in visible):
            visible[0][0].known_masses.append(('box', kg, occ.boundingBox))
        else:
            volumes = [body.volume for _, body in visible]
            for (link, body), volume in zip(visible, volumes):
                link.known_masses.append(('body', kg * volume / sum(volumes), body))
