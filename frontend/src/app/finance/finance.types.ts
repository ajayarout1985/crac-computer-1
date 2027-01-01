export type PaymentMethod = 'cash' | 'upi' | 'bank_transfer' | 'card' | 'other';
export type PlanType = 'full' | 'installment';
export type FeePlanStatus = 'active' | 'settled' | 'cancelled';
export type InstallmentStatus = 'pending' | 'partial' | 'paid' | 'waived';
export type AdjustmentType = 'reversal' | 'refund' | 'adjustment';

export interface Installment {
  id: string;
  fee_plan_id: string;
  sequence: number;
  label: string | null;
  due_date: string;
  amount: string;
  allocated_amount: string;
  reversed_amount: string;
  net_paid_amount: string;
  remaining_amount: string;
  status: InstallmentStatus;
  is_overdue: boolean;
}

export interface FeePlan {
  id: string;
  enrolment_id: string;
  student_id: string;
  student_name: string;
  admission_number: string;
  batch_code: string;
  batch_name: string;
  course_title: string;
  course_fee: string;
  admission_fee: string;
  gross_fee: string;
  discount_amount: string;
  discount_reason: string | null;
  discount_approved_by_id: string | null;
  discount_approved_at: string | null;
  net_payable: string;
  total_paid: string;
  total_adjusted: string;
  net_collected: string;
  outstanding_balance: string;
  currency: string;
  plan_type: PlanType;
  status: FeePlanStatus;
  notes: string | null;
  created_at: string;
  updated_at: string;
  installments: Installment[];
}

export interface FeePlanCreatePayload {
  enrolment_id: string;
  course_fee: string;
  admission_fee: string;
  discount_amount: string;
  discount_reason?: string | null;
  currency: string;
  plan_type: PlanType;
  installment_count?: number | null;
  first_due_date?: string | null;
  interval_days?: number;
  notes?: string | null;
}

export interface PaymentAllocation {
  id: string;
  installment_id: string;
  installment_sequence: number;
  installment_label: string | null;
  amount: string;
}

export interface AdjustmentAllocationInput {
  installment_id: string;
  amount: string;
}

export interface PaymentAdjustment {
  id: string;
  adjustment_number: string;
  original_payment_id: string;
  adjustment_type: AdjustmentType;
  amount: string;
  currency: string;
  reason: string;
  reference_number: string | null;
  occurred_at: string;
  allocations: AdjustmentAllocationInput[];
}

export interface Receipt {
  id: string;
  receipt_number: string;
  payment_id: string;
  payment_number: string;
  student_name: string;
  admission_number: string;
  course_title: string;
  batch_code: string;
  amount: string;
  payment_method: PaymentMethod;
  reference_number: string | null;
  balance_after_payment: string;
  currency: string;
  issued_at: string;
  has_pdf: boolean;
}

export interface Payment {
  id: string;
  payment_number: string;
  enrolment_id: string;
  student_id: string;
  student_name: string;
  admission_number: string;
  batch_code: string;
  course_title: string;
  amount: string;
  adjusted_amount: string;
  net_amount: string;
  currency: string;
  payment_method: PaymentMethod;
  reference_number: string | null;
  provider: string;
  paid_at: string;
  status: 'posted';
  notes: string | null;
  allocations: PaymentAllocation[];
  adjustments: PaymentAdjustment[];
  receipt: Receipt | null;
  idempotent_replay: boolean;
}

export interface PaymentCreatePayload {
  enrolment_id: string;
  amount: string;
  payment_method: PaymentMethod;
  reference_number?: string | null;
  allocations: { installment_id: string; amount: string }[];
  notes?: string | null;
}

export interface PaymentAdjustmentPayload {
  adjustment_type: AdjustmentType;
  amount: string;
  reason: string;
  reference_number?: string | null;
  allocations: AdjustmentAllocationInput[];
}

export interface StudentFeeSummary {
  student_id: string;
  admission_number: string;
  full_name: string;
  currency: string;
  total_gross_fee: string;
  total_discount: string;
  total_net_payable: string;
  total_paid: string;
  total_adjusted: string;
  total_net_collected: string;
  total_outstanding: string;
  fee_plans: FeePlan[];
  payments: Payment[];
}

export interface FinanceReportSummary {
  date_from: string;
  date_to: string;
  currency: string;
  gross_collections: string;
  total_adjustments: string;
  net_collections: string;
  payment_count: number;
  adjustment_count: number;
  total_outstanding_all_plans: string;
  total_overdue_installments_amount: string;
  overdue_installment_count: number;
  by_method: { payment_method: PaymentMethod; count: number; total_amount: string }[];
}
