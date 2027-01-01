import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { AcademicsService, extractApiError } from './academics.service';
import { EmploymentStatus, TeacherDetail, TeacherProfile } from './academics.types';
import { PaginationComponent } from './pagination.component';

@Component({
  selector: 'cr-teachers-manage',
  imports: [ReactiveFormsModule, PaginationComponent],
  styleUrl: './academics.styles.scss',
  template: `
    <section class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">FACULTY &amp; STAFF</p>
          <h1>Teachers</h1>
          <p class="subtitle">Private faculty directory. Teacher contact details are never exposed to students or the public site.</p>
        </div>
        <button type="button" class="btn btn-primary" (click)="openCreate()">+ Add teacher</button>
      </header>

      @if (feedback) {
        <p class="notice" [class.success]="!feedbackError" [class.error]="feedbackError" role="status">
          {{ feedback }}
        </p>
      }

      <form class="toolbar" [formGroup]="filterForm" (ngSubmit)="applyFilters()">
        <label class="search-field">
          Search
          <input formControlName="search" type="search" placeholder="Name, code, phone, or specialization" />
        </label>
        <label>
          Status
          <select formControlName="employment_status">
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="resigned">Resigned</option>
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
        <section class="panel entry-modal" role="dialog" aria-modal="true" aria-labelledby="teacher-form-heading">
          <h2 id="teacher-form-heading">{{ editingId ? 'Edit teacher' : 'Add teacher' }}</h2>
          @if (formError) {
            <p class="notice error" role="alert">{{ formError }}</p>
          }
          <form [formGroup]="form" (ngSubmit)="save()">
            <div class="form-grid">
              <label>Employee code<input formControlName="employee_code" placeholder="Generated automatically on save" readonly /></label>
              <label>Full name *<input formControlName="full_name" /></label>
              <label>Phone *<input type="tel" formControlName="phone" /></label>
              <label>Alternate phone<input type="tel" formControlName="alternate_phone" /></label>
              <label>Email<input type="email" formControlName="email" /></label>
              <label>Designation<input formControlName="designation" placeholder="e.g. Senior Instructor" /></label>
              <label>Specialization<input formControlName="specialization" placeholder="e.g. Web Development, Tally" /></label>
              <label>Joining date *<input type="date" formControlName="joining_date" /></label>
              <label>
                Employment status
                <select formControlName="employment_status">
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                  <option value="resigned">Resigned</option>
                </select>
              </label>
              <label class="span-all">Address<textarea formControlName="address" rows="2"></textarea></label>
              <label class="span-all">Notes<textarea formControlName="notes" rows="2"></textarea></label>
            </div>
            <div class="form-actions">
              <button type="submit" class="btn btn-primary" [disabled]="saving">
                {{ saving ? 'Saving…' : editingId ? 'Save changes' : 'Add teacher' }}
              </button>
              <button type="button" class="btn" (click)="showForm = false">Cancel</button>
            </div>
          </form>
        </section>
      }

      @if (selectedTeacher; as t) {
        <section class="panel" aria-labelledby="teacher-detail-heading">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;">
            <h2 id="teacher-detail-heading" style="margin:0;">{{ t.full_name }}</h2>
            <button type="button" class="btn btn-sm" (click)="selectedTeacher = null">Close</button>
          </div>
          <div class="tabs" role="tablist">
            <button type="button" role="tab" class="tab-btn" [class.active]="detailTab === 'profile'" (click)="detailTab = 'profile'">Profile</button>
            <button type="button" role="tab" class="tab-btn" [class.active]="detailTab === 'batches'" (click)="detailTab = 'batches'">Assigned batches ({{ t.batches.length }})</button>
          </div>
          @if (detailTab === 'profile') {
            <dl class="detail-grid" style="margin-top:1rem;">
              <div class="detail-item"><dt>Employee code</dt><dd>{{ t.employee_code || '—' }}</dd></div>
              <div class="detail-item"><dt>Designation</dt><dd>{{ t.designation || '—' }}</dd></div>
              <div class="detail-item"><dt>Specialization</dt><dd>{{ t.specialization || '—' }}</dd></div>
              <div class="detail-item"><dt>Phone</dt><dd>{{ t.phone }}</dd></div>
              <div class="detail-item"><dt>Email</dt><dd>{{ t.email || '—' }}</dd></div>
              <div class="detail-item"><dt>Joining date</dt><dd>{{ t.joining_date }}</dd></div>
              <div class="detail-item span-all"><dt>Address</dt><dd>{{ t.address || '—' }}</dd></div>
            </dl>
          } @else {
            <div class="table-wrap">
              <table>
                <thead><tr><th>Batch</th><th>Course</th><th>Schedule</th><th>Seats</th><th>Status</th></tr></thead>
                <tbody>
                  @for (b of t.batches; track b.id) {
                    <tr>
                      <td><strong>{{ b.code }}</strong><small>{{ b.name }}</small></td>
                      <td>{{ b.course?.title ?? '—' }}</td>
                      <td>{{ b.schedule }}</td>
                      <td>{{ b.enrolled_count }} / {{ b.capacity }}</td>
                      <td><span [class]="'badge badge-' + b.status">{{ b.status }}</span></td>
                    </tr>
                  } @empty {
                    <tr><td colspan="5" class="empty-row"><strong>No data found.</strong> No batches assigned to this teacher.</td></tr>
                  }
                </tbody>
              </table>
            </div>
          }
        </section>
      }

      @if (loading) {
        <p role="status">Loading teachers…</p>
      } @else if (loadError) {
        <div class="notice error" role="alert">{{ loadError }}</div>
      } @else {
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Teacher</th>
                <th>Contact</th>
                <th>Joining</th>
                <th>Assigned Batches</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              @for (t of teachers; track t.id) {
                <tr>
                  <td>
                    <strong>{{ t.full_name }}</strong>
                    <small>{{ t.employee_code || 'No code' }} {{ t.designation ? '· ' + t.designation : '' }}</small>
                  </td>
                  <td>{{ t.phone }}<small>{{ t.email || '—' }}</small></td>
                  <td>{{ t.joining_date }}</td>
                  <td>{{ t.assigned_batch_count }}</td>
                  <td>
                    <span [class]="'badge badge-' + t.employment_status">{{ t.employment_status }}</span>
                    @if (t.is_archived) {
                      <small><span class="badge badge-archived">Archived</span></small>
                    }
                  </td>
                  <td>
                    <div class="actions-cell">
                      <button type="button" class="btn btn-sm" (click)="viewDetail(t.id)">Profile</button>
                      <button type="button" class="btn btn-sm" (click)="openEdit(t)">Edit</button>
                      @if (!t.is_archived) {
                        <button type="button" class="btn btn-sm" (click)="archive(t)">Archive</button>
                      } @else {
                        <button type="button" class="btn btn-sm" (click)="restore(t)">Restore</button>
                      }
                      @if (t.assigned_batch_count === 0) {
                        <button type="button" class="btn btn-sm btn-danger" (click)="remove(t)">Delete</button>
                      }
                    </div>
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No teachers found.</td></tr>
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
export class TeachersManageComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly academics = inject(AcademicsService);
  private readonly cdr = inject(ChangeDetectorRef);

  teachers: TeacherProfile[] = [];
  selectedTeacher: TeacherDetail | null = null;
  detailTab: 'profile' | 'batches' = 'profile';
  total = 0;
  page = 1;
  pageSize = 10;
  totalPages = 1;
  loading = true;
  loadError = '';
  feedback = '';
  feedbackError = false;
  showForm = false;
  editingId: string | null = null;
  saving = false;
  formError = '';

  readonly filterForm = this.fb.nonNullable.group({
    search: [''],
    employment_status: ['' as EmploymentStatus | ''],
    archived: ['false'],
  });

  readonly form = this.fb.nonNullable.group({
    employee_code: [''],
    full_name: ['', [Validators.required, Validators.minLength(2)]],
    phone: ['', [Validators.required, Validators.minLength(7)]],
    alternate_phone: [''],
    email: ['', Validators.email],
    designation: [''],
    specialization: [''],
    joining_date: [new Date().toISOString().slice(0, 10), Validators.required],
    employment_status: ['active' as EmploymentStatus, Validators.required],
    address: [''],
    notes: [''],
  });

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.loadError = '';
    const f = this.filterForm.getRawValue();
    const isArchived = f.archived === 'all' ? null : f.archived === 'true';
    this.academics
      .listTeachers({
        search: f.search,
        employment_status: f.employment_status,
        is_archived: isArchived,
        page: this.page,
        page_size: this.pageSize,
      })
      .subscribe({
        next: (res) => {
          this.teachers = res.items;
          this.total = res.total;
          this.totalPages = res.total_pages;
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loadError = extractApiError(err, 'Unable to load teachers.');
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
    this.filterForm.reset({ search: '', employment_status: '', archived: 'false' });
    this.page = 1;
    this.load();
  }

  changePage(next: number): void {
    this.page = next;
    this.load();
  }

  viewDetail(id: string): void {
    this.detailTab = 'profile';
    this.academics.getTeacher(id).subscribe({
      next: (detail) => {
        this.selectedTeacher = detail;
        this.cdr.markForCheck();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to load teacher details.'), true),
    });
  }

  openCreate(): void {
    this.editingId = null;
    this.formError = '';
    this.form.reset({
      employee_code: '',
      full_name: '',
      phone: '',
      alternate_phone: '',
      email: '',
      designation: '',
      specialization: '',
      joining_date: new Date().toISOString().slice(0, 10),
      employment_status: 'active',
      address: '',
      notes: '',
    });
    this.showForm = true;
  }

  openEdit(t: TeacherProfile): void {
    this.editingId = t.id;
    this.formError = '';
    this.form.reset({
      employee_code: t.employee_code ?? '',
      full_name: t.full_name,
      phone: t.phone,
      alternate_phone: t.alternate_phone ?? '',
      email: t.email ?? '',
      designation: t.designation ?? '',
      specialization: t.specialization ?? '',
      joining_date: t.joining_date,
      employment_status: t.employment_status,
      address: t.address ?? '',
      notes: t.notes ?? '',
    });
    this.showForm = true;
  }

  save(): void {
    if (this.form.invalid || this.saving) {
      this.formError = 'Please complete required teacher fields.';
      return;
    }
    this.saving = true;
    const v = this.form.getRawValue();
    const payload = {
      employee_code: v.employee_code.trim() || null,
      full_name: v.full_name.trim(),
      phone: v.phone.trim(),
      alternate_phone: v.alternate_phone.trim() || null,
      email: v.email.trim() || null,
      designation: v.designation.trim() || null,
      specialization: v.specialization.trim() || null,
      joining_date: v.joining_date,
      employment_status: v.employment_status,
      address: v.address.trim() || null,
      notes: v.notes.trim() || null,
    };
    const req = this.editingId
      ? this.academics.updateTeacher(this.editingId, payload)
      : this.academics.createTeacher(payload);
    req.subscribe({
      next: () => {
        this.saving = false;
        this.showForm = false;
        this.notify(this.editingId ? 'Teacher updated.' : 'Teacher added.', false);
        this.load();
      },
      error: (err) => {
        this.saving = false;
        this.formError = extractApiError(err, 'Unable to save teacher.');
        this.cdr.markForCheck();
      },
    });
  }

  archive(t: TeacherProfile): void {
    if (!confirm(`Archive teacher "${t.full_name}"?`)) return;
    this.academics.archiveTeacher(t.id).subscribe({
      next: () => {
        this.notify('Teacher archived.', false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to archive teacher.'), true),
    });
  }

  restore(t: TeacherProfile): void {
    this.academics.restoreTeacher(t.id).subscribe({
      next: () => {
        this.notify('Teacher restored.', false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to restore teacher.'), true),
    });
  }

  remove(t: TeacherProfile): void {
    if (!confirm(`Delete unused teacher profile "${t.full_name}"?`)) return;
    this.academics.deleteTeacher(t.id).subscribe({
      next: () => {
        this.notify('Teacher deleted.', false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to delete teacher.'), true),
    });
  }

  private notify(message: string, isError: boolean): void {
    this.feedback = message;
    this.feedbackError = isError;
    this.cdr.markForCheck();
  }
}
