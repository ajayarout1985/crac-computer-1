import { DatePipe } from '@angular/common';
import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { AcademicsService, extractApiError } from '../academics/academics.service';
import { BatchStudent } from '../academics/academics.types';
import { PaginationComponent } from '../academics/pagination.component';
import { AuthService } from '../auth/auth.service';
import { FinanceService, triggerBlobDownload } from './finance.service';
import {
  AdjustmentType,
  FeePlan,
  FeePlanStatus,
  FinanceReportSummary,
  Payment,
  PaymentMethod,
  PlanType,
} from './finance.types';

@Component({
  selector: 'cr-fees-manage',
  imports: [ReactiveFormsModule, DatePipe, PaginationComponent],
  styleUrl: '../academics/academics.styles.scss',
  template: `
    <section class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">FINANCE &amp; LEDGER</p>
          <h1>Fees &amp; Payments</h1>
          <p class="subtitle">
            Enrolment-specific fee plans, installment schedules, immutable posted payments, receipts, and reconciled totals.
          </p>
        </div>
        <button type="button" class="btn btn-primary" (click)="openCreatePlan()">+ Create fee plan</button>
      </header>

      @if (feedback) {
        <p class="notice" [class.success]="!feedbackError" [class.error]="feedbackError" role="status">
          {{ feedback }}
        </p>
      }

      @if (report; as r) {
        <div class="detail-grid" style="margin-top:1.25rem;">
          <div class="panel" style="margin-top:0;">
            <dt style="font-size:.75rem;color:#68778c;font-weight:700;">GROSS COLLECTIONS</dt>
            <dd style="margin:.3rem 0 0;font-size:1.5rem;font-weight:750;color:#142d4e;">{{ r.currency }} {{ r.gross_collections }}</dd>
            <small style="color:#68778c;">{{ r.payment_count }} posted payment(s)</small>
          </div>
          <div class="panel" style="margin-top:0;">
            <dt style="font-size:.75rem;color:#68778c;font-weight:700;">REVERSALS / REFUNDS</dt>
            <dd style="margin:.3rem 0 0;font-size:1.5rem;font-weight:750;color:#92400e;">{{ r.currency }} {{ r.total_adjustments }}</dd>
            <small style="color:#68778c;">{{ r.adjustment_count }} adjustment(s)</small>
          </div>
          <div class="panel" style="margin-top:0;">
            <dt style="font-size:.75rem;color:#68778c;font-weight:700;">NET COLLECTED</dt>
            <dd style="margin:.3rem 0 0;font-size:1.5rem;font-weight:750;color:#065f46;">{{ r.currency }} {{ r.net_collections }}</dd>
            <small style="color:#68778c;">{{ r.date_from }} to {{ r.date_to }}</small>
          </div>
          <div class="panel" style="margin-top:0;">
            <dt style="font-size:.75rem;color:#68778c;font-weight:700;">TOTAL OUTSTANDING</dt>
            <dd style="margin:.3rem 0 0;font-size:1.5rem;font-weight:750;color:#b42318;">{{ r.currency }} {{ r.total_outstanding_all_plans }}</dd>
            <small style="color:#68778c;">{{ r.overdue_installment_count }} overdue ({{ r.currency }} {{ r.total_overdue_installments_amount }})</small>
          </div>
        </div>
      }

      <div class="tabs" role="tablist">
        <button type="button" role="tab" class="tab-btn" [class.active]="tab === 'plans'" (click)="tab = 'plans'">Fee Plans</button>
        <button type="button" role="tab" class="tab-btn" [class.active]="tab === 'payments'" (click)="switchToPayments()">Payments Ledger</button>
      </div>

      @if (showPlanForm) {
        <section class="panel entry-modal" role="dialog" aria-modal="true" aria-labelledby="plan-form-title">
          <h2 id="plan-form-title">Create Enrolment Fee Plan</h2>
          @if (formError) {
            <p class="notice error" role="alert">{{ formError }}</p>
          }
          <form [formGroup]="planForm" (ngSubmit)="savePlan()">
            <div class="form-grid">
              <label class="span-all">
                Enrolment *
                <select formControlName="enrolment_id" (change)="onEnrolmentChosen()">
                  <option value="">Select enrolment</option>
                  @for (e of enrolments; track e.id) {
                    <option [value]="e.id">
                      {{ e.student?.admission_number }} — {{ e.student?.full_name }} | {{ e.batch?.code }} ({{ e.batch?.course?.title }})
                    </option>
                  }
                </select>
              </label>
              <label>Course fee (INR) *<input type="number" min="0" step="0.01" formControlName="course_fee" /></label>
              <label>Admission fee (INR)<input type="number" min="0" step="0.01" formControlName="admission_fee" /></label>
              <label>Discount / scholarship (INR)<input type="number" min="0" step="0.01" formControlName="discount_amount" /></label>
              <label>Discount reason (required if &gt; 0)<input formControlName="discount_reason" placeholder="e.g. Merit scholarship" /></label>
              <label>
                Plan type
                <select formControlName="plan_type">
                  <option value="full">Full payment</option>
                  <option value="installment">Installments</option>
                </select>
              </label>
              @if (planForm.controls.plan_type.value === 'installment') {
                <label>Number of installments<input type="number" min="1" max="36" formControlName="installment_count" /></label>
                <label>Interval (days)<input type="number" min="7" max="180" formControlName="interval_days" /></label>
              }
              <label>First due date *<input type="date" formControlName="first_due_date" /></label>
              <label class="span-all">Notes<input formControlName="notes" placeholder="Optional internal note" /></label>
            </div>
            <div class="form-actions">
              <button type="submit" class="btn btn-primary" [disabled]="saving">Create fee plan</button>
              <button type="button" class="btn" (click)="showPlanForm = false">Cancel</button>
            </div>
          </form>
        </section>
      }

      @if (paymentPlan; as p) {
        <section class="panel entry-modal" role="dialog" aria-modal="true" aria-labelledby="pay-form-title">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;">
            <h2 id="pay-form-title" style="margin:0;">Record Payment — {{ p.admission_number }} ({{ p.batch_code }})</h2>
            <button type="button" class="btn btn-sm" (click)="paymentPlan = null">Close</button>
          </div>
          <p class="subtitle" style="margin-top:.35rem;">
            Server-calculated outstanding: <strong>{{ p.currency }} {{ p.outstanding_balance }}</strong>. Posted payments are immutable.
          </p>
          @if (formError) {
            <p class="notice error" role="alert">{{ formError }}</p>
          }
          <form [formGroup]="paymentForm" (ngSubmit)="submitPayment()" style="margin-top:.85rem;">
            <div class="form-grid">
              <label>
                Installment *
                <select formControlName="installment_id" (change)="onInstallmentSelected()">
                  <option value="">Select installment</option>
                  @for (inst of openInstallments(p); track inst.id) {
                    <option [value]="inst.id">
                      #{{ inst.sequence }} {{ inst.label }} — Due {{ inst.due_date }} (Remaining {{ p.currency }} {{ inst.remaining_amount }})
                    </option>
                  }
                </select>
              </label>
              <label>Amount ({{ p.currency }}) *<input type="number" min="0.01" step="0.01" formControlName="amount" /></label>
              <label>
                Payment method *
                <select formControlName="payment_method">
                  <option value="cash">Cash</option>
                  <option value="upi">UPI</option>
                  <option value="bank_transfer">Bank transfer</option>
                  <option value="card">Card (POS ref only)</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <label>Reference / UTR (no card numbers!)<input formControlName="reference_number" placeholder="e.g. UTR123456" /></label>
              <label class="span-all">Notes<input formControlName="notes" placeholder="Optional note" /></label>
            </div>
            <div class="form-actions">
              <button type="submit" class="btn btn-primary" [disabled]="saving">Post payment &amp; issue receipt</button>
              <button type="button" class="btn" (click)="paymentPlan = null">Cancel</button>
            </div>
          </form>
        </section>
      }

      @if (adjustPayment; as ap) {
        <section class="panel entry-modal" role="dialog" aria-modal="true" aria-labelledby="adj-form-title">
          <h2 id="adj-form-title">Post Reversal / Refund for {{ ap.payment_number }}</h2>
          <p class="subtitle">Net reversible amount: <strong>{{ ap.currency }} {{ ap.net_amount }}</strong></p>
          @if (formError) {
            <p class="notice error" role="alert">{{ formError }}</p>
          }
          <form [formGroup]="adjForm" (ngSubmit)="submitAdjustment()" style="margin-top:.85rem;">
            <div class="form-grid">
              <label>
                Type
                <select formControlName="adjustment_type">
                  <option value="refund">Refund</option>
                  <option value="reversal">Reversal</option>
                  <option value="adjustment">Adjustment</option>
                </select>
              </label>
              <label>
                Target installment *
                <select formControlName="installment_id">
                  @for (a of ap.allocations; track a.id) {
                    <option [value]="a.installment_id">
                      #{{ a.installment_sequence }} {{ a.installment_label }} (Allocated {{ ap.currency }} {{ a.amount }})
                    </option>
                  }
                </select>
              </label>
              <label>Amount ({{ ap.currency }}) *<input type="number" min="0.01" step="0.01" formControlName="amount" /></label>
              <label>Reference # (optional)<input formControlName="reference_number" /></label>
              <label class="span-all">Reason (mandatory) *<input formControlName="reason" placeholder="Reason for reversal/refund" /></label>
            </div>
            <div class="form-actions">
              <button type="submit" class="btn btn-danger" [disabled]="saving">Post adjustment entry</button>
              <button type="button" class="btn" (click)="adjustPayment = null">Cancel</button>
            </div>
          </form>
        </section>
      }

      @if (tab === 'plans') {
        <form class="toolbar" [formGroup]="filterForm" (ngSubmit)="applyPlanFilters()">
          <label>
            Status
            <select formControlName="status">
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="settled">Settled</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </label>
          <button type="submit" class="btn btn-primary">Filter</button>
        </form>

        @if (loading) {
          <p role="status">Loading fee plans…</p>
        } @else if (loadError) {
          <div class="notice error" role="alert">{{ loadError }}</div>
        } @else {
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Student / Enrolment</th>
                  <th>Net Payable</th>
                  <th>Net Collected</th>
                  <th>Outstanding</th>
                  <th>Installments</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                @for (plan of plans; track plan.id) {
                  <tr>
                    <td>
                      <strong>{{ plan.student_name }}</strong>
                      <small>{{ plan.admission_number }} · {{ plan.batch_code }} — {{ plan.course_title }}</small>
                    </td>
                    <td>
                      {{ plan.currency }} {{ plan.net_payable }}
                      @if (plan.discount_amount !== '0.00') {
                        <small>Discount: {{ plan.discount_amount }}</small>
                      }
                    </td>
                    <td>{{ plan.currency }} {{ plan.net_collected }}</td>
                    <td><strong>{{ plan.currency }} {{ plan.outstanding_balance }}</strong></td>
                    <td>{{ plan.installments.length }} scheduled</td>
                    <td><span [class]="'badge badge-' + plan.status">{{ plan.status }}</span></td>
                    <td>
                      <div class="actions-cell">
                        @if (openInstallments(plan).length > 0 && plan.status !== 'cancelled') {
                          <button type="button" class="btn btn-sm btn-primary" (click)="openPayment(plan)">Record payment</button>
                        }
                        <button type="button" class="btn btn-sm" (click)="inspectPlan = inspectPlan?.id === plan.id ? null : plan">
                          Schedule
                        </button>
                      </div>
                    </td>
                  </tr>
                } @empty {
                  <tr><td colspan="7" class="empty-row"><strong>No data found.</strong> No fee plans created yet.</td></tr>
                }
              </tbody>
            </table>
          </div>
          <cr-pagination [page]="page" [pageSize]="pageSize" [total]="total" [totalPages]="totalPages" (pageChange)="changePage($event)" />
        }

        @if (inspectPlan; as ip) {
          <section class="panel">
            <h2>Installment Schedule — {{ ip.admission_number }} ({{ ip.batch_code }})</h2>
            <div class="table-wrap">
              <table>
                <thead><tr><th>#</th><th>Label</th><th>Due Date</th><th>Amount</th><th>Net Paid</th><th>Remaining</th><th>Status</th></tr></thead>
                <tbody>
                  @for (i of ip.installments; track i.id) {
                    <tr>
                      <td>{{ i.sequence }}</td>
                      <td>{{ i.label }}</td>
                      <td>{{ i.due_date }}</td>
                      <td>{{ ip.currency }} {{ i.amount }}</td>
                      <td>{{ ip.currency }} {{ i.net_paid_amount }}</td>
                      <td><strong>{{ ip.currency }} {{ i.remaining_amount }}</strong></td>
                      <td>
                        <span [class]="'badge badge-' + i.status">{{ i.status }}</span>
                        @if (i.is_overdue) {
                          <small><span class="badge badge-suspended">Overdue</span></small>
                        }
                      </td>
                    </tr>
                  } @empty {
                    <tr><td colspan="7" class="empty-row"><strong>No data found.</strong></td></tr>
                  }
                </tbody>
              </table>
            </div>
          </section>
        }
      } @else {
        @if (loadingPayments) {
          <p role="status">Loading payments…</p>
        } @else {
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Payment #</th>
                  <th>Student / Batch</th>
                  <th>Method / Ref</th>
                  <th>Amount / Net</th>
                  <th>Date</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                @for (pay of payments; track pay.id) {
                  <tr>
                    <td><strong>{{ pay.payment_number }}</strong><small>{{ pay.receipt?.receipt_number }}</small></td>
                    <td>{{ pay.student_name }}<small>{{ pay.admission_number }} · {{ pay.batch_code }}</small></td>
                    <td>{{ pay.payment_method }}<small>{{ pay.reference_number || '—' }}</small></td>
                    <td>
                      {{ pay.currency }} {{ pay.amount }}
                      @if (pay.adjusted_amount !== '0.00') {
                        <small>Net {{ pay.net_amount }} (Adjusted {{ pay.adjusted_amount }})</small>
                      }
                    </td>
                    <td>{{ pay.paid_at | date: 'medium' }}</td>
                    <td>
                      <div class="actions-cell">
                        @if (pay.receipt) {
                          <button type="button" class="btn btn-sm" (click)="downloadReceipt(pay.receipt!.id, pay.receipt!.receipt_number)">PDF Receipt</button>
                        }
                        @if (isAdmin && pay.net_amount !== '0.00') {
                          <button type="button" class="btn btn-sm btn-danger" (click)="openAdjustment(pay)">Refund / Reverse</button>
                        }
                      </div>
                    </td>
                  </tr>
                } @empty {
                  <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No payments posted yet.</td></tr>
                }
              </tbody>
            </table>
          </div>
        }
      }
    </section>
  `,
})
export class FeesManageComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly finance = inject(FinanceService);
  private readonly academics = inject(AcademicsService);
  private readonly auth = inject(AuthService);
  private readonly cdr = inject(ChangeDetectorRef);

  tab: 'plans' | 'payments' = 'plans';
  report: FinanceReportSummary | null = null;
  plans: FeePlan[] = [];
  payments: Payment[] = [];
  enrolments: BatchStudent[] = [];
  inspectPlan: FeePlan | null = null;
  paymentPlan: FeePlan | null = null;
  adjustPayment: Payment | null = null;
  currentIdempotencyKey = '';

  total = 0;
  page = 1;
  pageSize = 10;
  totalPages = 1;
  loading = true;
  loadingPayments = false;
  loadError = '';
  feedback = '';
  feedbackError = false;
  formError = '';
  showPlanForm = false;
  saving = false;

  readonly filterForm = this.fb.nonNullable.group({
    status: ['' as FeePlanStatus | ''],
  });

  readonly planForm = this.fb.nonNullable.group({
    enrolment_id: ['', Validators.required],
    course_fee: ['0.00', Validators.required],
    admission_fee: ['0.00'],
    discount_amount: ['0.00'],
    discount_reason: [''],
    plan_type: ['full' as PlanType],
    installment_count: [3],
    interval_days: [30],
    first_due_date: [new Date().toISOString().slice(0, 10), Validators.required],
    notes: [''],
  });

  readonly paymentForm = this.fb.nonNullable.group({
    installment_id: ['', Validators.required],
    amount: ['0.00', Validators.required],
    payment_method: ['cash' as PaymentMethod, Validators.required],
    reference_number: [''],
    notes: [''],
  });

  readonly adjForm = this.fb.nonNullable.group({
    adjustment_type: ['refund' as AdjustmentType, Validators.required],
    installment_id: ['', Validators.required],
    amount: ['0.00', Validators.required],
    reference_number: [''],
    reason: ['', [Validators.required, Validators.minLength(5)]],
  });

  get isAdmin(): boolean {
    const role = this.auth.currentUser?.role;
    return role === 'super_admin' || role === 'admin';
  }

  ngOnInit(): void {
    this.loadReport();
    this.loadPlans();
  }

  loadReport(): void {
    const today = new Date();
    const month = String(today.getUTCMonth() + 1).padStart(2, '0');
    const from = `${today.getUTCFullYear()}-${month}-01`;
    const to = today.toISOString().slice(0, 10);
    this.finance.getReportSummary(from, to).subscribe({
      next: (r) => {
        this.report = r;
        this.cdr.markForCheck();
      },
    });
  }

  loadPlans(): void {
    this.loading = true;
    this.loadError = '';
    this.finance
      .listFeePlans({
        status: this.filterForm.controls.status.value,
        page: this.page,
        page_size: this.pageSize,
      })
      .subscribe({
        next: (res) => {
          this.plans = res.items;
          this.total = res.total;
          this.totalPages = res.total_pages;
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loadError = extractApiError(err, 'Unable to load fee plans.');
          this.loading = false;
          this.cdr.markForCheck();
        },
      });
  }

  loadPayments(): void {
    this.loadingPayments = true;
    this.finance.listPayments({ page: 1, page_size: 50 }).subscribe({
      next: (res) => {
        this.payments = res.items;
        this.loadingPayments = false;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.loadingPayments = false;
        this.notify(extractApiError(err, 'Unable to load payments.'), true);
      },
    });
  }

  switchToPayments(): void {
    this.tab = 'payments';
    this.loadPayments();
  }

  applyPlanFilters(): void {
    this.page = 1;
    this.loadPlans();
  }

  changePage(next: number): void {
    this.page = next;
    this.loadPlans();
  }

  openCreatePlan(): void {
    this.formError = '';
    this.academics.listEnrolments({ page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.enrolments = res.items;
        this.showPlanForm = true;
        this.cdr.markForCheck();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to load enrolments.'), true),
    });
  }

  onEnrolmentChosen(): void {
    const id = this.planForm.controls.enrolment_id.value;
    const match = this.enrolments.find((e) => e.id === id);
    if (match) {
      this.planForm.controls.course_fee.setValue(match.agreed_fee);
      this.planForm.controls.discount_amount.setValue(match.discount_amount);
    }
  }

  savePlan(): void {
    if (this.planForm.invalid || this.saving) {
      this.formError = 'Please complete all required fee plan fields.';
      this.cdr.markForCheck();
      return;
    }
    this.saving = true;
    this.formError = '';
    const v = this.planForm.getRawValue();
    this.finance
      .createFeePlan({
        enrolment_id: v.enrolment_id,
        course_fee: String(v.course_fee),
        admission_fee: String(v.admission_fee || '0.00'),
        discount_amount: String(v.discount_amount || '0.00'),
        discount_reason: v.discount_reason.trim() || null,
        currency: 'INR',
        plan_type: v.plan_type,
        installment_count: v.plan_type === 'installment' ? Number(v.installment_count) : null,
        interval_days: Number(v.interval_days),
        first_due_date: v.first_due_date,
        notes: v.notes.trim() || null,
      })
      .subscribe({
        next: () => {
          this.saving = false;
          this.showPlanForm = false;
          this.notify('Fee plan created.', false);
          this.loadPlans();
          this.loadReport();
        },
        error: (err) => {
          this.saving = false;
          this.formError = extractApiError(err, 'Unable to create fee plan.');
          this.cdr.markForCheck();
        },
      });
  }

  openInstallments(plan: FeePlan) {
    return plan.installments.filter((i) => i.remaining_amount !== '0.00' && i.status !== 'waived');
  }

  openPayment(plan: FeePlan): void {
    this.paymentPlan = plan;
    this.formError = '';
    this.currentIdempotencyKey = crypto.randomUUID();
    const first = this.openInstallments(plan)[0];
    this.paymentForm.reset({
      installment_id: first?.id ?? '',
      amount: first?.remaining_amount ?? '0.00',
      payment_method: 'cash',
      reference_number: '',
      notes: '',
    });
    this.cdr.markForCheck();
  }

  onInstallmentSelected(): void {
    if (!this.paymentPlan) return;
    const id = this.paymentForm.controls.installment_id.value;
    const inst = this.paymentPlan.installments.find((i) => i.id === id);
    if (inst) {
      this.paymentForm.controls.amount.setValue(inst.remaining_amount);
    }
  }

  submitPayment(): void {
    this.paymentForm.markAllAsTouched();
    if (!this.paymentPlan || this.paymentForm.invalid || this.saving) {
      if (this.paymentForm.invalid) {
        this.formError = 'Complete all required payment fields.';
        this.cdr.markForCheck();
      }
      return;
    }
    this.saving = true;
    this.formError = '';
    const v = this.paymentForm.getRawValue();
    this.finance
      .postPayment(
        {
          enrolment_id: this.paymentPlan.enrolment_id,
          amount: String(v.amount),
          payment_method: v.payment_method,
          reference_number: v.reference_number.trim() || null,
          allocations: [{ installment_id: v.installment_id, amount: String(v.amount) }],
          notes: v.notes.trim() || null,
        },
        this.currentIdempotencyKey,
      )
      .subscribe({
        next: (pay) => {
          this.saving = false;
          this.paymentPlan = null;
          this.notify(`Payment ${pay.payment_number} posted. Receipt ${pay.receipt?.receipt_number ?? ''} issued.`, false);
          this.loadPlans();
          this.loadReport();
        },
        error: (err) => {
          this.saving = false;
          this.formError = extractApiError(err, 'Unable to post payment.');
          this.cdr.markForCheck();
        },
      });
  }

  openAdjustment(pay: Payment): void {
    this.adjustPayment = pay;
    this.formError = '';
    this.currentIdempotencyKey = crypto.randomUUID();
    const first = pay.allocations[0];
    this.adjForm.reset({
      adjustment_type: 'refund',
      installment_id: first?.installment_id ?? '',
      amount: pay.net_amount,
      reference_number: '',
      reason: '',
    });
    this.cdr.markForCheck();
  }

  submitAdjustment(): void {
    this.adjForm.markAllAsTouched();
    if (!this.adjustPayment || this.adjForm.invalid || this.saving) {
      if (this.adjForm.invalid) {
        this.formError = 'Complete all required adjustment fields.';
        this.cdr.markForCheck();
      }
      return;
    }
    this.saving = true;
    this.formError = '';
    const v = this.adjForm.getRawValue();
    this.finance
      .postAdjustment(
        this.adjustPayment.id,
        {
          adjustment_type: v.adjustment_type,
          amount: String(v.amount),
          reason: v.reason.trim(),
          reference_number: v.reference_number.trim() || null,
          allocations: [{ installment_id: v.installment_id, amount: String(v.amount) }],
        },
        this.currentIdempotencyKey,
      )
      .subscribe({
        next: () => {
          this.saving = false;
          this.adjustPayment = null;
          this.notify('Adjustment entry posted.', false);
          this.loadPayments();
          this.loadPlans();
          this.loadReport();
        },
        error: (err) => {
          this.saving = false;
          this.formError = extractApiError(err, 'Unable to post adjustment.');
          this.cdr.markForCheck();
        },
      });
  }

  downloadReceipt(receiptId: string, receiptNumber: string): void {
    this.finance.downloadReceiptPdf(receiptId).subscribe({
      next: (blob) => triggerBlobDownload(blob, `${receiptNumber}.pdf`),
      error: (err) => this.notify(extractApiError(err, 'Unable to download receipt PDF.'), true),
    });
  }

  private notify(message: string, isError: boolean): void {
    this.feedback = message;
    this.feedbackError = isError;
    this.cdr.markForCheck();
  }
}
