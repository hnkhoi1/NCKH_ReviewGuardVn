"""Regression tests for the package boundary and pattern result contracts."""
import pytest
from pydantic import ValidationError

from reviewguard.models.taxonomy import MainLabel, PatternRecord
from reviewguard.src_data.schema import PatternAnalysisResult, ReviewBatch, SourceLabelMapping


def test_mapping_uses_shared_taxonomy():
    mapping = SourceLabelMapping(
        review_id="r1", source_dataset="synthetic", source_label="1",
        mapping_rule="toy", mapped_main_label="suspicious",
    )
    assert mapping.mapped_main_label is MainLabel.SUSPICIOUS


def test_empty_pattern_result_is_invalid_when_found():
    with pytest.raises(ValidationError, match="requires at least one pattern"):
        PatternAnalysisResult(scope_type="product", scope_id="p1", status="pattern_found")


def test_pattern_found_accepts_canonical_records():
    record = PatternRecord(
        pattern_id="g1", pattern_type="time_burst", member_review_ids=["a", "b"],
        method="example", method_version="1",
    )
    args = dict(scope_type="product", scope_id="p1", patterns=[record])
    result = PatternAnalysisResult(status="pattern_found", **args)
    assert result.patterns == [record]
    with pytest.raises(ValidationError, match="must be empty"):
        PatternAnalysisResult(status="no_pattern", **args)


def test_batch_rejects_duplicate_review_ids():
    with pytest.raises(ValidationError, match="must be unique"):
        ReviewBatch(reviews=[{"review_id": "r1"}, {"review_id": "r1"}])
