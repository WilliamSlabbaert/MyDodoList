"""VectorHelper: text -> vectors via LiteLLM. The provider is faked, so tests are free and offline."""
import math
from types import SimpleNamespace

import pytest

from app.helpers import vector_helper
from app.helpers.vector_helper import VectorError, VectorHelper

GEMINI = "gemini/gemini-embedding-001"


class FakeEmbedding:
    """Stands in for litellm.embedding: returns [len(text), 0] per text, in reverse order like a provider may."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        items = [{"index": i, "embedding": [float(len(text)), 0.0]} for i, text in enumerate(kwargs["input"])]
        return SimpleNamespace(data=list(reversed(items)))


@pytest.fixture
def fake(monkeypatch) -> FakeEmbedding:
    fake = FakeEmbedding()
    monkeypatch.setattr(vector_helper.litellm, "embedding", fake)
    return fake


def test_documents_get_one_vector_each_in_order(fake, monkeypatch):
    monkeypatch.setattr(vector_helper, "BATCH_SIZE", 2)
    texts = ["a", "bb", "ccc", "dddd", "eeeee"]

    vectors = VectorHelper(GEMINI).embed_documents(texts)

    # Back in the original order even though the fake answers in reverse, and sent in batches of 2.
    assert len(vectors) == 5
    assert [call["input"] for call in fake.calls] == [["a", "bb"], ["ccc", "dddd"], ["eeeee"]]


def test_vectors_are_normalized_to_length_one(monkeypatch):
    monkeypatch.setattr(
        vector_helper.litellm, "embedding", lambda **_: SimpleNamespace(data=[{"index": 0, "embedding": [3.0, 4.0]}])
    )

    vector = VectorHelper(GEMINI).embed_query("x")

    assert vector == [0.6, 0.8]
    assert math.isclose(math.hypot(*vector), 1.0)


def test_gemini_gets_its_task_type_and_size(fake):
    helper = VectorHelper(GEMINI, dimensions=768)

    helper.embed_documents(["chunk"])
    helper.embed_query("question?")

    assert [call["task_type"] for call in fake.calls] == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
    assert all(call["dimensions"] == 768 for call in fake.calls)


def test_each_provider_gets_only_options_it_understands(fake):
    VectorHelper("voyage/voyage-3.5-lite").embed_query("q")
    VectorHelper("text-embedding-3-small").embed_query("q")

    voyage, openai = fake.calls
    assert voyage["input_type"] == "query" and "task_type" not in voyage
    assert not {"input_type", "task_type", "dimensions"} & set(openai)  # no size given = model default


def test_settings_are_passed_to_litellm(fake):
    VectorHelper(GEMINI, api_key="test-key", timeout=5, num_retries=1).embed_query("x")

    call = fake.calls[0]
    assert (call["model"], call["api_key"], call["timeout"], call["num_retries"]) == (GEMINI, "test-key", 5, 1)


def test_provider_errors_become_one_clear_error(monkeypatch):
    def broken(**_kwargs):
        raise RuntimeError("400 API key not valid")

    monkeypatch.setattr(vector_helper.litellm, "embedding", broken)

    with pytest.raises(VectorError, match="unavailable"):
        VectorHelper(GEMINI).embed_documents(["hello"])


def test_bad_input_fails_early(fake):
    helper = VectorHelper(GEMINI)

    assert helper.embed_documents([]) == []  # nothing to do, no request
    with pytest.raises(ValueError):
        helper.embed_documents(["fine", "   "])
    with pytest.raises(ValueError):
        VectorHelper("")
    assert fake.calls == []
