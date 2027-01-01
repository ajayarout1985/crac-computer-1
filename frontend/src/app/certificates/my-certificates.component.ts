import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { extractApiError } from '../academics/academics.service';
import { triggerBlobDownload } from '../finance/finance.service';
import { CertificatesService } from './certificates.service';
import { CertificateListItem } from './certificates.types';

@Component({
  selector: 'cr-my-certificates',
  styleUrl: '../academics/academics.styles.scss',
  template: `
    <section class="page">
      <p class="eyebrow">STUDENT PORTAL</p>
      <h1>My Certificates</h1>
      <p class="subtitle">Download official certificates issued to your student profile.</p>

      @if (loading) {
        <p role="status">Loading certificates…</p>
      } @else if (loadError) {
        <div class="notice error" role="alert">{{ loadError }}</div>
      } @else {
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Certificate #</th><th>Course</th><th>Grade</th><th>Issue Date</th><th>Download</th></tr>
            </thead>
            <tbody>
              @for (c of certificates; track c.id) {
                <tr>
                  <td><strong>{{ c.certificate_number }}</strong></td>
                  <td>{{ c.course_name }}</td>
                  <td>{{ c.grade || '—' }}</td>
                  <td>{{ c.issue_date }}</td>
                  <td>
                    @if (c.has_pdf) {
                      <button type="button" class="btn btn-sm btn-primary" (click)="download(c)">Download PDF</button>
                    }
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="5" class="empty-row"><strong>No data found.</strong> No certificates have been issued to you yet.</td></tr>
              }
            </tbody>
          </table>
        </div>
      }
    </section>
  `,
})
export class MyCertificatesComponent implements OnInit {
  private readonly certs = inject(CertificatesService);
  private readonly cdr = inject(ChangeDetectorRef);

  certificates: CertificateListItem[] = [];
  loading = true;
  loadError = '';

  ngOnInit(): void {
    this.certs.listMyCertificates().subscribe({
      next: (rows) => {
        this.certificates = rows;
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.loadError = extractApiError(err, 'Unable to load your certificates.');
        this.loading = false;
        this.cdr.markForCheck();
      },
    });
  }

  download(c: CertificateListItem): void {
    this.certs.downloadPdf(c.id).subscribe({
      next: (blob) => triggerBlobDownload(blob, `${c.certificate_number}.pdf`),
      error: (err) => {
        this.loadError = extractApiError(err, 'Unable to download certificate PDF.');
        this.cdr.markForCheck();
      },
    });
  }
}
