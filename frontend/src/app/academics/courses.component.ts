import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormArray, FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { AuthService } from '../auth/auth.service';
import { AcademicsService, extractApiError } from './academics.service';
import { CourseManage, CourseMode, CourseStatus } from './academics.types';
import { PaginationComponent } from './pagination.component';

@Component({
  selector: 'cr-courses-manage',
  imports: [ReactiveFormsModule, PaginationComponent],
  styleUrl: './academics.styles.scss',
  template: `
    <section class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">ACADEMICS</p>
          <h1>Courses</h1>
          <p class="subtitle">Manage institute courses, syllabus modules, fees, and public visibility.</p>
        </div>
        @if (canEdit) {
          <button type="button" class="btn btn-primary" (click)="openCreate()">+ Add course</button>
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
          <input formControlName="search" type="search" placeholder="Code, title, or category" />
        </label>
        <label>
          Mode
          <select formControlName="mode">
            <option value="">All modes</option>
            <option value="classroom">Classroom</option>
            <option value="online">Online</option>
            <option value="hybrid">Hybrid</option>
          </select>
        </label>
        <label>
          Status
          <select formControlName="status">
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="archived">Archived</option>
          </select>
        </label>
        <label>
          Visibility
          <select formControlName="visibility">
            <option value="">All</option>
            <option value="published">Published</option>
            <option value="draft">Hidden / draft</option>
          </select>
        </label>
        <button type="submit" class="btn btn-primary">Filter</button>
        <button type="button" class="btn" (click)="resetFilters()">Reset</button>
      </form>

      @if (showForm) {
        <section class="panel entry-modal" role="dialog" aria-modal="true" aria-labelledby="course-form-heading">
          <h2 id="course-form-heading">{{ editingId ? 'Edit course' : 'Create course' }}</h2>
          @if (formError) {
            <p class="notice error" role="alert">{{ formError }}</p>
          }
          <form [formGroup]="form" (ngSubmit)="save()">
            <div class="form-grid">
              <label>
                Course code
                <input formControlName="code" placeholder="Generated automatically on save" readonly />
              </label>
              <label>
                Title *
                <input formControlName="title" placeholder="Course title" />
              </label>
              <label>
                Category *
                <input formControlName="category" placeholder="e.g. Diploma, Certificate" />
              </label>
              <label>
                URL slug (optional)
                <input formControlName="slug" placeholder="auto-generated-from-title" />
              </label>
              <label>
                Duration *
                <input formControlName="duration" placeholder="e.g. 6 months" />
              </label>
              <label>
                Eligibility *
                <input formControlName="eligibility" placeholder="e.g. 10th pass" />
              </label>
              <label>
                Mode *
                <select formControlName="mode">
                  <option value="classroom">Classroom</option>
                  <option value="online">Online</option>
                  <option value="hybrid">Hybrid</option>
                </select>
              </label>
              <label>
                Published fee (INR, optional)
                <input formControlName="fee_amount" type="number" min="0" step="0.01" placeholder="Leave blank if unset" />
              </label>
              <label class="span-all">
                Short description *
                <input formControlName="short_description" maxlength="320" />
              </label>
              <label class="span-all">
                Full description *
                <textarea formControlName="description" rows="3"></textarea>
              </label>
              <label class="span-all">
                Learning outcomes (one per line)
                <textarea formControlName="learning_outcomes_text" rows="3" placeholder="Build practical spreadsheets&#10;Prepare professional documents"></textarea>
              </label>
              <label class="checkbox-row">
                <input type="checkbox" formControlName="internship_available" />
                Internship / practical project available
              </label>
              <label class="checkbox-row">
                <input type="checkbox" formControlName="is_published" />
                Visible on public website
              </label>
            </div>

            <div class="field" style="margin-top: 1rem;">
              <div style="display:flex;align-items:center;justify-content:space-between;">
                <span>Syllabus modules</span>
                <button type="button" class="btn btn-sm" (click)="addModule()">+ Add module</button>
              </div>
              <div class="module-list" formArrayName="modules">
                @for (mod of modules.controls; track $index) {
                  <div class="module-row" [formGroupName]="$index">
                    <input formControlName="title" placeholder="Module title *" />
                    <input formControlName="description" placeholder="Short description (optional)" />
                    <button type="button" class="btn btn-sm btn-danger" (click)="removeModule($index)">Remove</button>
                  </div>
                }
              </div>
            </div>

            <div class="form-actions">
              <button type="submit" class="btn btn-primary" [disabled]="saving">
                {{ saving ? 'Saving…' : editingId ? 'Save changes' : 'Create course' }}
              </button>
              <button type="button" class="btn" (click)="closeForm()">Cancel</button>
            </div>
          </form>
        </section>
      }

      @if (loading) {
        <p role="status">Loading courses…</p>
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
                <th scope="col">Course</th>
                <th scope="col">Category / Mode</th>
                <th scope="col">Fee</th>
                <th scope="col">Batches / Enrolments</th>
                <th scope="col">Status</th>
                @if (canEdit) {
                  <th scope="col">Actions</th>
                }
              </tr>
            </thead>
            <tbody>
              @for (course of courses; track course.id) {
                <tr>
                  <td>
                    <strong>{{ course.title }}</strong>
                    <small>{{ course.code }} · {{ course.duration }}</small>
                  </td>
                  <td>
                    {{ course.category }}
                    <small>{{ course.mode }}</small>
                  </td>
                  <td>{{ course.fee_amount ? (course.currency + ' ' + course.fee_amount) : 'Contact institute' }}</td>
                  <td>
                    {{ course.batch_count }} batch{{ course.batch_count === 1 ? '' : 'es' }}
                    <small>{{ course.active_enrolment_count }} active enrolled</small>
                  </td>
                  <td>
                    <span class="badge" [class]="'badge badge-' + course.status">{{ course.status }}</span>
                    <small>{{ course.is_published ? 'Public' : 'Hidden' }}</small>
                  </td>
                  @if (canEdit) {
                    <td>
                      <div class="actions-cell">
                        <button type="button" class="btn btn-sm" (click)="openEdit(course)">Edit</button>
                        @if (course.status === 'active') {
                          <button type="button" class="btn btn-sm" (click)="archive(course)">Archive</button>
                        } @else {
                          <button type="button" class="btn btn-sm" (click)="restore(course)">Restore</button>
                        }
                        @if (course.batch_count === 0) {
                          <button type="button" class="btn btn-sm btn-danger" (click)="remove(course)">Delete</button>
                        }
                      </div>
                    </td>
                  }
                </tr>
              } @empty {
                <tr>
                  <td [attr.colspan]="canEdit ? 6 : 5" class="empty-row">
                    <strong>No data found.</strong> No courses match the current filters.
                  </td>
                </tr>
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
export class CoursesManageComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly academics = inject(AcademicsService);
  private readonly auth = inject(AuthService);
  private readonly cdr = inject(ChangeDetectorRef);

  courses: CourseManage[] = [];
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
    mode: ['' as CourseMode | ''],
    status: ['' as CourseStatus | ''],
    visibility: [''],
  });

  readonly form = this.fb.nonNullable.group({
    code: [''],
    slug: [''],
    title: ['', [Validators.required, Validators.minLength(2), Validators.maxLength(160)]],
    category: ['', [Validators.required, Validators.minLength(2), Validators.maxLength(80)]],
    duration: ['', [Validators.required, Validators.minLength(2), Validators.maxLength(100)]],
    eligibility: ['', [Validators.required, Validators.minLength(2), Validators.maxLength(320)]],
    mode: ['classroom' as CourseMode, Validators.required],
    fee_amount: [''],
    short_description: ['', [Validators.required, Validators.minLength(5), Validators.maxLength(320)]],
    description: ['', [Validators.required, Validators.minLength(10)]],
    learning_outcomes_text: [''],
    internship_available: [false],
    is_published: [false],
    modules: this.fb.array([]),
  });

  get modules(): FormArray {
    return this.form.controls.modules;
  }

  get canEdit(): boolean {
    const role = this.auth.currentUser?.role;
    return role === 'super_admin' || role === 'admin';
  }

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.loadError = '';
    const f = this.filterForm.getRawValue();
    const isPublished =
      f.visibility === 'published' ? true : f.visibility === 'draft' ? false : null;
    this.academics
      .listCourses({
        search: f.search,
        mode: f.mode,
        status: f.status,
        is_published: isPublished,
        page: this.page,
        page_size: this.pageSize,
      })
      .subscribe({
        next: (res) => {
          this.courses = res.items;
          this.total = res.total;
          this.totalPages = res.total_pages;
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loadError = extractApiError(err, 'Unable to load courses.');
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
    this.filterForm.reset({ search: '', mode: '', status: '', visibility: '' });
    this.page = 1;
    this.load();
  }

  changePage(next: number): void {
    this.page = next;
    this.load();
  }

  addModule(title = '', description = ''): void {
    this.modules.push(
      this.fb.nonNullable.group({
        title: [title, [Validators.required, Validators.minLength(2)]],
        description: [description],
      }),
    );
  }

  removeModule(index: number): void {
    this.modules.removeAt(index);
  }

  openCreate(): void {
    this.editingId = null;
    this.formError = '';
    this.modules.clear();
    this.form.reset({
      code: '',
      slug: '',
      title: '',
      category: '',
      duration: '',
      eligibility: '',
      mode: 'classroom',
      fee_amount: '',
      short_description: '',
      description: '',
      learning_outcomes_text: '',
      internship_available: false,
      is_published: false,
    });
    this.showForm = true;
  }

  openEdit(course: CourseManage): void {
    this.editingId = course.id;
    this.formError = '';
    this.modules.clear();
    this.form.reset({
      code: course.code,
      slug: course.slug,
      title: course.title,
      category: course.category,
      duration: course.duration,
      eligibility: course.eligibility,
      mode: course.mode,
      fee_amount: course.fee_amount ?? '',
      short_description: course.short_description,
      description: course.description,
      learning_outcomes_text: course.learning_outcomes.join('\n'),
      internship_available: course.internship_available,
      is_published: course.is_published,
    });
    for (const m of course.modules) {
      this.addModule(m.title, m.description ?? '');
    }
    this.showForm = true;
  }

  closeForm(): void {
    this.showForm = false;
    this.editingId = null;
    this.formError = '';
  }

  save(): void {
    this.form.markAllAsTouched();
    if (this.form.invalid || this.saving) {
      this.formError = 'Please complete all required fields.';
      return;
    }
    this.saving = true;
    this.formError = '';
    const v = this.form.getRawValue();
    const outcomes = v.learning_outcomes_text
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    const modules = this.modules.getRawValue().map((m: { title: string; description: string }, idx: number) => ({
      title: m.title.trim(),
      description: m.description?.trim() || null,
      sort_order: idx,
    }));
    const payload = {
      code: v.code.trim() || null,
      slug: v.slug.trim() || null,
      title: v.title.trim(),
      category: v.category.trim(),
      duration: v.duration.trim(),
      eligibility: v.eligibility.trim(),
      mode: v.mode,
      fee_amount: v.fee_amount ? String(v.fee_amount) : null,
      currency: 'INR',
      short_description: v.short_description.trim(),
      description: v.description.trim(),
      learning_outcomes: outcomes,
      internship_available: v.internship_available,
      is_published: v.is_published,
      modules,
    };

    const req = this.editingId
      ? this.academics.updateCourse(this.editingId, payload)
      : this.academics.createCourse(payload);
    req.subscribe({
      next: () => {
        this.saving = false;
        this.showForm = false;
        this.notify(this.editingId ? 'Course updated.' : 'Course created.', false);
        this.cdr.markForCheck();
        this.load();
      },
      error: (err) => {
        this.saving = false;
        this.formError = extractApiError(err, 'Unable to save course.');
        this.cdr.markForCheck();
      },
    });
  }

  archive(course: CourseManage): void {
    if (!confirm(`Archive "${course.title}"? It will be hidden from the public website.`)) {
      return;
    }
    this.academics.archiveCourse(course.id).subscribe({
      next: () => {
        this.notify(`Course ${course.code} archived.`, false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to archive course.'), true),
    });
  }

  restore(course: CourseManage): void {
    this.academics.restoreCourse(course.id).subscribe({
      next: () => {
        this.notify(`Course ${course.code} restored.`, false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to restore course.'), true),
    });
  }

  remove(course: CourseManage): void {
    if (!confirm(`Permanently delete unused course "${course.title}"?`)) {
      return;
    }
    this.academics.deleteCourse(course.id).subscribe({
      next: () => {
        this.notify(`Course ${course.code} deleted.`, false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to delete course.'), true),
    });
  }

  private notify(message: string, isError: boolean): void {
    this.feedback = message;
    this.feedbackError = isError;
    this.cdr.markForCheck();
  }
}
