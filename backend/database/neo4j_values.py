def native_properties(node) -> dict:
    return {
        key: value.to_native() if hasattr(value, "to_native") else value
        for key, value in dict(node).items()
    }
