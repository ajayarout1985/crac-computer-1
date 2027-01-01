import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { AuthService } from '../auth/auth.service';
import { AcademicsService, extractApiError } from './academics.service';
import {
  Batch,
  StudentProfile,
  StudentStatus,
  StudentSummary,
} from './academics.types';
import { PaginationComponent } from './pagination.component';

@Component({
  selector: 'cr-students-manage',
  imports: [ReactiveFormsModule, RouterLink, PaginationComponent],
  styleUrl: './academics.styles.scss',
  template: `
    <section class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">ADMISSIONS &amp; STUDENTS</p>
          <h1>Students</h1>
          <p class="subtitle">Register students, search profiles, filter statuses, and prevent duplicate admissions.</p>
        </div>
        @if (canRegister) {
          <button type="button" class="btn btn-primary" (click)="openCreate()">+ Register student</button>
        }
      </header>

      @if (feedback) {
        <p class="notice" [class.success]="!feedbackError" [class.error]="feedbackError" role="status">
          {{ feedback }}
        </p>
      }

      <form class="toolbar" [formGroup]="filterForm" (ngSubmit)="applyFilters()">
        <label class="search-field">
          Search
          <input formControlName="search" type="search" placeholder="Admission #, name, phone, or email" />
        </label>
        <label>
          Status
          <select formControlName="status">
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="completed">Completed</option>
            <option value="discontinued">Discontinued</option>
            <option value="suspended">Suspended</option>
          </select>
        </label>
        <label>
          Batch
          <select formControlName="batch_id">
            <option value="">All batches</option>
            @for (b of batchOptions; track b.id) {
              <option [value]="b.id">{{ b.code }} — {{ b.name }}</option>
            }
          </select>
        </label>
        <label>
          Records
          <select formControlName="archived">
            <option value="false">Active records</option>
            <option value="true">Archived only</option>
            <option value="all">All records</option>
          </select>
        </label>
        <button type="submit" class="btn btn-primary">Filter</button>
        <button type="button" class="btn" (click)="resetFilters()">Reset</button>
      </form>

      @if (showForm) {
        <section class="panel entry-modal" role="dialog" aria-modal="true" aria-labelledby="student-form-heading">
          <h2 id="student-form-heading">Register new student</h2>
          @if (formError) {
            <p class="notice error" role="alert">{{ formError }}</p>
          }
          @if (duplicateMatches.length > 0) {
            <div class="notice warning" role="alert">
              <strong>Possible duplicate admission detected:</strong>
              <ul style="margin:0.4rem 0 0 1.2rem;">
                @for (m of duplicateMatches; track m.id) {
                  <li>{{ m.admission_number }} — {{ m.full_name }} ({{ m.phone }})</li>
                }
              </ul>
              @if (isAdmin) {
                <p style="margin:0.5rem 0 0;">As an administrator, you may authorize an override with a reason below (recorded in the audit log).</p>
              }
            </div>
          }
          <form [formGroup]="form" (ngSubmit)="register()">
            <div class="form-grid">
              <label>
                Admission number
                <input formControlName="admission_number" placeholder="Generated automatically on save" readonly />
              </label>
              <label>
                Full name *
                <input formControlName="full_name" (blur)="checkDuplicates()" />
              </label>
              <label>
                Phone *
                <input formControlName="phone" type="tel" (blur)="checkDuplicates()" />
              </label>
              <label>
                Alternate phone
                <input formControlName="alternate_phone" type="tel" />
              </label>
              <label>
                Guardian name
                <input formControlName="guardian_name" />
              </label>
              <label>
                Date of birth
                <input type="date" formControlName="date_of_birth" />
              </label>
              <label>
                Email
                <input type="email" formControlName="email" />
              </label>
              <label>
                Joining date *
                <input type="date" formControlName="joining_date" />
              </label>
              <label>
                Status
                <select formControlName="status">
                  <option value="active">Active</option>
                  <option value="completed">Completed</option>
                  <option value="discontinued">Discontinued</option>
                  <option value="suspended">Suspended</option>
                </select>
              </label>
              <label>
                Emergency contact name
                <input formControlName="emergency_contact_name" />
              </label>
              <label>
                Emergency contact phone
                <input type="tel" formControlName="emergency_contact_phone" />
              </label>
              <label class="span-all">
                Address
                <textarea formControlName="address" rows="2"></textarea>
              </label>
              <label class="span-all">
                Notes
                <textarea formControlName="notes" rows="2"></textarea>
              </label>
              @if (duplicateMatches.length > 0 && isAdmin) {
                <label class="checkbox-row span-all">
                  <input type="checkbox" formControlName="allow_duplicate" />
                  Authorize duplicate admission override
                </label>
                <label class="span-all">
                  Override reason *
                  <input formControlName="override_reason" placeholder="Reason for allowing duplicate name + phone" />
                </label>
              }
            </div>
            <div class="form-actions">
              <button type="submit" class="btn btn-primary" [disabled]="saving">
                {{ saving ? 'Registering…' : 'Register student' }}
              </button>
              <button type="button" class="btn" (click)="showForm = false">Cancel</button>
            </div>
          </form>
        </section>
      }

      @if (loading) {
        <p role="status">Loading students…</p>
      } @else if (loadError) {
        <div class="notice error" role="alert">
          {{ loadError }}
          <button type="button" class="btn btn-sm" (click)="load()">Retry</button>
        </div>
      } @else {
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Admission #</th>
                <th>Student</th>
                <th>Phone</th>
                <th>Joining Date</th>
                <th>Enrolments</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              @for (s of students; track s.id) {
                <tr>
                  <td><strong>{{ s.admission_number }}</strong></td>
                  <td>
                    {{ s.full_name }}
                    @if (s.guardian_name) {
                      <small>Guardian: {{ s.guardian_name }}</small>
                    }
                  </td>
                  <td>
                    {{ s.phone }}
                    @if (s.email) {
                      <small>{{ s.email }}</small>
                    }
                  </td>
                  <td>{{ s.joining_date }}</td>
                  <td>{{ s.active_enrolment_count }} active</td>
                  <td>
                    <span [class]="'badge badge-' + s.status">{{ s.status }}</span>
                    @if (s.is_archived) {
                      <small><span class="badge badge-archived">Archived</span></small>
                    }
                  </td>
                  <td>
                    <div class="actions-cell">
                      <a class="btn btn-sm btn-primary" [routerLink]="['/app/students', s.id]">Profile</a>
                      @if (isAdmin) {
                        @if (!s.is_archived) {
                          <button type="button" class="btn btn-sm" (click)="archive(s)">Archive</button>
                        } @else {
                          <button type="button" class="btn btn-sm" (click)="restore(s)">Restore</button>
                        }
                      }
                    </div>
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="7" class="empty-row"><strong>No data found.</strong> No students found.</td></tr>
              }
            </tbody>
          </table>
        </div>
        <cr-pagination
          [page]="page"
          [pageSize]="pageSize"
          [total]="total"
          [totalPages]="totalPages"
          (pageChange)="changePage($event)"
        />
      }
    </section>
  `,
})
export class StudentsManageComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly academics = inject(AcademicsService);
  private readonly auth = inject(AuthService);
  private readonly cdr = inject(ChangeDetectorRef);

  students: StudentProfile[] = [];
  batchOptions: Batch[] = [];
  duplicateMatches: StudentSummary[] = [];
  total = 0;
  page = 1;
  pageSize = 10;
  totalPages = 1;
  loading = true;
  loadError = '';
  feedback = '';
  feedbackError = false;
  showForm = false;
  saving = false;
  formError = '';

  readonly filterForm = this.fb.nonNullable.group({
    search: [''],
    status: ['' as StudentStatus | ''],
    batch_id: [''],
    archived: ['false'],
  });

  readonly form = this.fb.nonNullable.group({
    admission_number: [''],
    full_name: ['', [Validators.required, Validators.minLength(2)]],
    guardian_name: [''],
    date_of_birth: [''],
    phone: ['', [Validators.required, Validators.minLength(7)]],
    alternate_phone: [''],
    email: ['', Validators.email],
    address: [''],
    emergency_contact_name: [''],
    emergency_contact_phone: [''],
    joining_date: [new Date().toISOString().slice(0, 10), Validators.required],
    status: ['active' as StudentStatus, Validators.required],
    notes: [''],
    allow_duplicate: [false],
    override_reason: [''],
  });

  get isAdmin(): boolean {
    const role = this.auth.currentUser?.role;
    return role === 'super_admin' || role === 'admin';
  }

  get canRegister(): boolean {
    const role = this.auth.currentUser?.role;
    return role === 'super_admin' || role === 'admin' || role === 'accountant';
  }

  ngOnInit(): void {
    this.academics.listBatches({ page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.batchOptions = res.items;
        this.cdr.markForCheck();
      },
    });
    this.load();
  }

  load(): void {
    this.loading = true;
    this.loadError = '';
    const f = this.filterForm.getRawValue();
    const isArchived = f.archived === 'all' ? null : f.archived === 'true';
    this.academics
      .listStudents({
        search: f.search,
        status: f.status,
        batch_id: f.batch_id,
        is_archived: isArchived,
        page: this.page,
        page_size: this.pageSize,
      })
      .subscribe({
        next: (res) => {
          this.students = res.items;
          this.total = res.total;
          this.totalPages = res.total_pages;
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loadError = extractApiError(err, 'Unable to load students.');
          this.loading = false;
          this.cdr.markForCheck();
        },
      });
  }

  applyFilters(): void {
    this.page = 1;
    this.load();
  }

  resetFilters(): void {
    this.filterForm.reset({ search: '', status: '', batch_id: '', archived: 'false' });
    this.page = 1;
    this.load();
  }

  changePage(next: number): void {
    this.page = next;
    this.load();
  }

  openCreate(): void {
    this.duplicateMatches = [];
    this.formError = '';
    this.form.reset({
      admission_number: '',
      full_name: '',
      guardian_name: '',
      date_of_birth: '',
      phone: '',
      alternate_phone: '',
      email: '',
      address: '',
      emergency_contact_name: '',
      emergency_contact_phone: '',
      joining_date: new Date().toISOString().slice(0, 10),
      status: 'active',
      notes: '',
      allow_duplicate: false,
      override_reason: '',
    });
    this.showForm = true;
  }

  checkDuplicates(): void {
    const name = this.form.controls.full_name.value.trim();
    const phone = this.form.controls.phone.value.trim();
    if (!this.canRegister || name.length < 2 || phone.length < 7) {
      this.duplicateMatches = [];
      return;
    }
    this.academics.checkDuplicateStudents(name, phone).subscribe({
      next: (res) => {
        this.duplicateMatches = res.matches;
        this.cdr.markForCheck();
      },
      error: () => {
        this.duplicateMatches = [];
        this.cdr.markForCheck();
      },
    });
  }

  register(): void {
    this.form.markAllAsTouched();
    if (this.form.invalid || this.saving) {
      this.formError = 'Please complete all required fields correctly.';
      return;
    }
    const v = this.form.getRawValue();
    this.saving = true;
    this.formError = '';
    this.academics
      .createStudent({
        admission_number: v.admission_number.trim() || null,
        full_name: v.full_name.trim(),
        guardian_name: v.guardian_name.trim() || null,
        date_of_birth: v.date_of_birth || null,
        phone: v.phone.trim(),
        alternate_phone: v.alternate_phone.trim() || null,
        email: v.email.trim() || null,
        address: v.address.trim() || null,
        emergency_contact_name: v.emergency_contact_name.trim() || null,
        emergency_contact_phone: v.emergency_contact_phone.trim() || null,
        joining_date: v.joining_date,
        status: v.status,
        notes: v.notes.trim() || null,
        allow_duplicate: v.allow_duplicate,
        override_reason: v.override_reason.trim() || null,
      })
      .subscribe({
        next: (created) => {
          this.saving = false;
          this.showForm = false;
          this.notify(`Student ${created.admission_number} registered.`, false);
          this.load();
        },
        error: (err) => {
          this.saving = false;
          this.formError = extractApiError(err, 'Unable to register student.');
          this.cdr.markForCheck();
        },
      });
  }

  archive(student: StudentProfile): void {
    const reason = prompt(`Optional reason for archiving ${student.admission_number}:`) ?? undefined;
    if (!confirm(`Archive student "${student.full_name}" (${student.admission_number})?`)) return;
    this.academics.archiveStudent(student.id, reason).subscribe({
      next: () => {
        this.notify(`Student ${student.admission_number} archived.`, false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to archive student.'), true),
    });
  }

  restore(student: StudentProfile): void {
    this.academics.restoreStudent(student.id).subscribe({
      next: () => {
        this.notify(`Student ${student.admission_number} restored.`, false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to restore student.'), true),
    });
  }

  private notify(message: string, isError: boolean): void {
    this.feedback = message;
    this.feedbackError = isError;
    this.cdr.markForCheck();
  }
}
