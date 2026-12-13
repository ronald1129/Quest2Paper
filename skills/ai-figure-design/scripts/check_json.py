"""Validate bundled contracts using their supported JSON Schema keyword subset."""
import argparse
import json
import re
from pathlib import Path

def validate(value, schema, location="$", errors=None):
    errors = [] if errors is None else errors
    if "oneOf" in schema:
        matches = sum(not validate(value, option) for option in schema["oneOf"])
        if matches != 1:
            errors.append(f"{location}: expected exactly one alternative")
    types = {"object": lambda x: isinstance(x, dict), "array": lambda x: isinstance(x, list),
             "string": lambda x: isinstance(x, str), "boolean": lambda x: isinstance(x, bool),
             "number": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool),
             "integer": lambda x: isinstance(x, int) and not isinstance(x, bool), "null": lambda x: x is None}
    expected = schema.get("type")
    expected = [expected] if isinstance(expected, str) else expected
    if expected and not any(types[t](value) for t in expected):
        errors.append(f"{location}: invalid type")
        return errors
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{location}: invalid enum")
    if "const" in schema and value != schema["const"]:
        errors.append(f"{location}: invalid constant")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{location}.{key}: required")
        for key, subschema in schema.get("properties", {}).items():
            if key in value:
                validate(value[key], subschema, f"{location}.{key}", errors)
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{location}: too few items")
        for index, item in enumerate(value):
            validate(item, schema.get("items", {}), f"{location}[{index}]", errors)
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{location}: too short")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{location}: pattern mismatch")
    if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
        errors.append(f"{location}: below exclusive minimum")
    return errors

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", required=True, choices=["scientific-packet", "reference-manifest", "design-brief", "generation-record", "review-report"])
    parser.add_argument("--file", required=True)
    args = parser.parse_args()
    try:
        schema = json.loads((Path(__file__).resolve().parents[1] / "schemas" / (args.schema + ".schema.json")).read_text())
        errors = validate(json.loads(Path(args.file).read_text(encoding="utf-8")), schema)
        print(json.dumps({"valid": not errors, "errors": errors}, indent=2))
        return int(bool(errors))
    except (OSError, ValueError) as error:
        print(json.dumps({"valid": False, "error": str(error)}))
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
