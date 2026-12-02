def get_identification_task(vertical_description: str, attrs_schema: dict[str, dict]) -> str:
    return (
        f"Page type: {vertical_description}.\nFind these attributes:\n"
        + "\n".join(f"- {attr}: {meta['description']}" for attr, meta in attrs_schema.items())
    )
