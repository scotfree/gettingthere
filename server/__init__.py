"""Local game backend: a turn processor over write-once JSON files, plus a dev HTTP server.

Wraps `sim/` without modifying it (mvp-implementation.md §0). Storage is one small
boundary (`LocalStore`) so an S3 backend can replace it later without touching the
turn logic.
"""
