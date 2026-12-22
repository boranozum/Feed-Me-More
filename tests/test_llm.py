import json

import pytest

from feedmemore.llm import parse_json


@pytest.mark.parametrize(
    "text",
    [
        '{"a": [1, 2]}',
        '```json\n{"a": [1, 2]}\n```',
        'İşte sonuç:\n{"a": [1, 2]}\nBitti.',
        '{"a": [1, 2,],\n}',
    ],
)
def test_parse_json_tolerates_common_noise(text):
    assert parse_json(text) == {"a": [1, 2]}


def test_trailing_comma_fix_leaves_strings_alone():
    assert parse_json('{"a": "x,] \\",} y",}') == {"a": 'x,] ",} y'}


def test_broken_json_still_raises():
    with pytest.raises(json.JSONDecodeError):
        parse_json('{"a": [1 2]}')
