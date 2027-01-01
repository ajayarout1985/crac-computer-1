import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { AcademicsService, extractApiError } from '../academics/academics.service';
import { CourseManage, StudentProfile } from '../academics/academics.types';
import { PaginationComponent } from '../academics/pagination.component';
import { AuthService } from '../auth/auth.service';
import { triggerBlobDownload } from '../finance/finance.service';
import { CertificatesService } from './certificates.service';
import {
  CertificateIssuedResponse,
  CertificateListItem,
  CertificatePreview,
  CertificateStatus,
  CertificateTemplate,
} from './certificates.types';

@Component({
  selector: 'cr-certificates-manage',
  imports: [ReactiveFormsModule, PaginationComponent],
  styleUrl: '../academics/academics.styles.scss',
  template: `
    <section class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">CERTIFICATION</p>
          <h1>Certificates</h1>
          <p class="subtitle">Manage templates, preview before issuing, generate PDFs with verification URLs, and revoke/reissue with audit trail.</p>
        </div>
        @if (tab === 'certificates') {
          <button type="button" class="btn btn-primary" (click)="openCreateCert()">+ New certificate</button>
        } @else if (isSuperAdmin) {
          <button type="button" class="btn btn-primary" (click)="openCreateTemplate()">+ New template</button>
        }
      </header>

      @if (feedback) {
        <p class="notice" [class.success]="!feedbackError" [class.error]="feedbackError" role="status">{{ feedback }}</p>
      }

      @if (lastIssued; as issued) {
        <section class="panel" style="border-color:#065f46;background:#ecfdf5;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;">
            <h2 style="margin:0;color:#065f46;">Issued: {{ issued.certificate_number }}</h2>
            <button type="button" class="btn btn-sm" (click)="lastIssued = null">Dismiss</button>
          </div>
          <p class="subtitle" style="margin-top:.4rem;">
            Save or deliver this verification link now. For security, only its SHA-256 hash is stored and it cannot be retrieved again:
          </p>
          <p style="word-break:break-all;margin:.4rem 0;"><strong>Verification URL:</strong> <a [href]="issued.verification_url" target="_blank" rel="noopener">{{ issued.verification_url }}</a></p>
          <p style="word-break:break-all;margin:.25rem 0;"><strong>Token:</strong> <code>{{ issued.verification_token }}</code></p>
        </section>
      }

      <div class="tabs" role="tablist">
        <button type="button" role="tab" class="tab-btn" [class.active]="tab === 'certificates'" (click)="tab = 'certificates'; loadCertificates()">Certificates</button>
        <button type="button" role="tab" class="tab-btn" [class.active]="tab === 'templates'" (click)="tab = 'templates'; loadTemplates()">Templates</button>
      </div>

      @if (tab === 'certificates') {
        <form class="toolbar" [formGroup]="filterForm" (ngSubmit)="applyFilters()">
          <label class="search-field">
            Search
            <input formControlName="search" type="search" placeholder="Certificate #, student, or course" />
          </label>
          <label>
            Status
            <select formControlName="status">
              <option value="">All statuses</option>
              <option value="draft">Draft</option>
              <option value="issued">Issued</option>
              <option value="revoked">Revoked</option>
            </select>
          </label>
          <button type="submit" class="btn btn-primary">Filter</button>
          <button type="button" class="btn" (click)="resetFilters()">Reset</button>
        </form>

        @if (showCertForm) {
          <section class="panel entry-modal" role="dialog" aria-modal="true" aria-label="Prepare or issue certificate">
            <h2>Prepare / Issue Certificate</h2>
            @if (formError) {
              <p class="notice error" role="alert">{{ formError }}</p>
            }
            <form [formGroup]="certForm" (ngSubmit)="submitCert(false)">
              <div class="form-grid">
                <label>
                  Student *
                  <select formControlName="student_id">
                    <option value="">Select student</option>
                    @for (s of students; track s.id) {
                      <option [value]="s.id">{{ s.admission_number }} — {{ s.full_name }}</option>
                    }
                  </select>
                </label>
                <label>
                  Course *
                  <select formControlName="course_id">
                    <option value="">Select course</option>
                    @for (c of courses; track c.id) {
                      <option [value]="c.id">{{ c.code }} — {{ c.title }}</option>
                    }
                  </select>
                </label>
                <label>
                  Template
                  <select formControlName="template_id">
                    <option value="">Default template</option>
                    @for (t of templates; track t.id) {
                      <option [value]="t.id">{{ t.name }}</option>
                    }
                  </select>
                </label>
                <label>Grade (optional)<input formControlName="grade" placeholder="e.g. A+" /></label>
                <label>Completion date<input type="date" formControlName="completion_date" /></label>
                <label>Issue date<input type="date" formControlName="issue_date" /></label>
              </div>
              <div class="form-actions">
                <button type="button" class="btn" (click)="preview()">Preview</button>
                <button type="submit" class="btn" [disabled]="saving">Save draft</button>
                <button type="button" class="btn btn-primary" [disabled]="saving" (click)="submitCert(true)">Issue now &amp; generate PDF</button>
                <button type="button" class="btn" (click)="showCertForm = false; previewData = null">Cancel</button>
              </div>
            </form>

            @if (previewData; as pv) {
              <div class="panel" style="border:2px solid #142d4e;text-align:center;">
                <p class="eyebrow">{{ pv.institute_name }}</p>
                <p style="font-size:.8rem;color:#526179;margin:0;">{{ pv.institute_address }}</p>
                <h2 style="margin:1rem 0 .4rem;color:#1d5b9e;">{{ pv.title_text }}</h2>
                <p style="font-size:1.4rem;font-weight:750;margin:.4rem 0;">{{ pv.student_name }}</p>
                <p>{{ pv.body_text }}</p>
                <p style="font-size:.85rem;color:#4b5c74;">
                  Course: <strong>{{ pv.course_name }}</strong> · Issue: {{ pv.issue_date }} · No: {{ pv.certificate_number }}
                </p>
                @if (pv.signatory_name) {
                  <p style="margin-top:1rem;font-size:.85rem;"><strong>{{ pv.signatory_name }}</strong><br />{{ pv.signatory_designation }}</p>
                }
                <p style="font-size:.75rem;color:#68778c;">Verify URL: {{ pv.verification_url_preview }}</p>
              </div>
            }
          </section>
        }

        @if (loading) {
          <p role="status">Loading certificates…</p>
        } @else {
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Certificate #</th>
                  <th>Student</th>
                  <th>Course</th>
                  <th>Issued</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                @for (c of certificates; track c.id) {
                  <tr>
                    <td><strong>{{ c.certificate_number }}</strong></td>
                    <td>{{ c.student_name }}</td>
                    <td>{{ c.course_name }}<small>{{ c.grade ? 'Grade: ' + c.grade : '' }}</small></td>
                    <td>{{ c.issue_date }}</td>
                    <td><span class="badge" [class.badge-active]="c.status === 'issued'" [class.badge-planned]="c.status === 'draft'" [class.badge-suspended]="c.status === 'revoked'">{{ c.status }}</span></td>
                    <td>
                      <div class="actions-cell">
                        @if (c.status === 'draft') {
                          <button type="button" class="btn btn-sm btn-primary" (click)="issueDraft(c)">Issue</button>
                        }
                        @if (c.has_pdf) {
                          <button type="button" class="btn btn-sm" (click)="download(c)">PDF</button>
                        }
                        @if (c.status === 'issued') {
                          <button type="button" class="btn btn-sm btn-danger" (click)="revoke(c)">Revoke</button>
                        }
                        @if (c.status !== 'draft') {
                          <button type="button" class="btn btn-sm" (click)="reissue(c)">Reissue</button>
                        }
                      </div>
                    </td>
                  </tr>
                } @empty {
                  <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No certificates created yet.</td></tr>
                }
              </tbody>
            </table>
          </div>
          <cr-pagination [page]="page" [pageSize]="pageSize" [total]="total" [totalPages]="totalPages" (pageChange)="page = $event; loadCertificates()" />
        }
      } @else {
        @if (showTemplateForm && isSuperAdmin) {
          <section class="panel entry-modal" role="dialog" aria-modal="true" [attr.aria-label]="editingTemplateId ? 'Edit certificate template' : 'Create certificate template'">
            <h2>{{ editingTemplateId ? 'Edit template' : 'Create template' }}</h2>
            @if (formError) {
              <p class="notice error" role="alert">{{ formError }}</p>
            }
            <form [formGroup]="templateForm" (ngSubmit)="saveTemplate()">
              <div class="form-grid">
                <label>Template name *<input formControlName="name" /></label>
                <label>Title text *<input formControlName="title_text" /></label>
                <label class="span-all">
                  Body text (placeholders: &#123;student_name&#125;, &#123;course_name&#125;, &#123;grade&#125;, &#123;completion_date&#125;, &#123;issue_date&#125;) *
                  <textarea formControlName="body_text" rows="3"></textarea>
                </label>
                <label>Signatory name<input formControlName="signatory_name" /></label>
                <label>Signatory designation<input formControlName="signatory_designation" /></label>
                <label class="span-all">Footer text<input formControlName="footer_text" /></label>
                <label class="checkbox-row"><input type="checkbox" formControlName="is_default" /> Default template</label>
                <label class="checkbox-row"><input type="checkbox" formControlName="is_active" /> Active</label>
              </div>
              <div class="form-actions">
                <button type="submit" class="btn btn-primary" [disabled]="saving">Save template</button>
                <button type="button" class="btn" (click)="showTemplateForm = false">Cancel</button>
              </div>
            </form>
          </section>
        }

        <div class="table-wrap">
          <table>
            <thead><tr><th>Name</th><th>Title</th><th>Signatory</th><th>Flags</th>@if (isSuperAdmin) { <th>Actions</th> }</tr></thead>
            <tbody>
              @for (t of templates; track t.id) {
                <tr>
                  <td><strong>{{ t.name }}</strong></td>
                  <td>{{ t.title_text }}</td>
                  <td>{{ t.signatory_name || '—' }}<small>{{ t.signatory_designation || '' }}</small></td>
                  <td>
                    @if (t.is_default) { <span class="badge badge-active">Default</span> }
                    @if (!t.is_active) { <span class="badge badge-archived">Inactive</span> }
                  </td>
                  @if (isSuperAdmin) {
                    <td>
                      <div class="actions-cell">
                        <button type="button" class="btn btn-sm" (click)="editTemplate(t)">Edit</button>
                        <button type="button" class="btn btn-sm btn-danger" (click)="deleteTemplate(t)">Delete</button>
                      </div>
                    </td>
                  }
                </tr>
              } @empty {
                <tr><td [attr.colspan]="isSuperAdmin ? 5 : 4" class="empty-row"><strong>No data found.</strong> No certificate templates configured yet.</td></tr>
              }
            </tbody>
          </table>
        </div>
      }
    </section>
  `,
})
export class CertificatesManageComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly certs = inject(CertificatesService);
  private readonly academics = inject(AcademicsService);
  private readonly auth = inject(AuthService);
  private readonly cdr = inject(ChangeDetectorRef);

  tab: 'certificates' | 'templates' = 'certificates';
  certificates: CertificateListItem[] = [];
  templates: CertificateTemplate[] = [];
  students: StudentProfile[] = [];
  courses: CourseManage[] = [];
  previewData: CertificatePreview | null = null;
  lastIssued: CertificateIssuedResponse | null = null;

  total = 0;
  page = 1;
  pageSize = 10;
  totalPages = 1;
  loading = true;
  saving = false;
  showCertForm = false;
  showTemplateForm = false;
  editingTemplateId: string | null = null;
  feedback = '';
  feedbackError = false;
  formError = '';

  readonly filterForm = this.fb.nonNullable.group({
    search: [''],
    status: ['' as CertificateStatus | ''],
  });

  readonly certForm = this.fb.nonNullable.group({
    student_id: ['', Validators.required],
    course_id: ['', Validators.required],
    template_id: [''],
    grade: [''],
    completion_date: [''],
    issue_date: [new Date().toISOString().slice(0, 10)],
  });

  readonly templateForm = this.fb.nonNullable.group({
    name: ['', [Validators.required, Validators.minLength(2)]],
    title_text: ['CERTIFICATE OF COMPLETION', Validators.required],
    body_text: [
      'This is to certify that {student_name} has successfully completed {course_name}.',
      [Validators.required, Validators.minLength(10)],
    ],
    signatory_name: [''],
    signatory_designation: [''],
    footer_text: [''],
    is_default: [false],
    is_active: [true],
  });

  get isSuperAdmin(): boolean {
    return this.auth.currentUser?.role === 'super_admin';
  }

  ngOnInit(): void {
    this.loadCertificates();
    this.loadTemplates();
  }

  loadCertificates(): void {
    this.loading = true;
    const f = this.filterForm.getRawValue();
    this.certs
      .listCertificates({
        search: f.search,
        status: f.status,
        page: this.page,
        page_size: this.pageSize,
      })
      .subscribe({
        next: (res) => {
          this.certificates = res.items;
          this.total = res.total;
          this.totalPages = res.total_pages;
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loading = false;
          this.notify(extractApiError(err, 'Unable to load certificates.'), true);
        },
      });
  }

  loadTemplates(): void {
    this.certs.listTemplates().subscribe({
      next: (rows) => {
        this.templates = rows;
        this.cdr.markForCheck();
      },
    });
  }

  applyFilters(): void {
    this.page = 1;
    this.loadCertificates();
  }

  resetFilters(): void {
    this.filterForm.reset({ search: '', status: '' });
    this.page = 1;
    this.loadCertificates();
  }

  openCreateCert(): void {
    this.previewData = null;
    this.formError = '';
    this.academics.listStudents({ page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.students = res.items;
        this.cdr.markForCheck();
      },
    });
    this.academics.listCourses({ page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.courses = res.items;
        this.cdr.markForCheck();
      },
    });
    this.showCertForm = true;
  }

  private certPayload(issueImmediately: boolean) {
    const v = this.certForm.getRawValue();
    return {
      student_id: v.student_id,
      course_id: v.course_id || null,
      template_id: v.template_id || null,
      grade: v.grade.trim() || null,
      completion_date: v.completion_date || null,
      issue_date: v.issue_date || null,
      issue_immediately: issueImmediately,
    };
  }

  preview(): void {
    if (this.certForm.invalid) {
      this.formError = 'Select a student and course to preview.';
      this.cdr.markForCheck();
      return;
    }
    this.formError = '';
    this.certs.previewCertificate(this.certPayload(false)).subscribe({
      next: (pv) => {
        this.previewData = pv;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.formError = extractApiError(err, 'Unable to preview certificate.');
        this.cdr.markForCheck();
      },
    });
  }

  submitCert(issueImmediately: boolean): void {
    this.certForm.markAllAsTouched();
    if (this.certForm.invalid || this.saving) {
      if (this.certForm.invalid) {
        this.formError = 'Select a student and course, then complete the required certificate fields.';
        this.cdr.markForCheck();
      }
      return;
    }
    this.saving = true;
    this.formError = '';
    this.certs.createCertificate(this.certPayload(issueImmediately)).subscribe({
      next: (res) => {
        this.saving = false;
        this.showCertForm = false;
        this.previewData = null;
        if ('verification_url' in res) {
          this.lastIssued = res;
          this.notify(`Certificate ${res.certificate_number} issued.`, false);
        } else {
          this.notify(`Draft ${res.certificate_number} created.`, false);
        }
        this.loadCertificates();
      },
      error: (err) => {
        this.saving = false;
        this.formError = extractApiError(err, 'Unable to create certificate.');
        this.cdr.markForCheck();
      },
    });
  }

  issueDraft(c: CertificateListItem): void {
    if (!confirm(`Issue certificate ${c.certificate_number}? Issued certificates cannot be edited silently.`)) {
      return;
    }
    this.certs.issueDraft(c.id).subscribe({
      next: (res) => {
        this.lastIssued = res;
        this.notify(`Certificate ${res.certificate_number} issued.`, false);
        this.loadCertificates();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to issue certificate.'), true),
    });
  }

  revoke(c: CertificateListItem): void {
    const reason = prompt(`Enter reason to revoke ${c.certificate_number} (min 5 chars):`);
    if (!reason || reason.trim().length < 5) return;
    this.certs.revokeCertificate(c.id, reason.trim()).subscribe({
      next: () => {
        this.notify(`Certificate ${c.certificate_number} revoked.`, false);
        this.loadCertificates();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to revoke certificate.'), true),
    });
  }

  reissue(c: CertificateListItem): void {
    const reason = prompt(`Enter reason to reissue ${c.certificate_number} (min 5 chars):`);
    if (!reason || reason.trim().length < 5) return;
    const grade = prompt('Optional updated grade (leave blank to keep current):');
    this.certs
      .reissueCertificate(c.id, {
        reason: reason.trim(),
        grade: grade?.trim() || null,
      })
      .subscribe({
        next: (res) => {
          this.lastIssued = res;
          this.notify(`Reissued as ${res.certificate_number}.`, false);
          this.loadCertificates();
        },
        error: (err) => this.notify(extractApiError(err, 'Unable to reissue certificate.'), true),
      });
  }

  download(c: CertificateListItem): void {
    this.certs.downloadPdf(c.id).subscribe({
      next: (blob) => triggerBlobDownload(blob, `${c.certificate_number}.pdf`),
      error: (err) => this.notify(extractApiError(err, 'Unable to download PDF.'), true),
    });
  }

  openCreateTemplate(): void {
    this.editingTemplateId = null;
    this.formError = '';
    this.templateForm.reset({
      name: '',
      title_text: 'CERTIFICATE OF COMPLETION',
      body_text:
        'This is to certify that {student_name} has successfully completed {course_name}.',
      signatory_name: '',
      signatory_designation: '',
      footer_text: '',
      is_default: false,
      is_active: true,
    });
    this.showTemplateForm = true;
  }

  editTemplate(t: CertificateTemplate): void {
    this.editingTemplateId = t.id;
    this.formError = '';
    this.templateForm.reset({
      name: t.name,
      title_text: t.title_text,
      body_text: t.body_text,
      signatory_name: t.signatory_name ?? '',
      signatory_designation: t.signatory_designation ?? '',
      footer_text: t.footer_text ?? '',
      is_default: t.is_default,
      is_active: t.is_active,
    });
    this.showTemplateForm = true;
  }

  saveTemplate(): void {
    this.templateForm.markAllAsTouched();
    if (this.templateForm.invalid || this.saving) {
      if (this.templateForm.invalid) {
        this.formError = 'Complete the required certificate template fields.';
        this.cdr.markForCheck();
      }
      return;
    }
    this.saving = true;
    this.formError = '';
    const v = this.templateForm.getRawValue();
    const payload = {
      name: v.name.trim(),
      title_text: v.title_text.trim(),
      body_text: v.body_text.trim(),
      signatory_name: v.signatory_name.trim() || null,
      signatory_designation: v.signatory_designation.trim() || null,
      footer_text: v.footer_text.trim() || null,
      is_default: v.is_default,
      is_active: v.is_active,
    };
    const req = this.editingTemplateId
      ? this.certs.updateTemplate(this.editingTemplateId, payload)
      : this.certs.createTemplate(payload);
    req.subscribe({
      next: () => {
        this.saving = false;
        this.showTemplateForm = false;
        this.notify('Template saved.', false);
        this.loadTemplates();
      },
      error: (err) => {
        this.saving = false;
        this.formError = extractApiError(err, 'Unable to save template.');
        this.cdr.markForCheck();
      },
    });
  }

  deleteTemplate(t: CertificateTemplate): void {
    if (!confirm(`Delete unused template "${t.name}"?`)) return;
    this.certs.deleteTemplate(t.id).subscribe({
      next: () => {
        this.notify('Template deleted.', false);
        this.loadTemplates();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to delete template.'), true),
    });
  }

  private notify(message: string, isError: boolean): void {
    this.feedback = message;
    this.feedbackError = isError;
    this.cdr.markForCheck();
  }
}
