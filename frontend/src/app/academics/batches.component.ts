import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { AuthService } from '../auth/auth.service';
import { AcademicsService, extractApiError } from './academics.service';
import {
  Batch,
  BatchStatus,
  BatchStudent,
  CourseManage,
  TeacherProfile,
} from './academics.types';
import { PaginationComponent } from './pagination.component';

@Component({
  selector: 'cr-batches-manage',
  imports: [ReactiveFormsModule, RouterLink, PaginationComponent],
  styleUrl: './academics.styles.scss',
  template: `
    <section class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">ACADEMICS</p>
          <h1>Batches</h1>
          <p class="subtitle">Schedule batches, assign teachers, track seat capacity, and inspect rosters.</p>
        </div>
        @if (canEdit) {
          <button type="button" class="btn btn-primary" (click)="openCreate()">+ Add batch</button>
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
          <input formControlName="search" type="search" placeholder="Code, name, or room" />
        </label>
        <label>
          Course
          <select formControlName="course_id">
            <option value="">All courses</option>
            @for (c of courseOptions; track c.id) {
              <option [value]="c.id">{{ c.code }} — {{ c.title }}</option>
            }
          </select>
        </label>
        <label>
          Status
          <select formControlName="status">
            <option value="">All active/open</option>
            <option value="planned">Planned</option>
            <option value="active">Active</option>
            <option value="completed">Completed</option>
            <option value="suspended">Suspended</option>
            <option value="discontinued">Discontinued</option>
            <option value="archived">Archived</option>
          </select>
        </label>
        <label class="checkbox-row">
          <input type="checkbox" formControlName="include_archived" />
          Include archived
        </label>
        <button type="submit" class="btn btn-primary">Filter</button>
        <button type="button" class="btn" (click)="resetFilters()">Reset</button>
      </form>

      @if (showForm) {
        <section class="panel entry-modal" role="dialog" aria-modal="true" aria-labelledby="batch-form-heading">
          <h2 id="batch-form-heading">{{ editingId ? 'Edit batch' : 'Create batch' }}</h2>
          @if (formError) {
            <p class="notice error" role="alert">{{ formError }}</p>
          }
          <form [formGroup]="form" (ngSubmit)="save()">
            <div class="form-grid">
              <label>
                Batch code
                <input formControlName="code" placeholder="Generated automatically on save" readonly />
              </label>
              <label>
                Batch name *
                <input formControlName="name" placeholder="Morning Batch 1" />
              </label>
              @if (!editingId) {
                <label>
                  Course *
                  <select formControlName="course_id">
                    <option value="">Select course</option>
                    @for (c of activeCourseOptions; track c.id) {
                      <option [value]="c.id">{{ c.code }} — {{ c.title }}</option>
                    }
                  </select>
                </label>
              }
              <label>
                Assigned teacher
                <select formControlName="teacher_id">
                  <option value="">Unassigned</option>
                  @for (t of teacherOptions; track t.id) {
                    <option [value]="t.id">{{ t.full_name }}</option>
                  }
                </select>
              </label>
              <label>
                Start date *
                <input type="date" formControlName="start_date" />
              </label>
              <label>
                End date *
                <input type="date" formControlName="end_date" />
              </label>
              <label>
                Schedule *
                <input formControlName="schedule" placeholder="Mon–Fri 08:00–09:30" />
              </label>
              <label>
                Seat capacity *
                <input type="number" min="1" max="500" formControlName="capacity" />
              </label>
              <label>
                Classroom / lab
                <input formControlName="classroom" placeholder="Lab 1" />
              </label>
              <label>
                Status
                <select formControlName="status">
                  <option value="planned">Planned</option>
                  <option value="active">Active</option>
                  <option value="completed">Completed</option>
                  <option value="suspended">Suspended</option>
                  <option value="discontinued">Discontinued</option>
                </select>
              </label>
            </div>
            <div class="form-actions">
              <button type="submit" class="btn btn-primary" [disabled]="saving">
                {{ saving ? 'Saving…' : editingId ? 'Save changes' : 'Create batch' }}
              </button>
              <button type="button" class="btn" (click)="showForm = false">Cancel</button>
            </div>
          </form>
        </section>
      }

      @if (selectedBatch) {
        <section class="panel" aria-labelledby="roster-heading">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;">
            <h2 id="roster-heading" style="margin:0;">
              Roster: {{ selectedBatch.code }} — {{ selectedBatch.name }}
            </h2>
            <button type="button" class="btn btn-sm" (click)="selectedBatch = null">Close</button>
          </div>
          <p class="subtitle" style="margin-top:0.35rem;">
            {{ selectedBatch.course?.title }} · {{ selectedBatch.schedule }} ·
            {{ selectedBatch.enrolled_count }} / {{ selectedBatch.capacity }} active seats
          </p>
          @if (rosterLoading) {
            <p role="status">Loading roster…</p>
          } @else {
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Student</th>
                    <th>Enrolled on</th>
                    <th>Agreed fee</th>
                    <th>Status</th>
                    <th>Profile</th>
                  </tr>
                </thead>
                <tbody>
                  @for (e of roster; track e.id) {
                    <tr>
                      <td>
                        <strong>{{ e.student?.full_name }}</strong>
                        <small>{{ e.student?.admission_number }}</small>
                      </td>
                      <td>{{ e.enrolment_date }}</td>
                      <td>INR {{ e.net_fee }}</td>
                      <td>
                        <span [class]="'badge badge-' + e.status">{{ e.status }}</span>
                        @if (e.capacity_override) {
                          <small>Override</small>
                        }
                      </td>
                      <td>
                        @if (e.student) {
                          <a class="btn btn-sm" [routerLink]="['/app/students', e.student.id]">Open profile</a>
                        }
                      </td>
                    </tr>
                  } @empty {
                    <tr><td colspan="5" class="empty-row"><strong>No data found.</strong> No students enrolled in this batch yet.</td></tr>
                  }
                </tbody>
              </table>
            </div>
          }
        </section>
      }

      @if (loading) {
        <p role="status">Loading batches…</p>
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
                <th>Batch</th>
                <th>Course &amp; Teacher</th>
                <th>Schedule &amp; Dates</th>
                <th>Capacity</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              @for (batch of batches; track batch.id) {
                <tr>
                  <td>
                    <strong>{{ batch.name }}</strong>
                    <small>{{ batch.code }} {{ batch.classroom ? '· ' + batch.classroom : '' }}</small>
                  </td>
                  <td>
                    {{ batch.course?.title ?? '—' }}
                    <small>{{ batch.teacher?.full_name ?? 'No teacher assigned' }}</small>
                  </td>
                  <td>
                    {{ batch.schedule }}
                    <small>{{ batch.start_date }} to {{ batch.end_date }}</small>
                  </td>
                  <td>
                    <div class="capacity-meter">
                      <span>{{ batch.enrolled_count }} / {{ batch.capacity }} seats</span>
                      <div class="capacity-bar" role="progressbar" [attr.aria-valuenow]="batch.enrolled_count" [attr.aria-valuemax]="batch.capacity">
                        <div
                          class="capacity-fill"
                          [class.full]="batch.enrolled_count >= batch.capacity"
                          [style.width.%]="capacityPercent(batch)"
                        ></div>
                      </div>
                    </div>
                  </td>
                  <td>
                    <span [class]="'badge badge-' + batch.status">{{ batch.status }}</span>
                  </td>
                  <td>
                    <div class="actions-cell">
                      <button type="button" class="btn btn-sm" (click)="viewRoster(batch)">Roster</button>
                      @if (canEdit) {
                        <button type="button" class="btn btn-sm" (click)="openEdit(batch)">Edit</button>
                        @if (batch.status !== 'archived') {
                          <button type="button" class="btn btn-sm" (click)="archive(batch)">Archive</button>
                        } @else {
                          <button type="button" class="btn btn-sm" (click)="restore(batch)">Restore</button>
                        }
                        @if (batch.enrolled_count === 0) {
                          <button type="button" class="btn btn-sm btn-danger" (click)="remove(batch)">Delete</button>
                        }
                      }
                    </div>
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No batches found.</td></tr>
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
export class BatchesManageComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly academics = inject(AcademicsService);
  private readonly auth = inject(AuthService);
  private readonly cdr = inject(ChangeDetectorRef);

  batches: Batch[] = [];
  courseOptions: CourseManage[] = [];
  teacherOptions: TeacherProfile[] = [];
  selectedBatch: Batch | null = null;
  roster: BatchStudent[] = [];
  rosterLoading = false;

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
    course_id: [''],
    status: ['' as BatchStatus | ''],
    include_archived: [false],
  });

  readonly form = this.fb.nonNullable.group({
    code: [''],
    name: ['', [Validators.required, Validators.minLength(2)]],
    course_id: [''],
    teacher_id: [''],
    start_date: ['', Validators.required],
    end_date: ['', Validators.required],
    schedule: ['', Validators.required],
    capacity: [30, [Validators.required, Validators.min(1), Validators.max(500)]],
    classroom: [''],
    status: ['active' as BatchStatus, Validators.required],
  });

  get canEdit(): boolean {
    const role = this.auth.currentUser?.role;
    return role === 'super_admin' || role === 'admin';
  }

  get activeCourseOptions(): CourseManage[] {
    return this.courseOptions.filter((c) => c.status === 'active');
  }

  ngOnInit(): void {
    this.loadOptions();
    this.load();
  }

  private loadOptions(): void {
    this.academics.listCourses({ page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.courseOptions = res.items;
        this.cdr.markForCheck();
      },
    });
    if (this.canEdit) {
      this.academics.listTeachers({ is_archived: false, page: 1, page_size: 100 }).subscribe({
        next: (res) => {
          this.teacherOptions = res.items;
          this.cdr.markForCheck();
        },
      });
    }
  }

  load(): void {
    this.loading = true;
    this.loadError = '';
    const f = this.filterForm.getRawValue();
    this.academics
      .listBatches({
        search: f.search,
        course_id: f.course_id,
        status: f.status,
        include_archived: f.include_archived,
        page: this.page,
        page_size: this.pageSize,
      })
      .subscribe({
        next: (res) => {
          this.batches = res.items;
          this.total = res.total;
          this.totalPages = res.total_pages;
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loadError = extractApiError(err, 'Unable to load batches.');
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
    this.filterForm.reset({ search: '', course_id: '', status: '', include_archived: false });
    this.page = 1;
    this.load();
  }

  changePage(next: number): void {
    this.page = next;
    this.load();
  }

  capacityPercent(batch: Batch): number {
    if (!batch.capacity) return 0;
    return Math.min(100, Math.round((batch.enrolled_count / batch.capacity) * 100));
  }

  openCreate(): void {
    this.editingId = null;
    this.formError = '';
    this.form.reset({
      code: '',
      name: '',
      course_id: '',
      teacher_id: '',
      start_date: '',
      end_date: '',
      schedule: '',
      capacity: 30,
      classroom: '',
      status: 'active',
    });
    this.showForm = true;
  }

  openEdit(batch: Batch): void {
    this.editingId = batch.id;
    this.formError = '';
    this.form.reset({
      code: batch.code,
      name: batch.name,
      course_id: batch.course_id,
      teacher_id: batch.teacher_id ?? '',
      start_date: batch.start_date,
      end_date: batch.end_date,
      schedule: batch.schedule,
      capacity: batch.capacity,
      classroom: batch.classroom ?? '',
      status: batch.status,
    });
    this.showForm = true;
  }

  save(): void {
    this.form.markAllAsTouched();
    const v = this.form.getRawValue();
    if (this.form.invalid || (!this.editingId && !v.course_id)) {
      this.formError = 'Please complete all required batch fields.';
      return;
    }
    this.saving = true;
    this.formError = '';
    const basePayload = {
      code: v.code.trim() || null,
      name: v.name.trim(),
      teacher_id: v.teacher_id || null,
      start_date: v.start_date,
      end_date: v.end_date,
      schedule: v.schedule.trim(),
      capacity: Number(v.capacity),
      classroom: v.classroom.trim() || null,
      status: v.status,
    };
    const req = this.editingId
      ? this.academics.updateBatch(this.editingId, basePayload)
      : this.academics.createBatch({ ...basePayload, course_id: v.course_id });
    req.subscribe({
      next: () => {
        this.saving = false;
        this.showForm = false;
        this.notify(this.editingId ? 'Batch updated.' : 'Batch created.', false);
        this.cdr.markForCheck();
        this.load();
      },
      error: (err) => {
        this.saving = false;
        this.formError = extractApiError(err, 'Unable to save batch.');
        this.cdr.markForCheck();
      },
    });
  }

  viewRoster(batch: Batch): void {
    this.selectedBatch = batch;
    this.rosterLoading = true;
    this.academics.listEnrolments({ batch_id: batch.id, page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.roster = res.items;
        this.rosterLoading = false;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.rosterLoading = false;
        this.notify(extractApiError(err, 'Unable to load batch roster.'), true);
      },
    });
  }

  archive(batch: Batch): void {
    if (!confirm(`Archive batch "${batch.code}"?`)) return;
    this.academics.archiveBatch(batch.id).subscribe({
      next: () => {
        this.notify(`Batch ${batch.code} archived.`, false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to archive batch.'), true),
    });
  }

  restore(batch: Batch): void {
    this.academics.restoreBatch(batch.id).subscribe({
      next: () => {
        this.notify(`Batch ${batch.code} restored.`, false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to restore batch.'), true),
    });
  }

  remove(batch: Batch): void {
    if (!confirm(`Permanently delete unused batch "${batch.code}"?`)) return;
    this.academics.deleteBatch(batch.id).subscribe({
      next: () => {
        this.notify(`Batch ${batch.code} deleted.`, false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to delete batch.'), true),
    });
  }

  private notify(message: string, isError: boolean): void {
    this.feedback = message;
    this.feedbackError = isError;
    this.cdr.markForCheck();
  }
}
