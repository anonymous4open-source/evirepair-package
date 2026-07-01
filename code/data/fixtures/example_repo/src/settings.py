import os


DEFAULT_MODE = "basic"


def resolve_default(name):
    value = os.environ.get(name)
    if value is None:
        return None
    return value


def load_config():
    mode = resolve_default("CONFIG_MODE")
    return {"mode": mode}

