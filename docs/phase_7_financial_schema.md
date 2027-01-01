# Phase 7 — Financial Schema Design & CLAUDE.md Validation

This document defines and validates the CRAC COMPUTER Phase 7 fee, installment,
payment, allocation, receipt, and adjustment schema against `CLAUDE.md`.

## Entities & Relationships

```text
batch_students (1) ──── (0..1) fee_plans (1) ──── (1..*) installments
       │                                                  │
       │ (1..*)                                           │ (0..*)
       ▼                                                  ▼
   payments (1) ──────── (1..*) payment_allocations ──────┘
       │
       ├── (0..1) receipts  (PDF stored under STORAGE_ROOT/receipts/, never in DB)
       └── (0..*) payment_adjustments (1) ──── (1..*) payment_adjustment_allocations ──▶ installments
```

Support table: `financial_sequences` (`key` PK, `last_value`) for collision-safe sequential numbers (`PAY-YYYY-NNNNNN`, `REC-YYYY-NNNNNN`, `ADJ-YYYY-NNNNNN`).

## Validation Against `CLAUDE.md`

| Requirement | Schema Enforcement |
|---|---|
| Enrolment-specific fee plans (§8) | `fee_plans.enrolment_id` is `UNIQUE NOT NULL FK -> batch_students.id ON DELETE RESTRICT`. A student enrolled in multiple courses gets a separate `FeePlan` per enrolment. |
| Course fee + optional admission fee (§6) | `fee_plans.course_fee` and `fee_plans.admission_fee` (`Numeric(12, 2) >= 0`). |
| Full payment or configurable installments (§6) | `fee_plans.plan_type IN ('full', 'installment')` with 1..N `installments` (`UNIQUE(fee_plan_id, sequence)`, `amount > 0`, `due_date`). Sum of installments must equal `course_fee + admission_fee - discount_amount` (when net payable > 0). |
| Scholarships/discounts with reason & authorized user (§6) | `discount_amount >= 0 AND discount_amount <= course_fee + admission_fee`; service requires `discount_reason` and records `discount_approved_by_id` + `discount_approved_at` + `AuditLog` whenever `discount_amount > 0`. |
| Partial payments & multi-installment allocation (§6, §8) | `payment_allocations` links one `payment` to one or more `installments` (`UNIQUE(payment_id, installment_id)`). `SUM(allocations) == payment.amount`. |
| Derived balance only — never manually edited (§8, §9) | **No** `paid_amount` or `balance` columns on `fee_plans`, `batch_students`, or `student_profiles`. All balances are calculated live from `payments`, `payment_allocations`, `payment_adjustments`, and `payment_adjustment_allocations`. Request DTOs use `extra="forbid"` so browser-supplied balances are rejected (`422`). |
| Prevent over-allocation (§8) | Verified inside the DB transaction before insert: per-installment net applied (`allocated - reversed`) + new allocation `<= installment.amount`. |
| Immutable posted payments (§6) | SQLAlchemy `before_update` and `before_delete` listeners forbid modifying/deleting `Payment`, `PaymentAllocation`, `PaymentAdjustment`, `PaymentAdjustmentAllocation`, and `Receipt`. No delete endpoint exists for payments. |
| Reversals / refunds with reason & linked original (§6) | `payment_adjustments` (`reversal`, `refund`, `adjustment`) require `original_payment_id`, `reason`, `adjustment_type`, and explicit `payment_adjustment_allocations` targeting the original payment's allocated installments so payment-level and installment-level totals always reconcile to the exact paisa. Cumulative reversals/refunds cannot exceed `original_payment.amount`. |
| Decimal money & INR currency (§8) | Every monetary column uses `Numeric(12, 2)` and Python `Decimal` (`ROUND_HALF_UP`). Currency defaults to `INR` (`String(3)`). |
| No card numbers / CVV / UPI PIN / passwords (§6) | Schema only accepts `payment_method IN ('cash', 'upi', 'bank_transfer', 'card', 'other')` and optional `reference_number`. DTOs reject extra fields and validate against obvious 13–19 digit card-number patterns in `reference_number`. |
| Payment-provider abstraction (§6) | `app/services/payment_provider.py` defines a `PaymentProvider` protocol with `ManualPaymentProvider` implementation. No unconfigured online gateway is claimed. |
| Printable/downloadable PDF receipts, no bytes in DB (§2, §6) | `receipts.pdf_storage_path` holds a relative file path under `STORAGE_ROOT/receipts/`; PDFs are rendered by `app/services/receipt_renderer.py` (dependency-free valid PDF 1.4, swappable for ReportLab later) and served only through authorized API endpoints (`Cache-Control: no-store`). |
| Idempotency for payment posting (§9) | `payments.idempotency_key` (`UNIQUE`) + `request_fingerprint` (SHA-256 of canonical payload). Duplicate key with identical payload returns the original payment/receipt; duplicate key with different payload returns `409 Conflict`. |
| Reconciliation identities (§6) | For every enrolment: `SUM(installments.amount) == net_payable`, `SUM(net_applied) == net_collected`, and `SUM(remaining) == outstanding_balance`. Reports satisfy `gross_collections - adjustments == net_collections`. |
| Least-privilege RBAC (§4) | `student`: own fee plans, installments, payments, receipts only. `teacher`: `403` on all financial endpoints. `accountant`: manage fee plans/discounts (with reason), record payments, view receipts & permitted reports; cannot delete payments or post reversals/refunds. `admin`/`super_admin`: full financial access including reversals/refunds. |
