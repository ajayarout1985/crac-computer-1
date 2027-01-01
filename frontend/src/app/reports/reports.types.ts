export type ReportTab =
  | 'collections'
  | 'payment-methods'
  | 'courses'
  | 'outstanding'
  | 'adjustments'
  | 'discounts'
  | 'student-ledger';

export interface ReconciliationTotals {
  date_from: string;
  date_to: string;
  currency: string;
  gross_collections: string;
  total_adjustments: string;
  net_collections: string;
  payment_count: number;
  adjustment_count: number;
  ledger_gross_sum: string;
  ledger_adjustment_sum: string;
  ledger_net_sum: string;
  is_reconciled: boolean;
}

export interface DailyCollectionsReport {
  totals: ReconciliationTotals;
  rows: {
    date: string;
    payment_count: number;
    gross_amount: string;
    adjustment_count: number;
    adjustment_amount: string;
    net_amount: string;
  }[];
}

export interface PaymentMethodSummaryReport {
  totals: ReconciliationTotals;
  rows: {
    payment_method: string;
    payment_count: number;
    gross_amount: string;
    adjustment_amount: string;
    net_amount: string;
  }[];
}

export interface CourseCollectionsReport {
  totals: ReconciliationTotals;
  rows: {
    course_id: string;
    course_code: string;
    course_title: string;
    payment_count: number;
    gross_amount: string;
    adjustment_amount: string;
    net_amount: string;
  }[];
}

export interface OutstandingReport {
  as_of_date: string;
  currency: string;
  overdue_only: boolean;
  total_outstanding_amount: string;
  total_overdue_amount: string;
  installment_count: number;
  overdue_count: number;
  rows: {
    fee_plan_id: string;
    student_id: string;
    admission_number: string;
    student_name: string;
    course_title: string;
    batch_code: string;
    installment_sequence: number;
    due_date: string;
    installment_amount: string;
    net_paid_amount: string;
    remaining_amount: string;
    is_overdue: boolean;
    days_overdue: number;
  }[];
}

export interface AdjustmentsReport {
  date_from: string;
  date_to: string;
  currency: string;
  total_amount: string;
  count: number;
  rows: {
    adjustment_id: string;
    adjustment_number: string;
    adjustment_type: string;
    occurred_at: string;
    original_payment_number: string;
    payment_method: string;
    admission_number: string;
    student_name: string;
    course_title: string;
    batch_code: string;
    amount: string;
    reason: string;
  }[];
}

export interface DiscountsReport {
  date_from: string;
  date_to: string;
  currency: string;
  total_discount_amount: string;
  count: number;
  rows: {
    fee_plan_id: string;
    admission_number: string;
    student_name: string;
    course_title: string;
    batch_code: string;
    gross_fee: string;
    discount_amount: string;
    net_payable: string;
    discount_reason: string | null;
    approved_at: string | null;
  }[];
}

export interface StudentLedgerReport {
  student_id: string;
  admission_number: string;
  full_name: string;
  currency: string;
  total_gross_fee: string;
  total_discount: string;
  total_net_payable: string;
  total_payments: string;
  total_adjustments: string;
  net_collected: string;
  outstanding_balance: string;
  entries: {
    occurred_at: string;
    entry_type: string;
    reference_number: string;
    receipt_number: string | null;
    course_title: string;
    batch_code: string;
    payment_method: string | null;
    debit_adjustment: string;
    credit_payment: string;
    running_net_collected: string;
    note: string | null;
  }[];
}
