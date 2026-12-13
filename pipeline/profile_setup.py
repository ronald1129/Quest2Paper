"""Pure initial metadata resolution; no model calls or run execution."""
from __future__ import annotations

from copy import deepcopy
import re


def resolve(config: dict, profile: dict, profile_sha256: str) -> dict:
    value = deepcopy(config)
    setup = value.get("profile_setup", {})
    if not isinstance(setup, dict) or setup.get("confirmed") is not True:
        raise ValueError("Confirm the initial author/affiliation/contact/funding/palette summary first")
    if profile.get("schema_version") != 1 or profile.get("storage_authorized") is not True:
        raise ValueError("An authorized schema-1 researcher profile is required")
    owner = profile["owner_id"]
    people = profile["people"]
    existing = value.get("authors", [])
    if not isinstance(existing, list):
        raise ValueError("authors must be a list")
    if existing and any(not isinstance(a, dict) for a in existing):
        raise ValueError("Each author must be an object")
    if any(str(a.get("name", "")).lower().startswith("replace with") for a in existing):
        raise ValueError("Remove the template author before using a saved profile")
    selected = setup.get("include", [])
    if not isinstance(selected, list) or any(x not in people for x in selected):
        raise ValueError("profile_setup.include must name saved person IDs")
    authors = deepcopy(existing)
    for author in authors:
        if not author.get("id"):
            matches = [key for key, person in people.items() if person["name"] == author.get("name")]
            if len(matches) == 1:
                author["id"] = matches[0]
            else:
                raise ValueError("Supply a stable id for each additional investigator")
    for person_id in [owner, *selected]:
        if not any(a["id"] == person_id for a in authors):
            authors.append({"id": person_id})
    ids = [a["id"] for a in authors]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate author identity")
    order = setup.get("author_order")
    if order is not None:
        if not isinstance(order, list) or len(order) != len(ids) or set(order) != set(ids):
            raise ValueError("author_order must list every included author exactly once")
    elif len(ids) == 1:
        order = [owner]
    else:
        first = setup.get("first_author")
        if first not in ids or first == owner:
            raise ValueError("Choose the other first author or supply an explicit complete author_order")
        order = [first, owner, *[x for x in ids if x not in (first, owner)]]
    authors = [next(a for a in authors if a["id"] == key) for key in order]
    affiliations = {}
    for author in authors:
        saved = people.get(author["id"], {})
        author.setdefault("name", saved.get("name"))
        if "email" in saved:
            author.setdefault("email", saved["email"])
        if not author.get("affiliation") and not author.get("affiliations"):
            author["affiliations"] = [profile["affiliations"][key] for key in saved.get("affiliation_ids", [])]
        affs = author.get("affiliations") or [author.get("affiliation")]
        if not isinstance(affs, list) or not affs or any(not isinstance(a, str) or not a.strip() for a in affs):
            raise ValueError("Every author needs applicable affiliations")
        author["affiliations"] = affs
        author["affiliation_numbers"] = []
        for text in affs:
            if text not in affiliations:
                affiliations[text] = len(affiliations) + 1
            author["affiliation_numbers"].append(affiliations[text])
        # Keep the legacy single-string field for existing consumers.
        author["affiliation"] = "; ".join(affs)
    corresponding = setup.get("corresponding_authors", [a["id"] for a in authors if a.get("corresponding")])
    if not isinstance(corresponding, list) or len(set(corresponding)) != len(corresponding) or any(x not in ids for x in corresponding):
        raise ValueError("Corresponding author IDs must be unique included authors")
    for author in authors:
        author["corresponding"] = author["id"] in corresponding
        if author["corresponding"] and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", str(author.get("email", ""))):
            raise ValueError("A corresponding author needs a valid email")
    value["authors"] = authors
    value["affiliations"] = [{"number": number, "text": text} for text, number in affiliations.items()]
    funding = setup.get("funding_ids")
    declarations = value.setdefault("declarations", {})
    if not isinstance(declarations, dict):
        raise ValueError("declarations must be an object")
    if funding is not None:
        if not isinstance(funding, list) or not funding or len(set(funding)) != len(funding) or any(x not in profile.get("funding", {}) for x in funding):
            raise ValueError("Select valid funding IDs, or supply a project funding statement")
        if declarations.get("funding") and not str(declarations["funding"]).lower().startswith("specify "):
            raise ValueError("Choose either explicit project funding or saved funding, not both")
        if set(funding) == set(profile["funding"]):
            declarations["funding"] = profile["funding_statement"]
        else:
            declarations["funding"] = "This work was supported in part by " + "; ".join(profile["funding"][x]["statement"] for x in funding) + "."
    value["researcher_snapshot"] = {
        "schema_version": 1, "confirmed": True, "profile_sha256": profile_sha256,
        "owner_id": owner, "selected_person_ids": ids, "funding_ids": funding,
        "note": "Draft preferences; not proof of author contributions or coauthor consent",
    }
    errors = metadata_errors(value)
    if errors:
        raise ValueError("; ".join(errors))
    return value


def metadata_errors(value: dict) -> list[str]:
    errors = []
    setup = value.get("profile_setup")
    if setup is not None and (not isinstance(setup, dict) or not value.get("researcher_snapshot")):
        errors.append("Resolve the confirmed profile setup before init")
    snapshot = value.get("researcher_snapshot")
    if snapshot is not None:
        if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1 or snapshot.get("confirmed") is not True or not re.fullmatch(r"[0-9a-f]{64}", str(snapshot.get("profile_sha256", ""))):
            errors.append("Invalid researcher snapshot")
        authors = value.get("authors", [])
        ids = [a.get("id") for a in authors if isinstance(a, dict)] if isinstance(authors, list) else []
        if not ids or None in ids or len(set(ids)) != len(ids):
            errors.append("Resolved author IDs must be nonempty and unique")
        for author in authors if isinstance(authors, list) else []:
            if not isinstance(author, dict):
                continue
            if not isinstance(author.get("name"), str) or not author["name"].strip():
                errors.append("Resolved author name missing")
            affs = author.get("affiliations")
            if not isinstance(affs, list) or not affs or any(not isinstance(a, str) or not a.strip() for a in affs):
                errors.append("Resolved author affiliations missing or invalid")
            if author.get("corresponding") and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", str(author.get("email", ""))):
                errors.append("Corresponding author email missing or invalid")
    instructions = value.get("instructions", {})
    if not isinstance(instructions, dict):
        return errors + ["instructions must be an object"]
    style = instructions.get("figure_style")
    if style is None:
        return errors
    if not isinstance(style, dict) or style.get("confirmed") is not True:
        return errors + ["Confirm the figure palette before init"]
    colors = style.get("semantic_colors", {})
    if not isinstance(colors, dict) or not colors or any(not isinstance(k, str) or not k.strip() or not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(v)) for k, v in colors.items()):
        errors.append("semantic_colors requires named roles and six-digit HEX colors")
    for key in ("background", "text_color"):
        if key in style and not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(style[key])):
            errors.append(f"figure_style.{key} must be a six-digit HEX color")
    colormaps = style.get("colormaps", {})
    if not isinstance(colormaps, dict):
        errors.append("colormaps must be an object")
    else:
        for role, cmap in colormaps.items():
            if not isinstance(cmap, dict) or cmap.get("kind") not in ("sequential", "diverging", "cyclic") or not isinstance(cmap.get("name"), str) or not cmap["name"].strip():
                errors.append(f"colormap {role} requires a name and sequential/diverging/cyclic kind")
    reference = style.get("reference")
    if reference is not None and (not isinstance(reference, dict) or not reference.get("path") or not re.fullmatch(r"[0-9a-f]{64}", str(reference.get("sha256", ""))) or not reference.get("figure_selection") or reference.get("extraction") not in ("vector", "rendered_estimate", "mixed")):
        errors.append("Palette reference needs path, SHA256, selected figures and extraction method")
    return errors
