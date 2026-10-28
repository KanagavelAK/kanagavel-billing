def name_key(name: str) -> str:
    """Normalized form of a name for duplicate checks ("ABC  Traders " == "abc traders")."""
    return " ".join(name.split()).casefold()
