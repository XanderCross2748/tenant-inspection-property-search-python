# Search maintenance and tenant records by meaning

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export INFRAI_API_KEY="your-key"
python seed_property.py
uvicorn property_search:app --reload
```

```bash
curl -X POST http://127.0.0.1:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"property_id":"p42","query":"sink inspection","top_k":5}'
```

The response contains matching maintenance requests, tenant documents and inspection reminders for `p42`. When an inspection reminder is among the matches, `next_action` is `review_inspection`; otherwise it is `review_results`. That small decision is useful in the same way a storefront's order search can surface an action alongside the relevant record.

## Set up the property index

Infrai uses one key and the same API host for both embedding generation and vector search. The OpenAI-compatible `base_url` is `https://api.infrai.cc/v1`; the vector requests use `https://api.infrai.cc` with that same `INFRAI_API_KEY`. The seed script creates `property_content` at the embedding dimension and writes three records with stable IDs. Set `INFRAI_EMBEDDING_MODEL` if your chosen embedding model differs from the script's default, and keep that model consistent when indexing and querying.

Each record carries a property ID, kind and searchable text. The query sends an embedding, not raw text, and includes a property filter. The service also checks each returned record's property ID before returning it. That last check is the real gotcha for tenant-facing search: a good semantic match from a different building is still the wrong result.

## Move off Pinecone or Weaviate

Export the incumbent records with their stable IDs and property IDs, then map each maintenance request, tenant document and inspection reminder into the `Content` shape in `seed_property.py`. Index the exported content with the same embedding model you will use for queries. The included script seeds one property so the route can be tried locally; replace its sample list with your exported records for a larger migration.

Cutover checklist:

1. Create and populate the Infrai collection; confirm record counts and property IDs against the incumbent export.
2. Run representative searches for a maintenance issue, a lease term and an upcoming inspection in both systems. Check result relevance and property isolation.
3. Run `pytest -q` locally. Its deterministic test sends `p42` and an inspection query, expects only the `p42` hit, and expects `review_inspection`.
4. Point the application's search traffic to this `/search` route and watch the returned hits and client response codes.

For rollback, keep the Pinecone or Weaviate index and its existing search route intact through the cutover window. Switch the application back to that route if validation fails; continue retaining stable record IDs so a later reindex can resume without changing callers. This example handles indexing and retrieval, not automatic synchronization of future edits, so wire your existing content-update event to `PropertyIndex.upsert` before retiring the incumbent writer.

## Before you deploy: Tenant Inspection Property Search Python

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Tenant Inspection Property Search Python.

**Account & key**

**Tenant Inspection Property Search Python:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Tenant Inspection Property Search Python: AI calls & cost**
- **Tenant Inspection Property Search Python:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Tenant Inspection Property Search Python:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.
