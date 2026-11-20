"""Fixed capability taxonomy (Section 4.3). The LLM may only output tags from this list."""
CAPABILITIES = [
    "authentication", "session_token_handling", "password_handling",
    "object_access_by_id", "role_permission_checks",
    "file_upload", "file_download_paths",
    "database_query_construction", "outbound_http_requests",
    "state_transitions_payments", "secrets_configuration", "input_validation",
    "output_encoding", "command_execution", "deserialization",
    "cryptography", "error_handling_logging", "rate_limiting_abuse",
    "cors_headers_config", "api_exposure_mass_assignment",
]

VERIFIABILITY = ["code", "configuration", "process"]

def validate_tags(tags):
    """Deterministic gate: reject any tag outside the taxonomy."""
    bad = [t for t in tags if t not in CAPABILITIES]
    return [t for t in tags if t in CAPABILITIES], bad
