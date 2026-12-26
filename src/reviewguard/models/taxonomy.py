"""Canonical labels, score routes and annotation models for ReviewGuard VN taxonomy v2.0."""

from enum import Enum
import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator


class MainLabel(str, Enum):
    TRUSTWORTHY = "trustworthy"
    SUSPICIOUS = "suspicious"
    UNCERTAIN = "uncertain"


class SuspiciousSubtype(str, Enum):
    DECEPTIVE_FAKE = "deceptive_fake"
    SPAM_ADVERTISING = "spam_advertising"
    OFF_TOPIC = "off_topic"
    MISLEADING_MANIPULATIVE = "misleading_manipulative"
    MEDIA_PRODUCT_MISMATCH = "media_product_mismatch"
    AI_GENERATED = "ai_generated"
    POOR_CONTENT = "poor_content"


class ImageComparisonStatus(str, Enum):
    NOT_CHECKED = "not_checked"
    NO_REVIEW_IMAGE = "no_review_image"
    NO_SELLER_REFERENCE = "no_seller_reference"
    COMPATIBLE = "compatible"
    MISMATCH_CANDIDATE = "mismatch_candidate"
    UNCERTAIN = "uncertain"
    PROCESSING_ERROR = "processing_error"


class PatternType(str, Enum):
    NEAR_DUPLICATE_CLUSTER = "near_duplicate_cluster"
    TIME_BURST = "time_burst"
    COORDINATED_GROUP = "coordinated_group"


class PatternAnalysisStatus(str, Enum):
    NOT_ANALYZED = "not_analyzed"
    NO_PATTERN = "no_pattern"
    PATTERN_FOUND = "pattern_found"
    INSUFFICIENT_DATA = "insufficient_data"


class ThresholdSelectionMethod(str, Enum):
    COHEN_KAPPA_MAX = "cohen_kappa_max"


class ThresholdTarget(str, Enum):
    TEXT_TRUST = "text_trustworthy"
    IMAGE_MATCH = "image_compatible"


class ReviewScoreRoute(str, Enum):
    TRUSTWORTHY_CANDIDATE = "trustworthy_candidate"
    MEDIA_PRODUCT_MISMATCH_CANDIDATE = "media_product_mismatch_candidate"
    UNCERTAIN_PENDING_ADMIN = "uncertain_pending_admin"


class AdminReviewStatus(str, Enum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending_admin"
    DECIDED = "decided"


class TaxonomyModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("sub_labels", mode="before", check_fields=False)
    @classmethod
    def parse_csv_sub_labels(cls, value):
        """CSV cells use semicolons; JSON/API callers may still pass lists."""
        if value is None:
            return []
        if isinstance(value, str):
            return [item.strip().casefold() for item in value.split(";") if item.strip()]
        return value


class ScoreThresholdCalibration(TaxonomyModel):
    """Threshold provenance; threshold values must come from labeled validation data."""
    threshold_version: str = Field(min_length=1)
    validation_partition_id: str = Field(min_length=1)
    selection_method: ThresholdSelectionMethod = ThresholdSelectionMethod.COHEN_KAPPA_MAX
    text_trust_threshold: float = Field(ge=0.0, le=1.0)
    text_validation_kappa: float = Field(ge=-1.0, le=1.0)
    text_validation_samples: int = Field(ge=2)
    image_match_threshold: float = Field(ge=0.0, le=1.0)
    image_validation_kappa: float = Field(ge=-1.0, le=1.0)
    image_validation_samples: int = Field(ge=2)


class ThresholdSelectionResult(TaxonomyModel):
    """One score cutoff selected against adjudicated validation labels."""
    target: ThresholdTarget
    threshold: float = Field(ge=0.0, le=1.0)
    cohen_kappa: float = Field(ge=-1.0, le=1.0)
    validation_partition_id: str = Field(min_length=1)
    validation_sample_count: int = Field(ge=2)
    candidate_threshold_count: int = Field(ge=1)
    threshold_version: str = Field(min_length=1)


def select_threshold_by_cohen_kappa(
    scores: list[float],
    reference_labels: list[bool],
    *,
    target: ThresholdTarget,
    validation_partition_id: str,
    threshold_version: str,
) -> ThresholdSelectionResult:
    """Choose a high-score-positive cutoff maximizing kappa on labeled validation data.

    `reference_labels=True` means trustworthy for text or compatible for images.
    Never pass training or held-out test predictions to this threshold selector.
    Ties use the highest cutoff to keep positive routing conservative.
    """
    if len(scores) != len(reference_labels) or len(scores) < 2:
        raise ValueError("scores and reference_labels must have the same length (at least 2).")
    if not validation_partition_id.strip() or not threshold_version.strip():
        raise ValueError("validation_partition_id and threshold_version are required.")

    normalized_scores = [float(score) for score in scores]
    if any(not math.isfinite(score) or score < 0.0 or score > 1.0 for score in normalized_scores):
        raise ValueError("All scores must be finite and within [0, 1].")
    if any(type(label) is not bool for label in reference_labels):
        raise ValueError("reference_labels must contain bool values; encode the positive class as True.")
    labels = [bool(label) for label in reference_labels]
    if len(set(labels)) < 2:
        raise ValueError("Validation references must contain both positive and negative labels.")

    from sklearn.metrics import cohen_kappa_score

    unique_scores = sorted(set(normalized_scores))
    candidates = {0.0, 1.0, *unique_scores}
    candidates.update((left + right) / 2 for left, right in zip(unique_scores, unique_scores[1:]))
    if unique_scores[-1] < 1.0:
        candidates.add((unique_scores[-1] + 1.0) / 2)

    evaluated: list[tuple[float, float]] = []
    for threshold in sorted(candidates):
        predicted = [score >= threshold for score in normalized_scores]
        kappa = float(cohen_kappa_score(labels, predicted, labels=[False, True]))
        if math.isfinite(kappa):
            evaluated.append((kappa, threshold))
    if not evaluated:
        raise ValueError("Cohen's kappa was undefined for all candidate thresholds.")

    best_kappa = max(value for value, _ in evaluated)
    best_threshold = max(threshold for value, threshold in evaluated if math.isclose(value, best_kappa))
    return ThresholdSelectionResult(
        target=target,
        threshold=best_threshold,
        cohen_kappa=best_kappa,
        validation_partition_id=validation_partition_id,
        validation_sample_count=len(scores),
        candidate_threshold_count=len(candidates),
        threshold_version=threshold_version,
    )


class ReviewScoreAssessment(TaxonomyModel):
    """Machine routing suggestion. It is not a human-confirmed review label."""
    review_id: str = Field(min_length=1)
    text_trust_score: float | None = Field(default=None, ge=0.0, le=1.0)
    image_match_score: float | None = Field(default=None, ge=0.0, le=1.0)
    calibration: ScoreThresholdCalibration
    route: ReviewScoreRoute | None = None

    @model_validator(mode="after")
    def route_from_scores(self) -> "ReviewScoreAssessment":
        # Missing modality or either low score is insufficient for a final label.
        if self.text_trust_score is None or self.image_match_score is None:
            expected = ReviewScoreRoute.UNCERTAIN_PENDING_ADMIN
        elif self.text_trust_score >= self.calibration.text_trust_threshold:
            if self.image_match_score < self.calibration.image_match_threshold:
                expected = ReviewScoreRoute.MEDIA_PRODUCT_MISMATCH_CANDIDATE
            else:
                expected = ReviewScoreRoute.TRUSTWORTHY_CANDIDATE
        else:
            expected = ReviewScoreRoute.UNCERTAIN_PENDING_ADMIN

        if self.route is not None and self.route != expected:
            raise ValueError(f"route must match the score rule: {expected.value}")
        self.route = expected
        return self


class ReviewAnnotation(TaxonomyModel):
    annotation_id: str = Field(min_length=1)
    review_id: str = Field(min_length=1)
    main_label: MainLabel
    sub_labels: list[SuspiciousSubtype] = Field(default_factory=list)
    admin_review_status: AdminReviewStatus | None = None
    image_status: ImageComparisonStatus = ImageComparisonStatus.NOT_CHECKED
    annotator_id: str = Field(min_length=1)
    guideline_version: str = Field(min_length=1, default="v2.0")
    annotator_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    notes: str | None = None

    @model_validator(mode="after")
    def validate_label_consistency(self) -> "ReviewAnnotation":
        if self.main_label == MainLabel.SUSPICIOUS and not self.sub_labels:
            raise ValueError("suspicious annotations require at least one subtype")
        if self.main_label != MainLabel.SUSPICIOUS and self.sub_labels:
            raise ValueError("sub_labels are only valid when main_label is suspicious")
        if len(self.sub_labels) != len(set(self.sub_labels)):
            raise ValueError("sub_labels must not contain duplicates")
        expected_admin_status = (
            AdminReviewStatus.PENDING
            if self.main_label == MainLabel.UNCERTAIN
            else AdminReviewStatus.NOT_REQUIRED
        )
        if self.admin_review_status is None:
            self.admin_review_status = expected_admin_status
        elif self.main_label == MainLabel.UNCERTAIN and self.admin_review_status != AdminReviewStatus.PENDING:
            raise ValueError("uncertain annotations must remain pending until an AdjudicatedLabel is recorded")
        elif self.main_label != MainLabel.UNCERTAIN and self.admin_review_status != AdminReviewStatus.NOT_REQUIRED:
            raise ValueError("non-uncertain annotations must have admin_review_status=not_required")
        return self


class AdjudicatedLabel(TaxonomyModel):
    review_id: str = Field(min_length=1)
    main_label: MainLabel
    sub_labels: list[SuspiciousSubtype] = Field(default_factory=list)
    adjudicator_id: str = Field(min_length=1)
    guideline_version: str = Field(min_length=1, default="v2.0")
    notes: str | None = None

    @model_validator(mode="after")
    def validate_label_consistency(self) -> "AdjudicatedLabel":
        if self.main_label == MainLabel.SUSPICIOUS and not self.sub_labels:
            raise ValueError("suspicious adjudications require at least one subtype")
        if self.main_label != MainLabel.SUSPICIOUS and self.sub_labels:
            raise ValueError("sub_labels are only valid when main_label is suspicious")
        if len(self.sub_labels) != len(set(self.sub_labels)):
            raise ValueError("sub_labels must not contain duplicates")
        return self


class PatternRecord(TaxonomyModel):
    pattern_id: str = Field(min_length=1)
    pattern_type: PatternType
    member_review_ids: list[str] = Field(min_length=2)
    method: str = Field(min_length=1)
    method_version: str = Field(min_length=1)
    score: float | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_members(self) -> "PatternRecord":
        if len(self.member_review_ids) != len(set(self.member_review_ids)):
            raise ValueError("member_review_ids must be unique")
        return self
