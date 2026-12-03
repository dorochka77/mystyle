"""Persistence-ignorant records. Adapters may implement them, domain code never imports adapters."""


class Entity:
    def __init__(self, **values: object) -> None:
        unknown = set(values) - self.__annotations__.keys()
        if unknown:
            raise TypeError(f"Unknown entity attributes: {sorted(unknown)}")
        self.__dict__.update(values)
