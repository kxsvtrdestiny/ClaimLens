from collections import defaultdict


def location(item):
    locator = item.locator_json
    if "bbox" in locator:
        return ("pdf", locator["page"], locator["paragraph"], locator.get("image"))
    if "line" in locator:
        return ("txt", locator["line"])
    if "column_index" in locator:
        return ("csv", locator["row"], locator["column_index"])
    return ("docx", canonical(locator))


def canonical(value):
    return tuple(
        (key, canonical(item) if isinstance(item, dict) else item)
        for key, item in sorted(value.items())
    )


def compare_evidence(before, after):
    old = {item.id: item for item in before}
    new = {item.id: item for item in after}
    changes = []

    def pair(key, kind):
        by_old, by_new = defaultdict(list), defaultdict(list)
        for items, groups in ((old, by_old), (new, by_new)):
            for item in items.values():
                groups[key(item)].append(item.id)
        for value, ids in by_old.items():
            matches = by_new.get(value, [])
            if len(ids) == len(matches) == 1:
                old_id, new_id = ids[0], matches[0]
                changes.append((kind, old_id, new_id))
                del old[old_id]
                del new[new_id]

    def identity(item):
        return (item.evidence_type, item.locator_json.get("column"), item.content_hash)

    pair(lambda item: (location(item), identity(item)), "unchanged")
    pair(identity, "unchanged")
    pair(location, "modified")
    changes.extend(("deleted", item, None) for item in old)
    changes.extend(("added", None, item) for item in new)
    return changes
