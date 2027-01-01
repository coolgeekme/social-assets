from .basketball import Basketball

REGISTRY = {"basketball": Basketball}


def get(name: str):
    if name not in REGISTRY:
        raise ValueError(f"Film analysis is not available for {name} yet. Supported: {', '.join(REGISTRY)}.")
    return REGISTRY[name]()
