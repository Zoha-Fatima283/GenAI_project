"""Verification engine. Deterministic code decides; the model only proposes (see docs/verification.md)."""


def verify_requirement(req, ctx):                      # lazy import keeps `import securespec.verify.types` light
    from securespec.verify.engine import verify_requirement as _impl
    return _impl(req, ctx)
