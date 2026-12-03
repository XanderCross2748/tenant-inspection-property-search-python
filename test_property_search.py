from property_search import PropertyIndex, SearchRequest
import httpx
import pytest
from fastapi import HTTPException
from openai import APIConnectionError, APIStatusError
from property_search import search


@pytest.mark.parametrize("error", [
    APIConnectionError(request=httpx.Request("POST", "https://api.infrai.cc/v1/embeddings")),
    APIStatusError("Backend failure", response=httpx.Response(
        503, request=httpx.Request("POST", "https://api.infrai.cc/v1/embeddings")), body=None),
])
def test_search_translates_embedding_sdk_errors(monkeypatch, error):
    monkeypatch.setenv("INFRAI_API_KEY", "test-key")

    def fail_embed(self, text):
        raise error

    monkeypatch.setattr(PropertyIndex, "embed", fail_embed)
    with pytest.raises(HTTPException) as caught:
        search(SearchRequest(property_id="p42", query="sink inspection"))
    assert caught.value.status_code == 502
    assert caught.value.detail == "Search backend response unavailable"
    assert caught.value.__cause__ is error


def test_search_keeps_property_boundary_and_flags_inspection():
    index = object.__new__(PropertyIndex)
    index.embed = lambda text: [0.2, 0.8]
    seen = {}

    def vector(path, payload):
        seen.update(payload)
        return {"matches": [
            {"id": "a", "score": 0.91, "metadata": {
                "property_id": "p42", "kind": "inspection_reminder", "text": "Inspect sink Friday"}},
            {"id": "b", "score": 0.88, "metadata": {
                "property_id": "p99", "kind": "tenant_document", "text": "Other lease"}},
        ]}

    index.vector = vector
    result = index.search(SearchRequest(property_id="p42", query="sink inspection"))
    assert seen["embedding"] == [0.2, 0.8]
    assert seen["filter"] == {"property_id": "p42"}
    assert [hit.id for hit in result.hits] == ["a"]
    assert result.next_action == "review_inspection"
