import { DatePipe } from '@angular/common';
import { ChangeDetectorRef, Component, inject, OnInit } from '@angular/core';
import { AuditLogEntry, ManagementService } from './management.service';

@Component({
  selector: 'cr-audit-log',
  imports: [DatePipe],
  template: `
    <section class="page">
      <p class="eyebrow">GOVERNANCE</p>
      <h1>Audit log</h1>
      <p class="intro">Review recorded institute profile and account-management changes.</p>

      @if (loading) {
        <p role="status">Loading audit records…</p>
      } @else if (errorMessage) {
        <div class="state error" role="alert">
          <strong>Audit records could not be loaded.</strong>
          <p>{{ errorMessage }}</p>
          <button type="button" (click)="load()">Try again</button>
        </div>
      } @else if (entries.length === 0) {
        <div class="state empty">
          <strong>No data found.</strong>
          <p>Changes recorded by the management application will appear here.</p>
        </div>
      } @else {
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th scope="col">Event</th><th scope="col">Area</th><th scope="col">Time</th></tr>
            </thead>
            <tbody>
              @for (entry of entries; track entry.id) {
                <tr>
                  <td>
                    <strong>{{ entry.summary }}</strong>
                    <small>{{ entry.action }}</small>
                  </td>
                  <td>{{ entry.entity_type.replace('_', ' ') }}</td>
                  <td><time [attr.datetime]="entry.occurred_at">{{ entry.occurred_at | date: 'medium' }}</time></td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      }
    </section>
  `,
  styles: `
    :host { display: block; }
    .page { max-width: 76rem; margin: 0 auto; }
    h1 { margin: .35rem 0; color: #142d4e; font-size: clamp(1.8rem, 3vw, 2.4rem); }
    .eyebrow { color: #1d5b9e; font-size: .75rem; font-weight: 750; letter-spacing: .12em; }
    .intro { color: #526179; line-height: 1.5; }
    .state { margin-top: 1.5rem; padding: 1.2rem; border: 1px solid #dfe7f0; border-radius: .65rem; background: #fff; }
    .state p { color: #526179; }
    .error { color: #a32626; background: #fff7f7; }
    .empty { color: #34445c; }
    button { min-height: 2.5rem; padding: .5rem .85rem; border: 0; border-radius: .4rem; color: #fff; background: #174f87; font-weight: 700; cursor: pointer; }
    .table-wrap { margin-top: 1.5rem; overflow-x: auto; border: 1px solid #dfe7f0; border-radius: .65rem; background: #fff; }
    table { width: 100%; border-collapse: collapse; text-align: left; }
    th, td { padding: .9rem 1rem; border-bottom: 1px solid #edf1f5; white-space: nowrap; }
    th { color: #526179; background: #f7f9fc; font-size: .78rem; letter-spacing: .04em; text-transform: uppercase; }
    td:first-child { white-space: normal; }
    td strong, td small { display: block; }
    td strong { color: #263b56; }
    td small { margin-top: .25rem; color: #68778c; }
    td time { color: #526179; }
  `,
})
export class AuditLogComponent implements OnInit {
  private readonly management = inject(ManagementService);
  private readonly cdr = inject(ChangeDetectorRef);

  entries: AuditLogEntry[] = [];
  loading = true;
  errorMessage = '';

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.errorMessage = '';
    this.management.getAuditLog().subscribe({
      next: (entries) => {
        this.entries = entries;
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: () => {
        this.errorMessage = 'Check your connection and try again.';
        this.loading = false;
        this.cdr.markForCheck();
      },
    });
  }
}
