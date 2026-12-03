import os
import time
from typing import Any, Literal

import requests
from fastapi import FastAPI, HTTPException
from openai import OpenAI, OpenAIError
from pydantic import BaseModel, Field


BASE_URL = "https://api.infrai.cc"
COLLECTION = "property_content"
EMBEDDING_MODEL = os.environ.get("INFRAI_EMBEDDING_MODEL", "text-embedding-3-small")


class InfraiError(Exception):
    def __init__(self, code: str, detail: Any, status: int):
        self.code, self.detail, self.status = code, detail, status
        super().__init__(code)


class Content(BaseModel):
    id: str
    property_id: str
    kind: Literal["maintenance_request", "tenant_document", "inspection_reminder"]
    text: str


class SearchRequest(BaseModel):
    property_id: str
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


class SearchHit(BaseModel):
    id: str
    kind: str
    text: str
    score: float


class SearchResponse(BaseModel):
    hits: list[SearchHit]
    next_action: str


class PropertyIndex:
    def __init__(self, key: str):
        self.key = key
        self.embeddings = OpenAI(api_key=key, base_url="https://api.infrai.cc/v1")
        self.session = requests.Session()

    def embed(self, text: str) -> list[float]:
        return self.embeddings.embeddings.create(model=EMBEDDING_MODEL, input=text).data[0].embedding

    def vector(self, path: str, payload: dict[str, Any], operation_id: str | None = None) -> Any:
        headers = {"Authorization": f"Bearer {self.key}"}
        if operation_id:
            headers["Idempotency-Key"] = operation_id
        for attempt in range(4):
            try:
                response = self.session.request(
                    method="POST", url=f"{BASE_URL}{path}", json=payload,
                    headers=headers, timeout=20,
                )
            except requests.RequestException:
                if operation_id and attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise
            try:
                envelope = response.json()
            except ValueError:
                response.raise_for_status()
                raise ValueError("Expected a JSON response")
            if not envelope.get("ok"):
                if response.status_code == 429 and attempt < 3:
                    delay = response.headers.get("Retry-After")
                    time.sleep(float(delay) if delay and delay.isdigit() else 2 ** attempt)
                    continue
                error = envelope.get("error") or {}
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, response.status_code)
            response.raise_for_status()
            return envelope["data"]
        raise RuntimeError("Retry budget exhausted")

    def create_collection(self, dimension: int) -> None:
        self.vector("/v1/vector/collection/create", {
            "collection": COLLECTION, "dimension": dimension, "metric": "cosine",
        }, operation_id=f"collection:{COLLECTION}:{dimension}")

    def upsert(self, content: Content) -> None:
        self.vector("/v1/vector/upsert", {
            "collection": COLLECTION,
            "vectors": [{
                "id": content.id, "embedding": self.embed(content.text),
                "metadata": content.model_dump(exclude={"id"}),
            }],
        }, operation_id=f"content:{content.id}")

    def search(self, request: SearchRequest) -> SearchResponse:
        data = self.vector("/v1/vector/query", {
            "collection": COLLECTION, "embedding": self.embed(request.query),
            "top_k": request.top_k,
            "filter": {"property_id": request.property_id}, "include_metadata": True,
        })
        matches = data["matches"]
        hits = [SearchHit(id=item["id"], score=item["score"],
                          kind=item["metadata"]["kind"], text=item["metadata"]["text"])
                for item in matches if item["metadata"]["property_id"] == request.property_id]
        action = "review_inspection" if any(hit.kind == "inspection_reminder" for hit in hits) else "review_results"
        return SearchResponse(hits=hits, next_action=action)


app = FastAPI(title="Property content search")


@app.post("/search", response_model=SearchResponse)
def search(request: SearchRequest) -> SearchResponse:
    key = os.environ.get("INFRAI_API_KEY")
    if not key:
        raise HTTPException(status_code=503, detail="Set INFRAI_API_KEY")
    try:
        return PropertyIndex(key).search(request)
    except InfraiError as exc:
        raise HTTPException(status_code=exc.status if 400 <= exc.status < 500 else 502,
                            detail={"code": exc.code, "error": exc.detail}) from exc
    except (OpenAIError, requests.RequestException, ValueError, KeyError) as exc:
        raise HTTPException(status_code=502, detail="Search backend response unavailable") from exc
