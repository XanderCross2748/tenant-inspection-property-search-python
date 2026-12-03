import os

from property_search import Content, PropertyIndex


SAMPLE = [
    Content(id="p42-maint-17", property_id="p42", kind="maintenance_request",
            text="Unit 3B: kitchen sink drips after the tap is closed."),
    Content(id="p42-doc-08", property_id="p42", kind="tenant_document",
            text="Unit 3B lease: report plumbing repairs through the resident portal."),
    Content(id="p42-inspect-04", property_id="p42", kind="inspection_reminder",
            text="Unit 3B plumbing inspection due Friday; confirm access with tenant."),
]


def main() -> None:
    index = PropertyIndex(os.environ["INFRAI_API_KEY"])
    index.create_collection(len(index.embed(SAMPLE[0].text)))
    for content in SAMPLE:
        index.upsert(content)
    print(f"Indexed {len(SAMPLE)} property records in property_content")


if __name__ == "__main__":
    main()
