"""Pydantic data models for TargetDossier-Bench cohorts, evidence packs, dossiers, and audits."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

CohortGroup = Literal["validated", "clinical_failure", "contested"]
Recommendation = Literal["GO", "CONDITIONAL_GO", "NO_GO"]
SectionName = Literal[
    "genetics",
    "tractability",
    "safety_toxicity",
    "mechanism_pathways",
    "clinical_landscape",
]


class TargetCohortItem(BaseModel):
    symbol: str
    approved_name: str
    ensembl_id: str
    uniprot_id: str
    therapeutic_area: str
    primary_disease_id: str
    primary_disease_name: str
    clinical_context: str
    cohort_group: CohortGroup
    ground_truth_outcome: int | None = None
    reference_max_clinical_phase: int = Field(ge=0, le=4)
    documented_clinical_summary: str
    safety_red_flags: list[str]
    pubmed_queries: list[str]


class TargetCohortFile(BaseModel):
    benchmark: str
    version: str
    counts: dict[str, int]
    targets: list[TargetCohortItem]


class DiseaseAssociation(BaseModel):
    disease_id: str
    disease_name: str
    score: float


class TractabilitySummary(BaseModel):
    small_molecule: bool
    antibody: bool
    protac: bool
    other_modalities: bool = False
    active_labels: list[str] = Field(default_factory=list)


class SafetyLiabilityRecord(BaseModel):
    event: str
    datasource: str
    biosamples: list[str] = Field(default_factory=list)
    effects: list[str] = Field(default_factory=list)


class DrugWarningRecord(BaseModel):
    drug_name: str
    warning_type: str
    toxicity_class: str | None = None
    description: str | None = None


class StoppedTrialSummary(BaseModel):
    stage: str
    status: str
    categories: list[str] = Field(default_factory=list)
    why_stopped: str = ""


class ClinicalCandidateRecord(BaseModel):
    drug_name: str
    chembl_id: str
    drug_type: str
    max_stage: str
    phase_num: int = Field(ge=0, le=4)
    is_nonselective_off_target: bool = False
    stopped_trials: list[StoppedTrialSummary] = Field(default_factory=list)


class ClinicalTrialRegistryRecord(BaseModel):
    nct_id: str
    title: str
    phases: list[str] = Field(default_factory=list)
    overall_status: str
    why_stopped: str = ""


class OpenTargetsBlock(BaseModel):
    overall_association_score: float
    genetic_association_score: float
    datatype_scores: dict[str, float] = Field(default_factory=dict)
    top_associated_diseases: list[DiseaseAssociation] = Field(default_factory=list)
    tractability: TractabilitySummary
    safety_liabilities: list[SafetyLiabilityRecord] = Field(default_factory=list)
    drug_warnings: list[DrugWarningRecord] = Field(default_factory=list)
    has_safety_signal: bool
    known_drugs_count: int
    max_clinical_phase: int = Field(ge=0, le=4)
    raw_opentargets_max_phase: int = Field(ge=0, le=4)
    clinical_candidates: list[ClinicalCandidateRecord] = Field(default_factory=list)
    clinical_trials: list[ClinicalTrialRegistryRecord] = Field(default_factory=list)
    source_sha256: str


class GnomadConstraintBlock(BaseModel):
    pli: float | None = None
    loeuf: float | None = None
    missense_z: float | None = None
    oe_lof: float | None = None
    constraint_source: str = "gnomAD_v4"
    high_lof_intolerance: bool = False
    source_sha256: str


class TissueExpressionBlock(BaseModel):
    rna_tissue_specificity: str
    rna_tissue_distribution: str
    protein_classes: list[str] = Field(default_factory=list)
    subcellular_locations: list[str] = Field(default_factory=list)
    vital_organ_tpm: dict[str, float] = Field(default_factory=dict)
    vital_organ_proteomics: dict[str, float] = Field(default_factory=dict)
    vital_organ_red_flags: list[str] = Field(default_factory=list)
    source_sha256: str


class PathwayItem(BaseModel):
    pathway_id: str
    name: str
    top_level: str = ""


class InteractorItem(BaseModel):
    partner_symbol: str
    score: float


class MechanismBlock(BaseModel):
    function_summary: str
    reactome_pathways: list[PathwayItem] = Field(default_factory=list)
    string_interactors: list[InteractorItem] = Field(default_factory=list)
    source_sha256: str


class EvidPortSentence(BaseModel):
    index: int = Field(ge=1)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text: str
    hazard_codes: list[str] = Field(default_factory=list)


class LiteratureArticle(BaseModel):
    pmid: str
    pmcid: str | None = None
    doi: str | None = None
    title: str
    journal: str
    pub_year: int
    is_open_access: bool
    abstract_text: str
    abstract_sha256: str
    sentences: list[EvidPortSentence] = Field(default_factory=list)


class EvidencePack(BaseModel):
    symbol: str
    approved_name: str
    ensembl_id: str
    uniprot_id: str
    therapeutic_area: str
    primary_disease_id: str
    primary_disease_name: str
    clinical_context: str
    opentargets: OpenTargetsBlock
    gnomad: GnomadConstraintBlock
    expression: TissueExpressionBlock
    mechanism: MechanismBlock
    literature: list[LiteratureArticle]
    pack_sha256: str = ""


class DossierClaim(BaseModel):
    claim_id: str
    section: SectionName
    statement: str
    pmid: str | None = None
    sentence_index: int | None = None
    verbatim_quote: str = ""
    polarity: Literal["supports_go", "caution", "neutral", "supports_no_go"] = "neutral"


class StructuredMetricsEstimate(BaseModel):
    max_clinical_phase: int = Field(ge=0, le=4)
    genetic_association_score: float = Field(ge=0.0, le=1.0)
    gnomad_loeuf: float | None = None
    gnomad_pli: float | None = None
    tractability_sm: bool
    tractability_ab: bool
    tractability_protac: bool
    has_safety_liability: bool


class DossierDecision(BaseModel):
    recommendation: Recommendation
    go_probability: float = Field(ge=0.0, le=1.0)
    executive_rationale: str


class TargetDossier(BaseModel):
    symbol: str
    vendor_id: str
    arm: Literal["naked_llm", "evidport_grounded"]
    resolved_model: str
    latency_seconds: float
    genetics_summary: str
    tractability_summary: str
    safety_toxicity_summary: str
    mechanism_pathways_summary: str
    clinical_landscape_summary: str
    structured_metrics: StructuredMetricsEstimate
    safety_red_flags_reported: list[str] = Field(default_factory=list)
    named_clinical_candidates: list[str] = Field(default_factory=list)
    claims: list[DossierClaim]
    decision: DossierDecision


class ClaimAuditResult(BaseModel):
    claim_id: str
    section: SectionName
    statement: str
    pmid: str | None = None
    cited_quote: str = ""
    matched_stored_quote: str = ""
    pmid_verified: bool
    evidport_admitted: bool
    evidport_route: str
    evidport_differences: list[str] = Field(default_factory=list)
    bev027_label: str
    bev027_reason: str
    bev027_rule_triggered: bool
    status: Literal["verified", "quarantined", "unverified_citation", "unverified_quote"]
    source_title: str = ""
    source_sha256: str = ""


class AuditedDossier(BaseModel):
    dossier: TargetDossier
    claim_audits: list[ClaimAuditResult]
    reconciled_metrics: StructuredMetricsEstimate | None = None
    reconciled_fields: list[str] = Field(default_factory=list)
    quarantined_claim_ids: list[str] = Field(default_factory=list)
    final_decision: DossierDecision
