"""Phase 3 — data intelligence.

Read-only ingestion, profiling, quality assessment and cleaning proposal of
CSV/XLSX files. Original files are preserved byte-for-byte and never mutated;
transformations are proposed deterministically, applied only on explicit
action, recorded in an append-only log, and never silently modify the source.
"""

from app.services.data_intelligence.analyze import build_profile, build_proposal, build_quality
from app.services.data_intelligence.clean import apply_proposal
from app.services.data_intelligence.ingest import IngestError, parse_upload, sanitize_upload_filename

__all__ = [
    "IngestError",
    "apply_proposal",
    "build_profile",
    "build_proposal",
    "build_quality",
    "parse_upload",
    "sanitize_upload_filename",
]
