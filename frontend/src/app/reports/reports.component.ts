import { DatePipe } from '@angular/common';
import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { AcademicsService, extractApiError } from '../academics/academics.service';
import { StudentProfile } from '../academics/academics.types';
import { triggerBlobDownload } from '../finance/finance.service';
import { ReportsService } from './reports.service';
import {
  AdjustmentsReport,
  CourseCollectionsReport,
  DailyCollectionsReport,
  DiscountsReport,
  OutstandingReport,
  PaymentMethodSummaryReport,
  ReportTab,
  StudentLedgerReport,
} from './reports.types';

@Component({
  selector: 'cr-reports',
  imports: [ReactiveFormsModule, DatePipe],
  styleUrl: '../academics/academics.styles.scss',
  template: `
    <section class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">FINANCE &amp; ANALYTICS</p>
          <h1>Financial Reports</h1>
          <p class="subtitle">Reconciled UTC-bounded collection reports, ledgers, dues, adjustments, and CSV/PDF exports.</p>
        </div>
        <div class="actions-cell">
          <button type="button" class="btn" [disabled]="tab === 'student-ledger' && !filterForm.controls.student_id.value" (click)="download('csv')">Export CSV</button>
          <button type="button" class="btn btn-primary" [disabled]="tab === 'student-ledger' && !filterForm.controls.student_id.value" (click)="download('pdf')">Export PDF</button>
        </div>
      </header>

      @if (errorMessage) {
        <p class="notice error" role="alert">{{ errorMessage }}</p>
      }

      <div class="tabs" role="tablist">
        @for (t of tabs; track t.key) {
          <button type="button" role="tab" class="tab-btn" [class.active]="tab === t.key" (click)="selectTab(t.key)">
            {{ t.label }}
          </button>
        }
      </div>

      <form class="toolbar" [formGroup]="filterForm" (ngSubmit)="load()">
        @if (tab === 'outstanding') {
          <label>As of date<input type="date" formControlName="as_of_date" /></label>
          <label class="checkbox-row"><input type="checkbox" formControlName="overdue_only" /> Overdue only</label>
        } @else if (tab === 'student-ledger') {
          <label class="search-field">
            Student
            <select formControlName="student_id">
              <option value="">Select student</option>
              @for (s of students; track s.id) {
                <option [value]="s.id">{{ s.admission_number }} — {{ s.full_name }}</option>
              }
            </select>
          </label>
        } @else {
          <label>From (UTC)<input type="date" formControlName="date_from" /></label>
          <label>To (UTC)<input type="date" formControlName="date_to" /></label>
        }
        <button type="submit" class="btn btn-primary">Apply</button>
      </form>

      @if (loading) {
        <p role="status">Loading report…</p>
      } @else {
        @switch (tab) {
          @case ('collections') {
            @if (daily; as rep) {
              <p class="notice" [class.success]="rep.totals.is_reconciled" [class.error]="!rep.totals.is_reconciled">
                Gross: <strong>{{ rep.totals.currency }} {{ rep.totals.gross_collections }}</strong> ·
                Adjustments: <strong>{{ rep.totals.currency }} {{ rep.totals.total_adjustments }}</strong> ·
                Net: <strong>{{ rep.totals.currency }} {{ rep.totals.net_collections }}</strong> ·
                Reconciled with ledger: <strong>{{ rep.totals.is_reconciled ? 'Yes' : 'Mismatch' }}</strong>
              </p>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Date</th><th>Payments</th><th>Gross</th><th>Adjustments</th><th>Refund/Rev</th><th>Net</th></tr></thead>
                  <tbody>
                    @for (r of rep.rows; track r.date) {
                      <tr>
                        <td><strong>{{ r.date }}</strong></td>
                        <td>{{ r.payment_count }}</td>
                        <td>{{ rep.totals.currency }} {{ r.gross_amount }}</td>
                        <td>{{ r.adjustment_count }}</td>
                        <td>{{ rep.totals.currency }} {{ r.adjustment_amount }}</td>
                        <td><strong>{{ rep.totals.currency }} {{ r.net_amount }}</strong></td>
                      </tr>
                    } @empty {
                      <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No collections in this date range.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            }
          }
          @case ('payment-methods') {
            @if (methods; as rep) {
              <p class="notice success">Net Total: <strong>{{ rep.totals.currency }} {{ rep.totals.net_collections }}</strong> (Reconciled: {{ rep.totals.is_reconciled ? 'Yes' : 'No' }})</p>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Method</th><th>Payments</th><th>Gross</th><th>Adjustments</th><th>Net</th></tr></thead>
                  <tbody>
                    @for (r of rep.rows; track r.payment_method) {
                      <tr>
                        <td><strong>{{ r.payment_method }}</strong></td>
                        <td>{{ r.payment_count }}</td>
                        <td>{{ rep.totals.currency }} {{ r.gross_amount }}</td>
                        <td>{{ rep.totals.currency }} {{ r.adjustment_amount }}</td>
                        <td><strong>{{ rep.totals.currency }} {{ r.net_amount }}</strong></td>
                      </tr>
                    } @empty {
                      <tr><td colspan="5" class="empty-row"><strong>No data found.</strong></td></tr>
                    }
                  </tbody>
                </table>
              </div>
            }
          }
          @case ('courses') {
            @if (courses; as rep) {
              <p class="notice success">Net Total: <strong>{{ rep.totals.currency }} {{ rep.totals.net_collections }}</strong> (Reconciled: {{ rep.totals.is_reconciled ? 'Yes' : 'No' }})</p>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Course</th><th>Payments</th><th>Gross</th><th>Adjustments</th><th>Net</th></tr></thead>
                  <tbody>
                    @for (r of rep.rows; track r.course_id) {
                      <tr>
                        <td><strong>{{ r.course_title }}</strong><small>{{ r.course_code }}</small></td>
                        <td>{{ r.payment_count }}</td>
                        <td>{{ rep.totals.currency }} {{ r.gross_amount }}</td>
                        <td>{{ rep.totals.currency }} {{ r.adjustment_amount }}</td>
                        <td><strong>{{ rep.totals.currency }} {{ r.net_amount }}</strong></td>
                      </tr>
                    } @empty {
                      <tr><td colspan="5" class="empty-row"><strong>No data found.</strong></td></tr>
                    }
                  </tbody>
                </table>
              </div>
            }
          }
          @case ('outstanding') {
            @if (outstanding; as rep) {
              <p class="notice warning">
                Total Outstanding: <strong>{{ rep.currency }} {{ rep.total_outstanding_amount }}</strong> ·
                Overdue: <strong>{{ rep.currency }} {{ rep.total_overdue_amount }}</strong> ({{ rep.overdue_count }} installment(s))
              </p>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Student</th><th>Course / Batch</th><th>Inst #</th><th>Due Date</th><th>Remaining</th><th>Overdue</th></tr></thead>
                  <tbody>
                    @for (r of rep.rows; track r.fee_plan_id + '-' + r.installment_sequence) {
                      <tr>
                        <td><strong>{{ r.student_name }}</strong><small>{{ r.admission_number }}</small></td>
                        <td>{{ r.course_title }}<small>{{ r.batch_code }}</small></td>
                        <td>#{{ r.installment_sequence }}</td>
                        <td>{{ r.due_date }}</td>
                        <td><strong>{{ rep.currency }} {{ r.remaining_amount }}</strong></td>
                        <td>@if (r.is_overdue) { <span class="badge badge-suspended">{{ r.days_overdue }}d overdue</span> } @else { Upcoming }</td>
                      </tr>
                    } @empty {
                      <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No outstanding installments.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            }
          }
          @case ('adjustments') {
            @if (adjustments; as rep) {
              <p class="notice">Total Adjustments: <strong>{{ rep.currency }} {{ rep.total_amount }}</strong> ({{ rep.count }} entries)</p>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Adj #</th><th>Type</th><th>Date</th><th>Student</th><th>Orig Pay #</th><th>Amount</th><th>Reason</th></tr></thead>
                  <tbody>
                    @for (r of rep.rows; track r.adjustment_id) {
                      <tr>
                        <td><strong>{{ r.adjustment_number }}</strong></td>
                        <td>{{ r.adjustment_type }}</td>
                        <td>{{ r.occurred_at | date: 'medium' }}</td>
                        <td>{{ r.student_name }}<small>{{ r.admission_number }}</small></td>
                        <td>{{ r.original_payment_number }}</td>
                        <td><strong>{{ rep.currency }} {{ r.amount }}</strong></td>
                        <td>{{ r.reason }}</td>
                      </tr>
                    } @empty {
                      <tr><td colspan="7" class="empty-row"><strong>No data found.</strong> No refunds or reversals in this period.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            }
          }
          @case ('discounts') {
            @if (discounts; as rep) {
              <p class="notice">Total Discounts: <strong>{{ rep.currency }} {{ rep.total_discount_amount }}</strong> ({{ rep.count }} plans)</p>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Student</th><th>Course / Batch</th><th>Gross</th><th>Discount</th><th>Net Payable</th><th>Reason</th></tr></thead>
                  <tbody>
                    @for (r of rep.rows; track r.fee_plan_id) {
                      <tr>
                        <td><strong>{{ r.student_name }}</strong><small>{{ r.admission_number }}</small></td>
                        <td>{{ r.course_title }}<small>{{ r.batch_code }}</small></td>
                        <td>{{ rep.currency }} {{ r.gross_fee }}</td>
                        <td><strong>{{ rep.currency }} {{ r.discount_amount }}</strong></td>
                        <td>{{ rep.currency }} {{ r.net_payable }}</td>
                        <td>{{ r.discount_reason || '—' }}</td>
                      </tr>
                    } @empty {
                      <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No discounts in this period.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            }
          }
          @case ('student-ledger') {
            @if (ledger; as rep) {
              <p class="notice success">
                {{ rep.admission_number }} {{ rep.full_name }} — Net Payable: <strong>{{ rep.currency }} {{ rep.total_net_payable }}</strong> ·
                Net Collected: <strong>{{ rep.currency }} {{ rep.net_collected }}</strong> ·
                Outstanding: <strong>{{ rep.currency }} {{ rep.outstanding_balance }}</strong>
              </p>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Date</th><th>Type</th><th>Ref #</th><th>Batch</th><th>Method</th><th>Payment</th><th>Adjustment</th><th>Running Net</th></tr></thead>
                  <tbody>
                    @for (e of rep.entries; track e.reference_number) {
                      <tr>
                        <td>{{ e.occurred_at | date: 'medium' }}</td>
                        <td>{{ e.entry_type }}</td>
                        <td><strong>{{ e.reference_number }}</strong><small>{{ e.receipt_number || '' }}</small></td>
                        <td>{{ e.batch_code }}</td>
                        <td>{{ e.payment_method || '—' }}</td>
                        <td>{{ rep.currency }} {{ e.credit_payment }}</td>
                        <td>{{ rep.currency }} {{ e.debit_adjustment }}</td>
                        <td><strong>{{ rep.currency }} {{ e.running_net_collected }}</strong></td>
                      </tr>
                    } @empty {
                      <tr><td colspan="8" class="empty-row"><strong>No data found.</strong> No ledger entries for this student.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            } @else {
              <section class="panel"><strong>No data found.</strong> Select a student and click Apply to load their ledger.</section>
            }
          }
        }
      }
    </section>
  `,
})
export class ReportsComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly reports = inject(ReportsService);
  private readonly academics = inject(AcademicsService);
  private readonly cdr = inject(ChangeDetectorRef);

  readonly tabs: { key: ReportTab; label: string }[] = [
    { key: 'collections', label: 'Daily Collections' },
    { key: 'payment-methods', label: 'Payment Methods' },
    { key: 'courses', label: 'Course-wise' },
    { key: 'outstanding', label: 'Outstanding / Overdue' },
    { key: 'adjustments', label: 'Refunds & Reversals' },
    { key: 'discounts', label: 'Discounts' },
    { key: 'student-ledger', label: 'Student Ledger' },
  ];

  tab: ReportTab = 'collections';
  loading = false;
  errorMessage = '';
  students: StudentProfile[] = [];

  daily: DailyCollectionsReport | null = null;
  methods: PaymentMethodSummaryReport | null = null;
  courses: CourseCollectionsReport | null = null;
  outstanding: OutstandingReport | null = null;
  adjustments: AdjustmentsReport | null = null;
  discounts: DiscountsReport | null = null;
  ledger: StudentLedgerReport | null = null;

  readonly filterForm = this.fb.nonNullable.group({
    date_from: [this.monthStart()],
    date_to: [this.today()],
    as_of_date: [this.today()],
    overdue_only: [false],
    student_id: [''],
  });

  ngOnInit(): void {
    this.academics.listStudents({ page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.students = res.items;
        this.cdr.markForCheck();
      },
    });
    this.load();
  }

  selectTab(next: ReportTab): void {
    this.tab = next;
    this.errorMessage = '';
    this.load();
  }

  load(): void {
    const f = this.filterForm.getRawValue();
    this.errorMessage = '';
    if (this.tab === 'student-ledger' && !f.student_id) {
      this.ledger = null;
      this.cdr.markForCheck();
      return;
    }
    this.loading = true;
    const onErr = (err: unknown) => {
      this.errorMessage = extractApiError(err, 'Unable to load report.');
      this.loading = false;
      this.cdr.markForCheck();
    };
    const done = () => {
      this.loading = false;
      this.cdr.markForCheck();
    };

    switch (this.tab) {
      case 'collections':
        this.reports.getDailyCollections(f.date_from, f.date_to).subscribe({ next: (r) => { this.daily = r; done(); }, error: onErr });
        break;
      case 'payment-methods':
        this.reports.getPaymentMethods(f.date_from, f.date_to).subscribe({ next: (r) => { this.methods = r; done(); }, error: onErr });
        break;
      case 'courses':
        this.reports.getCourseCollections(f.date_from, f.date_to).subscribe({ next: (r) => { this.courses = r; done(); }, error: onErr });
        break;
      case 'outstanding':
        this.reports.getOutstanding(f.as_of_date, f.overdue_only).subscribe({ next: (r) => { this.outstanding = r; done(); }, error: onErr });
        break;
      case 'adjustments':
        this.reports.getAdjustments(f.date_from, f.date_to).subscribe({ next: (r) => { this.adjustments = r; done(); }, error: onErr });
        break;
      case 'discounts':
        this.reports.getDiscounts(f.date_from, f.date_to).subscribe({ next: (r) => { this.discounts = r; done(); }, error: onErr });
        break;
      case 'student-ledger':
        this.reports.getStudentLedger(f.student_id).subscribe({ next: (r) => { this.ledger = r; done(); }, error: onErr });
        break;
    }
  }

  download(format: 'csv' | 'pdf'): void {
    const f = this.filterForm.getRawValue();
    this.reports
      .exportReport(this.tab, format, {
        dateFrom: f.date_from,
        dateTo: f.date_to,
        asOfDate: f.as_of_date,
        overdueOnly: f.overdue_only,
        studentId: f.student_id || undefined,
      })
      .subscribe({
        next: (blob) => triggerBlobDownload(blob, `crac-${this.tab}.${format}`),
        error: (err) => {
          this.errorMessage = extractApiError(err, 'Unable to export report.');
          this.cdr.markForCheck();
        },
      });
  }

  private today(): string {
    return new Date().toISOString().slice(0, 10);
  }

  private monthStart(): string {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-01`;
  }
}
