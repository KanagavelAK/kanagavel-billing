"""HSN and SAC codes are always 4 digits; a bill line may also leave the code empty."""

import re

MESSAGE = "The HSN/SAC code must be 4 digits, or left empty"


def is_valid_code(code: str) -> bool:
    return not code or bool(re.fullmatch(r"[0-9]{4}", code))


def check_code(code: str) -> str:
    if not is_valid_code(code):
        raise ValueError(MESSAGE)
    return code
