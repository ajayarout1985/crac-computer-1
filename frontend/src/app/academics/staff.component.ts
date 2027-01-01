import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { AcademicsService, extractApiError } from './academics.service';
import { EmploymentStatus, StaffProfile } from './academics.types';
import { PaginationComponent } from './pagination.component';

@Component({
  selector: 'cr-staff-manage',
  imports: [ReactiveFormsModule, PaginationComponent],
  styleUrl: './academics.styles.scss',
  template: `
    <section class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">FACULTY &amp; STAFF</p>
          <h1>Staff</h1>
          <p class="subtitle">Manage administrative, front-desk, and accounts staff records privately.</p>
        </div>
        <button type="button" class="btn btn-primary" (click)="openCreate()">+ Add staff member</button>
      </header>

      @if (feedback) {
        <p class="notice" [class.success]="!feedbackError" [class.error]="feedbackError" role="status">
          {{ feedback }}
        </p>
      }

      <form class="toolbar" [formGroup]="filterForm" (ngSubmit)="applyFilters()">
        <label class="search-field">
          Search
          <input formControlName="search" type="search" placeholder="Name, code, phone, or department" />
        </label>
        <label>
          Department
          <input formControlName="department" placeholder="e.g. Accounts" />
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
        <section class="panel entry-modal" role="dialog" aria-modal="true" aria-labelledby="staff-form-heading">
          <h2 id="staff-form-heading">{{ editingId ? 'Edit staff member' : 'Add staff member' }}</h2>
          @if (formError) {
            <p class="notice error" role="alert">{{ formError }}</p>
          }
          <form [formGroup]="form" (ngSubmit)="save()">
            <div class="form-grid">
              <label>Employee code<input formControlName="employee_code" placeholder="Generated automatically on save" readonly /></label>
              <label>Full name *<input formControlName="full_name" /></label>
              <label>Phone *<input type="tel" formControlName="phone" /></label>
              <label>Email<input type="email" formControlName="email" /></label>
              <label>Designation<input formControlName="designation" placeholder="e.g. Accountant" /></label>
              <label>Department<input formControlName="department" placeholder="e.g. Front Desk" /></label>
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
                {{ saving ? 'Saving…' : editingId ? 'Save changes' : 'Add staff member' }}
              </button>
              <button type="button" class="btn" (click)="showForm = false">Cancel</button>
            </div>
          </form>
        </section>
      }

      @if (loading) {
        <p role="status">Loading staff…</p>
      } @else if (loadError) {
        <div class="notice error" role="alert">{{ loadError }}</div>
      } @else {
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Staff Member</th>
                <th>Department</th>
                <th>Contact</th>
                <th>Joining</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              @for (s of staff; track s.id) {
                <tr>
                  <td>
                    <strong>{{ s.full_name }}</strong>
                    <small>{{ s.employee_code || 'No code' }} {{ s.designation ? '· ' + s.designation : '' }}</small>
                  </td>
                  <td>{{ s.department || '—' }}</td>
                  <td>{{ s.phone }}<small>{{ s.email || '—' }}</small></td>
                  <td>{{ s.joining_date }}</td>
                  <td>
                    <span [class]="'badge badge-' + s.employment_status">{{ s.employment_status }}</span>
                    @if (s.is_archived) {
                      <small><span class="badge badge-archived">Archived</span></small>
                    }
                  </td>
                  <td>
                    <div class="actions-cell">
                      <button type="button" class="btn btn-sm" (click)="openEdit(s)">Edit</button>
                      @if (!s.is_archived) {
                        <button type="button" class="btn btn-sm" (click)="archive(s)">Archive</button>
                      } @else {
                        <button type="button" class="btn btn-sm" (click)="restore(s)">Restore</button>
                      }
                      <button type="button" class="btn btn-sm btn-danger" (click)="remove(s)">Delete</button>
                    </div>
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No staff members found.</td></tr>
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
export class StaffManageComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly academics = inject(AcademicsService);
  private readonly cdr = inject(ChangeDetectorRef);

  staff: StaffProfile[] = [];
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
    department: [''],
    employment_status: ['' as EmploymentStatus | ''],
    archived: ['false'],
  });

  readonly form = this.fb.nonNullable.group({
    employee_code: [''],
    full_name: ['', [Validators.required, Validators.minLength(2)]],
    phone: ['', [Validators.required, Validators.minLength(7)]],
    email: ['', Validators.email],
    designation: [''],
    department: [''],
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
      .listStaff({
        search: f.search,
        department: f.department,
        employment_status: f.employment_status,
        is_archived: isArchived,
        page: this.page,
        page_size: this.pageSize,
      })
      .subscribe({
        next: (res) => {
          this.staff = res.items;
          this.total = res.total;
          this.totalPages = res.total_pages;
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loadError = extractApiError(err, 'Unable to load staff records.');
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
    this.filterForm.reset({ search: '', department: '', employment_status: '', archived: 'false' });
    this.page = 1;
    this.load();
  }

  changePage(next: number): void {
    this.page = next;
    this.load();
  }

  openCreate(): void {
    this.editingId = null;
    this.formError = '';
    this.form.reset({
      employee_code: '',
      full_name: '',
      phone: '',
      email: '',
      designation: '',
      department: '',
      joining_date: new Date().toISOString().slice(0, 10),
      employment_status: 'active',
      address: '',
      notes: '',
    });
    this.showForm = true;
  }

  openEdit(s: StaffProfile): void {
    this.editingId = s.id;
    this.formError = '';
    this.form.reset({
      employee_code: s.employee_code ?? '',
      full_name: s.full_name,
      phone: s.phone,
      email: s.email ?? '',
      designation: s.designation ?? '',
      department: s.department ?? '',
      joining_date: s.joining_date,
      employment_status: s.employment_status,
      address: s.address ?? '',
      notes: s.notes ?? '',
    });
    this.showForm = true;
  }

  save(): void {
    if (this.form.invalid || this.saving) {
      this.formError = 'Please complete required staff fields.';
      return;
    }
    this.saving = true;
    const v = this.form.getRawValue();
    const payload = {
      employee_code: v.employee_code.trim() || null,
      full_name: v.full_name.trim(),
      phone: v.phone.trim(),
      email: v.email.trim() || null,
      designation: v.designation.trim() || null,
      department: v.department.trim() || null,
      joining_date: v.joining_date,
      employment_status: v.employment_status,
      address: v.address.trim() || null,
      notes: v.notes.trim() || null,
    };
    const req = this.editingId
      ? this.academics.updateStaff(this.editingId, payload)
      : this.academics.createStaff(payload);
    req.subscribe({
      next: () => {
        this.saving = false;
        this.showForm = false;
        this.notify(this.editingId ? 'Staff record updated.' : 'Staff member added.', false);
        this.load();
      },
      error: (err) => {
        this.saving = false;
        this.formError = extractApiError(err, 'Unable to save staff record.');
        this.cdr.markForCheck();
      },
    });
  }

  archive(s: StaffProfile): void {
    if (!confirm(`Archive staff member "${s.full_name}"?`)) return;
    this.academics.archiveStaff(s.id).subscribe({
      next: () => {
        this.notify('Staff member archived.', false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to archive staff member.'), true),
    });
  }

  restore(s: StaffProfile): void {
    this.academics.restoreStaff(s.id).subscribe({
      next: () => {
        this.notify('Staff member restored.', false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to restore staff member.'), true),
    });
  }

  remove(s: StaffProfile): void {
    if (!confirm(`Permanently delete staff member "${s.full_name}"?`)) return;
    this.academics.deleteStaff(s.id).subscribe({
      next: () => {
        this.notify('Staff member deleted.', false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to delete staff member.'), true),
    });
  }

  private notify(message: string, isError: boolean): void {
    this.feedback = message;
    this.feedbackError = isError;
    this.cdr.markForCheck();
  }
}
