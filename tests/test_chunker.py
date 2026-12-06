import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from voxstream.engine import Chunker


def run(deltas):
    c, out = Chunker(), []
    for d in deltas:
        out += c.feed(d)
    return out + c.flush()


def test_first_chunk_flushes_at_clause():
    assert run(["Hello there my friend, ", "how are you today? ", "Fine."])[0] == "Hello there my friend,"


def test_decimal_not_split():
    assert run(["It costs 3.5 dollars today."]) == ["It costs 3.5 dollars today."]


def test_token_by_token_equals_whole():
    t = "Good morning everyone, welcome to the demo. This is streaming speech! Enjoy."
    assert run(list(t)) == run([t])


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)
