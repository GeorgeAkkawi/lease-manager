from pydantic import BaseModel
from typing import Optional, List


class RentStep(BaseModel):
    period: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    monthly_rent: Optional[float] = None
    annual_rent: Optional[float] = None
    rent_per_sf: Optional[float] = None
    notes: Optional[str] = None
    source: Optional[str] = None   # "original" | extension source filename


class LeaseExtension(BaseModel):
    """One extension/amendment/addendum applied to a lease."""
    source_file: Optional[str] = None
    applied_date: Optional[str] = None      # MM/DD/YYYY — when added in this system
    extension_type: Optional[str] = None    # Extension | Amendment | Addendum | Renewal
    effective_date: Optional[str] = None    # MM/DD/YYYY — when extension terms start
    new_lease_end: Optional[str] = None     # updated expiry date
    new_rent_steps: Optional[List[RentStep]] = None
    changes_summary: Optional[str] = None   # plain-English summary of all changes
    changed_fields: Optional[dict] = None   # {field_name: new_value} for modified terms


class LeaseRecord(BaseModel):
    # ── Parties & Property ────────────────────────────────────────────────────
    tenant_name: Optional[str] = None
    tenant_legal_name: Optional[str] = None
    landlord_name: Optional[str] = None
    guarantors: Optional[str] = None
    property_address: Optional[str] = None
    property_legal_description: Optional[str] = None
    suite: Optional[str] = None
    sf: Optional[float] = None
    usable_sf: Optional[float] = None
    load_factor: Optional[float] = None

    # ── Term ──────────────────────────────────────────────────────────────────
    lease_start: Optional[str] = None
    lease_end: Optional[str] = None
    total_term_months: Optional[float] = None
    possession_date: Optional[str] = None
    rent_commencement_date: Optional[str] = None

    # ── Rent ──────────────────────────────────────────────────────────────────
    monthly_rent: Optional[float] = None
    annual_rent: Optional[float] = None
    rent_per_sf: Optional[float] = None
    rent_escalations: Optional[str] = None
    escalation_pct: Optional[float] = None
    cpi_adjustment: Optional[str] = None
    percentage_rent: Optional[str] = None
    late_fee: Optional[str] = None
    returned_check_fee: Optional[str] = None
    rent_schedule: Optional[List[RentStep]] = None

    # ── Lease Type & Expenses ─────────────────────────────────────────────────
    lease_type: Optional[str] = None
    cam_charges: Optional[str] = None
    cam_per_sf: Optional[float] = None
    cam_reconciliation: Optional[str] = None
    cam_cap: Optional[str] = None
    property_tax: Optional[str] = None
    property_tax_per_sf: Optional[float] = None
    insurance_tenant_share: Optional[str] = None
    utilities_responsibility: Optional[str] = None
    janitorial_responsibility: Optional[str] = None
    management_fee: Optional[str] = None
    admin_fee_on_cam: Optional[str] = None

    # ── Security & Deposits ───────────────────────────────────────────────────
    security_deposit: Optional[str] = None
    security_deposit_amount: Optional[float] = None
    letter_of_credit: Optional[str] = None
    deposit_return_conditions: Optional[str] = None
    burn_down_schedule: Optional[str] = None

    # ── Concessions ───────────────────────────────────────────────────────────
    free_rent: Optional[str] = None
    free_rent_months: Optional[float] = None
    free_rent_dates: Optional[str] = None
    ti_allowance: Optional[str] = None
    ti_per_sf: Optional[float] = None
    ti_disbursement: Optional[str] = None
    landlord_work: Optional[str] = None
    concessions: Optional[str] = None

    # ── Options & Rights ──────────────────────────────────────────────────────
    renewal_options: Optional[str] = None
    termination_options: Optional[str] = None
    expansion_option: Optional[str] = None
    rofr: Optional[str] = None
    rofo: Optional[str] = None
    purchase_option: Optional[str] = None
    contraction_option: Optional[str] = None

    # ── Use & Operations ──────────────────────────────────────────────────────
    permitted_use: Optional[str] = None
    exclusive_use: Optional[str] = None
    prohibited_uses: Optional[str] = None
    hours_of_operation: Optional[str] = None
    signage_rights: Optional[str] = None
    parking: Optional[str] = None
    storage_rights: Optional[str] = None
    antenna_roof_rights: Optional[str] = None

    # ── Build Out & Alterations ───────────────────────────────────────────────
    alteration_approval: Optional[str] = None
    restoration_requirements: Optional[str] = None
    approved_contractors: Optional[str] = None

    # ── Assignment & Subletting ───────────────────────────────────────────────
    assignment_rights: Optional[str] = None
    subletting_rights: Optional[str] = None
    recapture_rights: Optional[str] = None
    profit_sharing_sublease: Optional[str] = None
    permitted_transfers: Optional[str] = None

    # ── Insurance ─────────────────────────────────────────────────────────────
    tenant_insurance_required: Optional[str] = None
    insurance_minimum_coverage: Optional[str] = None
    landlord_additional_insured: Optional[str] = None
    waiver_of_subrogation: Optional[str] = None

    # ── Maintenance & Repairs ─────────────────────────────────────────────────
    landlord_maintenance: Optional[str] = None
    tenant_maintenance: Optional[str] = None
    hvac_responsibility: Optional[str] = None
    roof_structure_responsibility: Optional[str] = None
    capex_responsibility: Optional[str] = None

    # ── Default & Remedies ────────────────────────────────────────────────────
    default_cure_periods: Optional[str] = None
    landlord_remedies: Optional[str] = None
    tenant_remedies: Optional[str] = None
    holdover_rent: Optional[str] = None
    self_help_rights: Optional[str] = None

    # ── Co-Tenancy (Retail) ───────────────────────────────────────────────────
    anchor_co_tenancy: Optional[str] = None
    co_tenancy_remedy: Optional[str] = None
    continuous_operation: Optional[str] = None

    # ── Subordination & Lender ────────────────────────────────────────────────
    snda: Optional[str] = None
    estoppel_certificate: Optional[str] = None

    # ── Casualty & Condemnation ───────────────────────────────────────────────
    casualty_rebuild: Optional[str] = None
    casualty_termination_rights: Optional[str] = None
    condemnation: Optional[str] = None
    rent_abatement_casualty: Optional[str] = None

    # ── Environmental ─────────────────────────────────────────────────────────
    environmental: Optional[str] = None

    # ── General Provisions ────────────────────────────────────────────────────
    notice_requirements: Optional[str] = None
    governing_law: Optional[str] = None
    force_majeure: Optional[str] = None
    quiet_enjoyment: Optional[str] = None
    brokers: Optional[str] = None

    # ── Meta ──────────────────────────────────────────────────────────────────
    status: Optional[str] = None
    missing_provisions: Optional[List[str]] = None
    notes: Optional[str] = None
    source_file: Optional[str] = None
    extensions: Optional[List[dict]] = None   # list of LeaseExtension.model_dump()


class LeaseExtraction(BaseModel):
    records: List[LeaseRecord]
