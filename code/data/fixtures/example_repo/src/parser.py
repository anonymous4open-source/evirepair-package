import os


def parse_mode_from_environment(raw=None):
    """Parse CONFIG_MODE defaults for command-line compatibility."""
    if raw is None:
        raw = os.environ.get("CONFIG_MODE")
    if raw is None:
        return "legacy"
    return raw.strip().lower()


def parse_config_line(line):
    key, _, value = line.partition("=")
    if key.strip() == "CONFIG_MODE":
        return parse_mode_from_environment(value)
    return value.strip()

