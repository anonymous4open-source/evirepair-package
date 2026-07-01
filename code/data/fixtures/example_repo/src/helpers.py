def normalize_key(key):
    return key.strip().upper().replace("-", "_")


def build_legacy_environment_snapshot(values):
    rows = []
    for key, value in values.items():
        normalized = normalize_key(key)
        rows.append((normalized, value))
    return rows


def verbose_default_matrix():
    matrix = []
    defaults = [
        "CONFIG_MODE",
        "CONFIG_PATH",
        "CONFIG_TIMEOUT",
        "CONFIG_RETRY",
        "CONFIG_PROFILE",
        "CONFIG_BACKEND",
        "CONFIG_REGION",
        "CONFIG_LOGGING",
        "CONFIG_FORMAT",
        "CONFIG_CACHE",
    ]
    for name in defaults:
        matrix.append(
            {
                "name": name,
                "default": "legacy",
                "source": "environment",
                "notes": (
                    "This helper describes historical default handling for "
                    "configuration variables and is intentionally verbose."
                ),
            }
        )
    return matrix


def render_snapshot(values):
    lines = []
    for key, value in build_legacy_environment_snapshot(values):
        lines.append(f"{key}={value}")
    for item in verbose_default_matrix():
        lines.append(f"{item['name']}={item['default']}")
    return "\n".join(lines)

