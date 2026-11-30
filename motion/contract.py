import json
import re


class Rejected(ValueError):
    status = 400


class Conflict(Rejected):
    status = 409


def decode(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise Rejected("duplicate JSON member")
            result[key] = value
        return result

    try:
        return json.loads(
            raw,
            object_pairs_hook=pairs,
            parse_constant=lambda _: (_ for _ in ()).throw(Rejected("nonfinite JSON")),
        )
    except (ValueError, UnicodeError) as error:
        raise Rejected("invalid JSON: " + str(error)) from error


def fields(value, expected):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise Rejected("unexpected or missing fields")


def key(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", value
    ):
        raise Rejected("invalid request key")
    return value


def text(value, maximum):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > maximum
        or any(ord(x) < 32 for x in value)
    ):
        raise Rejected("invalid text")
    return value.strip()
