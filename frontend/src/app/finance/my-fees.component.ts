import { DatePipe } from '@angular/common';
import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { extractApiError } from '../academics/academics.service';
import { FinanceService, triggerBlobDownload } from './finance.service';
import { StudentFeeSummary } from './finance.types';

@Component({
  selector: 'cr-my-fees',
  imports: [DatePipe],
  styleUrl: '../academics/academics.styles.scss',
  template: `
    <section class="page">
      <p class="eyebrow">STUDENT FEE PORTAL</p>
      <h1>My Fees &amp; Receipts</h1>
      <p class="subtitle">View your enrolled course fees, installment schedules, posted payments, and download receipts.</p>

      @if (loading) {
        <p role="status">Loading your fee summary…</p>
      } @else if (loadError) {
        <div class="notice error" role="alert">{{ loadError }}</div>
      } @else if (summary; as s) {
        <div class="detail-grid" style="margin-top:1.25rem;">
          <div class="panel" style="margin-top:0;">
            <dt style="font-size:.75rem;color:#68778c;font-weight:700;">TOTAL NET PAYABLE</dt>
            <dd style="margin:.3rem 0 0;font-size:1.45rem;font-weight:750;color:#142d4e;">{{ s.currency }} {{ s.total_net_payable }}</dd>
            @if (s.total_discount !== '0.00') {
              <small style="color:#68778c;">After {{ s.currency }} {{ s.total_discount }} discount</small>
            }
          </div>
          <div class="panel" style="margin-top:0;">
            <dt style="font-size:.75rem;color:#68778c;font-weight:700;">NET PAID</dt>
            <dd style="margin:.3rem 0 0;font-size:1.45rem;font-weight:750;color:#065f46;">{{ s.currency }} {{ s.total_net_collected }}</dd>
          </div>
          <div class="panel" style="margin-top:0;">
            <dt style="font-size:.75rem;color:#68778c;font-weight:700;">OUTSTANDING BALANCE</dt>
            <dd style="margin:.3rem 0 0;font-size:1.45rem;font-weight:750;color:#b42318;">{{ s.currency }} {{ s.total_outstanding }}</dd>
          </div>
        </div>

        @for (plan of s.fee_plans; track plan.id) {
          <section class="panel">
            <h2>{{ plan.course_title }} <small style="font-weight:500;color:#68778c;">({{ plan.batch_code }})</small></h2>
            <p class="subtitle">
              Net payable: <strong>{{ plan.currency }} {{ plan.net_payable }}</strong> ·
              Paid: <strong>{{ plan.currency }} {{ plan.net_collected }}</strong> ·
              Outstanding: <strong>{{ plan.currency }} {{ plan.outstanding_balance }}</strong>
            </p>
            <div class="table-wrap">
              <table>
                <thead><tr><th>#</th><th>Label</th><th>Due Date</th><th>Amount</th><th>Paid</th><th>Remaining</th><th>Status</th></tr></thead>
                <tbody>
                  @for (i of plan.installments; track i.id) {
                    <tr>
                      <td>{{ i.sequence }}</td>
                      <td>{{ i.label }}</td>
                      <td>{{ i.due_date }}</td>
                      <td>{{ plan.currency }} {{ i.amount }}</td>
                      <td>{{ plan.currency }} {{ i.net_paid_amount }}</td>
                      <td><strong>{{ plan.currency }} {{ i.remaining_amount }}</strong></td>
                      <td>
                        <span [class]="'badge badge-' + i.status">{{ i.status }}</span>
                        @if (i.is_overdue) {
                          <small><span class="badge badge-suspended">Overdue</span></small>
                        }
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </section>
        } @empty {
          <section class="panel"><strong>No data found.</strong> No fee plans have been assigned yet.</section>
        }

        <section class="panel">
          <h2>Payment History &amp; Receipts</h2>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Receipt / Payment #</th><th>Course</th><th>Method</th><th>Amount</th><th>Date</th><th>Download</th></tr></thead>
              <tbody>
                @for (p of s.payments; track p.id) {
                  <tr>
                    <td><strong>{{ p.receipt?.receipt_number || '—' }}</strong><small>{{ p.payment_number }}</small></td>
                    <td>{{ p.course_title }}<small>{{ p.batch_code }}</small></td>
                    <td>{{ p.payment_method }}<small>{{ p.reference_number || '—' }}</small></td>
                    <td>{{ p.currency }} {{ p.amount }}</td>
                    <td>{{ p.paid_at | date: 'medium' }}</td>
                    <td>
                      @if (p.receipt) {
                        <button type="button" class="btn btn-sm btn-primary" (click)="download(p.receipt!.id, p.receipt!.receipt_number)">PDF Receipt</button>
                      }
                    </td>
                  </tr>
                } @empty {
                  <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No payments recorded yet.</td></tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      }
    </section>
  `,
})
export class MyFeesComponent implements OnInit {
  private readonly finance = inject(FinanceService);
  private readonly cdr = inject(ChangeDetectorRef);

  summary: StudentFeeSummary | null = null;
  loading = true;
  loadError = '';

  ngOnInit(): void {
    this.finance.getMyFeeSummary().subscribe({
      next: (s) => {
        this.summary = s;
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.loadError = extractApiError(err, 'Unable to load your fee summary.');
        this.loading = false;
        this.cdr.markForCheck();
      },
    });
  }

  download(receiptId: string, receiptNumber: string): void {
    this.finance.downloadReceiptPdf(receiptId).subscribe({
      next: (blob) => triggerBlobDownload(blob, `${receiptNumber}.pdf`),
      error: (err) => {
        this.loadError = extractApiError(err, 'Unable to download receipt PDF.');
        this.cdr.markForCheck();
      },
    });
  }
}
