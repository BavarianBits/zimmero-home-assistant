"""Use the schema library shipped by the installed Home Assistant version."""

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

__all__ = ["vol"]
