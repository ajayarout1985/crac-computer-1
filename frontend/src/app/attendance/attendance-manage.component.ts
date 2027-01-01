import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { AcademicsService, extractApiError } from '../academics/academics.service';
import { Batch } from '../academics/academics.types';
import { PaginationComponent } from '../academics/pagination.component';
import { AttendanceService } from './attendance.service';
import {
  Assessment,
  AssessmentDetail,
  AssessmentType,
  AttendanceSessionDetail,
  AttendanceSessionSummary,
  AttendanceStatus,
  ResultStatus,
} from './attendance.types';

interface MarkingRow {
  student_id: string;
  admission_number: string;
  student_name: string;
  status: AttendanceStatus;
  remarks: string;
}

interface GradingRow {
  student_id: string;
  admission_number: string;
  student_name: string;
  status: ResultStatus;
  marks_obtained: string;
  grade: string;
  remarks: string;
}

@Component({
  selector: 'cr-attendance-manage',
  imports: [ReactiveFormsModule, FormsModule, PaginationComponent],
  styleUrl: '../academics/academics.styles.scss',
  template: `
    <section class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">ACADEMIC RECORDS</p>
          <h1>Attendance &amp; Assessments</h1>
          <p class="subtitle">Record batch-wise attendance (duplicate-safe) and manage optional assessments &amp; released results.</p>
        </div>
        @if (tab === 'attendance') {
          <button type="button" class="btn btn-primary" (click)="openNewSession()">+ New session</button>
        } @else {
          <button type="button" class="btn btn-primary" (click)="openNewAssessment()">+ New assessment</button>
        }
      </header>

      @if (feedback) {
        <p class="notice" [class.success]="!feedbackError" [class.error]="feedbackError" role="status">{{ feedback }}</p>
      }

      <div class="tabs" role="tablist">
        <button type="button" role="tab" class="tab-btn" [class.active]="tab === 'attendance'" (click)="switchTab('attendance')">Attendance Sessions</button>
        <button type="button" role="tab" class="tab-btn" [class.active]="tab === 'assessments'" (click)="switchTab('assessments')">Assessments &amp; Results</button>
      </div>

      @if (tab === 'attendance') {
        <form class="toolbar" [formGroup]="sessionFilter" (ngSubmit)="loadSessions()">
          <label>
            Batch
            <select formControlName="batch_id">
              <option value="">All accessible batches</option>
              @for (b of batches; track b.id) {
                <option [value]="b.id">{{ b.code }} — {{ b.name }}{{ b.teacher ? ' · ' + b.teacher.full_name : '' }}</option>
              }
            </select>
          </label>
          <button type="submit" class="btn btn-primary">Filter</button>
        </form>

        @if (showSessionForm) {
          <section class="panel entry-modal" role="dialog" aria-modal="true" aria-label="Create attendance session">
            <h2>Create Attendance Session</h2>
            @if (formError) {
              <p class="notice error" role="alert">{{ formError }}</p>
            }
            <form [formGroup]="sessionForm" (ngSubmit)="saveNewSession()">
              <div class="form-grid">
                <label>
                  Batch *
                  <select formControlName="batch_id" (change)="loadRosterForNewSession()">
                    <option value="">Select batch</option>
                    @for (b of batches; track b.id) {
                      <option [value]="b.id">{{ b.code }} — {{ b.name }}{{ b.teacher ? ' · ' + b.teacher.full_name : '' }}</option>
                    }
                  </select>
                </label>
                <label>Session date *<input type="date" formControlName="session_date" /></label>
                <label class="span-all">Topic (optional)<input formControlName="topic" placeholder="e.g. Spreadsheets formulas" /></label>
              </div>
              @if (markingRows.length > 0) {
                <div class="table-wrap">
                  <table>
                    <thead><tr><th>Student</th><th>Status</th><th>Remarks</th></tr></thead>
                    <tbody>
                      @for (row of markingRows; track row.student_id) {
                        <tr>
                          <td><strong>{{ row.student_name }}</strong><small>{{ row.admission_number }}</small></td>
                          <td>
                            <select [(ngModel)]="row.status" [ngModelOptions]="{ standalone: true }">
                              <option value="present">Present</option>
                              <option value="absent">Absent</option>
                              <option value="late">Late</option>
                              <option value="excused">Excused</option>
                            </select>
                          </td>
                          <td><input [(ngModel)]="row.remarks" [ngModelOptions]="{ standalone: true }" placeholder="Optional" /></td>
                        </tr>
                      }
                    </tbody>
                  </table>
                </div>
              }
              <div class="form-actions">
                <button type="submit" class="btn btn-primary" [disabled]="saving">Save attendance session</button>
                <button type="button" class="btn" (click)="showSessionForm = false">Cancel</button>
              </div>
            </form>
          </section>
        }

        @if (activeSession; as s) {
          <section class="panel entry-modal" role="dialog" aria-modal="true" aria-label="Edit attendance session">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;">
              <h2 style="margin:0;">{{ s.batch_code }} — {{ s.session_date }} {{ s.topic ? '(' + s.topic + ')' : '' }}</h2>
              <button type="button" class="btn btn-sm" (click)="activeSession = null">Close</button>
            </div>
            @if (formError) {
              <p class="notice error" role="alert">{{ formError }}</p>
            }
            <div class="table-wrap">
              <table>
                <thead><tr><th>Student</th><th>Status</th><th>Remarks</th></tr></thead>
                <tbody>
                  @for (row of markingRows; track row.student_id) {
                    <tr>
                      <td><strong>{{ row.student_name }}</strong><small>{{ row.admission_number }}</small></td>
                      <td>
                        <select [(ngModel)]="row.status">
                          <option value="present">Present</option>
                          <option value="absent">Absent</option>
                          <option value="late">Late</option>
                          <option value="excused">Excused</option>
                        </select>
                      </td>
                      <td><input [(ngModel)]="row.remarks" placeholder="Optional" /></td>
                    </tr>
                  } @empty {
                    <tr><td colspan="3" class="empty-row"><strong>No data found.</strong> No enrolled students in this batch.</td></tr>
                  }
                </tbody>
              </table>
            </div>
            <div class="form-actions">
              <button type="button" class="btn btn-primary" [disabled]="saving || markingRows.length === 0" (click)="saveSessionUpdates()">Save changes</button>
            </div>
          </section>
        }

        @if (loading) {
          <p role="status">Loading attendance sessions…</p>
        } @else {
          <div class="table-wrap">
            <table>
              <thead><tr><th>Date</th><th>Batch</th><th>Topic</th><th>P / A / L / E</th><th>Actions</th></tr></thead>
              <tbody>
                @for (sess of sessions; track sess.id) {
                  <tr>
                    <td><strong>{{ sess.session_date }}</strong></td>
                    <td>{{ sess.batch_code }}<small>{{ sess.course_title }}</small></td>
                    <td>{{ sess.topic || '—' }}</td>
                    <td>{{ sess.present_count }}P / {{ sess.absent_count }}A / {{ sess.late_count }}L / {{ sess.excused_count }}E</td>
                    <td><button type="button" class="btn btn-sm btn-primary" (click)="openSession(sess.id)">Mark / Edit</button></td>
                  </tr>
                } @empty {
                  <tr><td colspan="5" class="empty-row"><strong>No data found.</strong> No attendance sessions recorded yet.</td></tr>
                }
              </tbody>
            </table>
          </div>
          <cr-pagination [page]="page" [pageSize]="pageSize" [total]="total" [totalPages]="totalPages" (pageChange)="page = $event; loadSessions()" />
        }
      } @else {
        @if (showAssessmentForm) {
          <section class="panel entry-modal" role="dialog" aria-modal="true" aria-label="Create assessment">
            <h2>Create Assessment</h2>
            @if (formError) {
              <p class="notice error" role="alert">{{ formError }}</p>
            }
            <form [formGroup]="assessmentForm" (ngSubmit)="saveNewAssessment()">
              <div class="form-grid">
                <label>
                  Batch *
                  <select formControlName="batch_id">
                    <option value="">Select batch</option>
                    @for (b of batches; track b.id) {
                      <option [value]="b.id">{{ b.code }} — {{ b.name }}{{ b.teacher ? ' · ' + b.teacher.full_name : '' }}</option>
                    }
                  </select>
                </label>
                <label>Title *<input formControlName="title" placeholder="e.g. Midterm Practical" /></label>
                <label>
                  Type
                  <select formControlName="assessment_type">
                    <option value="quiz">Quiz</option>
                    <option value="assignment">Assignment</option>
                    <option value="practical">Practical</option>
                    <option value="exam">Exam</option>
                    <option value="project">Project</option>
                    <option value="other">Other</option>
                  </select>
                </label>
                <label>Date *<input type="date" formControlName="assessment_date" /></label>
                <label>Max marks *<input type="number" min="1" step="0.5" formControlName="max_marks" /></label>
                <label>Pass marks<input type="number" min="0" step="0.5" formControlName="pass_marks" /></label>
                <label class="checkbox-row span-all">
                  <input type="checkbox" formControlName="is_released" />
                  Release results to students immediately
                </label>
              </div>
              <div class="form-actions">
                <button type="submit" class="btn btn-primary" [disabled]="saving">Create assessment</button>
                <button type="button" class="btn" (click)="showAssessmentForm = false">Cancel</button>
              </div>
            </form>
          </section>
        }

        @if (activeAssessment; as a) {
          <section class="panel entry-modal" role="dialog" aria-modal="true" [attr.aria-label]="'Grade assessment: ' + a.title">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;">
              <h2 style="margin:0;">{{ a.title }} ({{ a.batch_code }}) — Max {{ a.max_marks }}</h2>
              <button type="button" class="btn btn-sm" (click)="activeAssessment = null">Close</button>
            </div>
            @if (formError) {
              <p class="notice error" role="alert">{{ formError }}</p>
            }
            <div class="table-wrap">
              <table>
                <thead><tr><th>Student</th><th>Status</th><th>Marks</th><th>Grade</th><th>Remarks</th></tr></thead>
                <tbody>
                  @for (row of gradingRows; track row.student_id) {
                    <tr>
                      <td><strong>{{ row.student_name }}</strong><small>{{ row.admission_number }}</small></td>
                      <td>
                        <select [(ngModel)]="row.status">
                          <option value="graded">Graded</option>
                          <option value="absent">Absent</option>
                          <option value="excused">Excused</option>
                        </select>
                      </td>
                      <td><input type="number" min="0" [max]="a.max_marks" step="0.5" [(ngModel)]="row.marks_obtained" [disabled]="row.status !== 'graded'" /></td>
                      <td><input [(ngModel)]="row.grade" placeholder="A+" style="max-width:5rem;" /></td>
                      <td><input [(ngModel)]="row.remarks" placeholder="Optional" /></td>
                    </tr>
                  } @empty {
                    <tr><td colspan="5" class="empty-row"><strong>No data found.</strong> No enrolled students in this batch.</td></tr>
                  }
                </tbody>
              </table>
            </div>
            <div class="form-actions">
              <button type="button" class="btn btn-primary" [disabled]="saving || gradingRows.length === 0" (click)="saveResults()">Save results</button>
            </div>
          </section>
        }

        @if (loading) {
          <p role="status">Loading assessments…</p>
        } @else {
          <div class="table-wrap">
            <table>
              <thead><tr><th>Assessment</th><th>Batch</th><th>Date</th><th>Marks</th><th>Visibility</th><th>Actions</th></tr></thead>
              <tbody>
                @for (a of assessments; track a.id) {
                  <tr>
                    <td><strong>{{ a.title }}</strong><small>{{ a.assessment_type }}</small></td>
                    <td>{{ a.batch_code }}</td>
                    <td>{{ a.assessment_date }}</td>
                    <td>Max {{ a.max_marks }}<small>Pass {{ a.pass_marks }} · {{ a.result_count }} graded</small></td>
                    <td><span class="badge" [class.badge-active]="a.is_released" [class.badge-archived]="!a.is_released">{{ a.is_released ? 'Released' : 'Hidden' }}</span></td>
                    <td>
                      <div class="actions-cell">
                        <button type="button" class="btn btn-sm btn-primary" (click)="openAssessment(a.id)">Grade</button>
                        <button type="button" class="btn btn-sm" (click)="toggleRelease(a)">{{ a.is_released ? 'Hide' : 'Release' }}</button>
                      </div>
                    </td>
                  </tr>
                } @empty {
                  <tr><td colspan="6" class="empty-row"><strong>No data found.</strong> No assessments created yet.</td></tr>
                }
              </tbody>
            </table>
          </div>
        }
      }
    </section>
  `,
})
export class AttendanceManageComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly attendance = inject(AttendanceService);
  private readonly academics = inject(AcademicsService);
  private readonly cdr = inject(ChangeDetectorRef);

  tab: 'attendance' | 'assessments' = 'attendance';
  batches: Batch[] = [];
  sessions: AttendanceSessionSummary[] = [];
  assessments: Assessment[] = [];
  activeSession: AttendanceSessionDetail | null = null;
  activeAssessment: AssessmentDetail | null = null;
  markingRows: MarkingRow[] = [];
  gradingRows: GradingRow[] = [];

  total = 0;
  page = 1;
  pageSize = 10;
  totalPages = 1;
  loading = true;
  saving = false;
  showSessionForm = false;
  showAssessmentForm = false;
  feedback = '';
  feedbackError = false;
  formError = '';

  readonly sessionFilter = this.fb.nonNullable.group({ batch_id: [''] });
  readonly sessionForm = this.fb.nonNullable.group({
    batch_id: ['', Validators.required],
    session_date: [new Date().toISOString().slice(0, 10), Validators.required],
    topic: [''],
  });
  readonly assessmentForm = this.fb.nonNullable.group({
    batch_id: ['', Validators.required],
    title: ['', [Validators.required, Validators.minLength(2)]],
    assessment_type: ['exam' as AssessmentType],
    assessment_date: [new Date().toISOString().slice(0, 10), Validators.required],
    max_marks: ['100', Validators.required],
    pass_marks: ['40'],
    is_released: [false],
  });

  ngOnInit(): void {
    this.academics.listBatches({ page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.batches = res.items;
        this.cdr.markForCheck();
      },
    });
    this.loadSessions();
  }

  switchTab(next: 'attendance' | 'assessments'): void {
    this.tab = next;
    this.formError = '';
    if (next === 'attendance') {
      this.loadSessions();
    } else {
      this.loadAssessments();
    }
  }

  loadSessions(): void {
    this.loading = true;
    this.attendance
      .listSessions({
        batch_id: this.sessionFilter.controls.batch_id.value,
        page: this.page,
        page_size: this.pageSize,
      })
      .subscribe({
        next: (res) => {
          this.sessions = res.items;
          this.total = res.total;
          this.totalPages = res.total_pages;
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loading = false;
          this.notify(extractApiError(err, 'Unable to load attendance sessions.'), true);
        },
      });
  }

  loadAssessments(): void {
    this.loading = true;
    this.attendance.listAssessments({ page: 1, page_size: 50 }).subscribe({
      next: (res) => {
        this.assessments = res.items;
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.loading = false;
        this.notify(extractApiError(err, 'Unable to load assessments.'), true);
      },
    });
  }

  openNewSession(): void {
    this.activeSession = null;
    this.markingRows = [];
    this.formError = '';
    this.showSessionForm = true;
    this.cdr.markForCheck();
  }

  loadRosterForNewSession(): void {
    const batchId = this.sessionForm.controls.batch_id.value;
    this.markingRows = [];
    if (!batchId) return;
    this.academics.listEnrolments({ batch_id: batchId, status: 'active', page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.markingRows = res.items
          .filter((e) => e.student)
          .map((e) => ({
            student_id: e.student!.id,
            admission_number: e.student!.admission_number,
            student_name: e.student!.full_name,
            status: 'present' as AttendanceStatus,
            remarks: '',
          }));
        this.cdr.markForCheck();
      },
    });
  }

  saveNewSession(): void {
    this.sessionForm.markAllAsTouched();
    if (this.sessionForm.invalid || this.saving) {
      if (this.sessionForm.invalid) {
        this.formError = 'Complete the required attendance session fields.';
        this.cdr.markForCheck();
      }
      return;
    }
    this.saving = true;
    this.formError = '';
    const v = this.sessionForm.getRawValue();
    this.attendance
      .createSession({
        batch_id: v.batch_id,
        session_date: v.session_date,
        topic: v.topic.trim() || null,
        records: this.markingRows.map((r) => ({
          student_id: r.student_id,
          status: r.status,
          remarks: r.remarks.trim() || null,
        })),
      })
      .subscribe({
        next: () => {
          this.saving = false;
          this.showSessionForm = false;
          this.notify('Attendance session saved.', false);
          this.loadSessions();
        },
        error: (err) => {
          this.saving = false;
          this.formError = extractApiError(err, 'Unable to save session.');
          this.cdr.markForCheck();
        },
      });
  }

  openSession(sessionId: string): void {
    this.showSessionForm = false;
    this.attendance.getSession(sessionId).subscribe({
      next: (sess) => {
        this.activeSession = sess;
        const existing = new Map(sess.records.map((r) => [r.student_id, r]));
        this.academics.listEnrolments({ batch_id: sess.batch_id, status: 'active', page: 1, page_size: 100 }).subscribe({
          next: (res) => {
            this.markingRows = res.items
              .filter((e) => e.student)
              .map((e) => {
                const prev = existing.get(e.student!.id);
                return {
                  student_id: e.student!.id,
                  admission_number: e.student!.admission_number,
                  student_name: e.student!.full_name,
                  status: prev?.status ?? 'present',
                  remarks: prev?.remarks ?? '',
                };
              });
            this.cdr.markForCheck();
          },
        });
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to open session.'), true),
    });
  }

  saveSessionUpdates(): void {
    if (!this.activeSession || this.saving) return;
    this.saving = true;
    this.formError = '';
    this.attendance
      .upsertRecords(
        this.activeSession.id,
        this.markingRows.map((r) => ({
          student_id: r.student_id,
          status: r.status,
          remarks: r.remarks.trim() || null,
        })),
      )
      .subscribe({
        next: () => {
          this.saving = false;
          this.activeSession = null;
          this.notify('Attendance updated.', false);
          this.loadSessions();
        },
        error: (err) => {
          this.saving = false;
          this.formError = extractApiError(err, 'Unable to update attendance.');
          this.cdr.markForCheck();
        },
      });
  }

  openNewAssessment(): void {
    this.activeAssessment = null;
    this.formError = '';
    this.showAssessmentForm = true;
    this.cdr.markForCheck();
  }

  saveNewAssessment(): void {
    this.assessmentForm.markAllAsTouched();
    if (this.assessmentForm.invalid || this.saving) {
      if (this.assessmentForm.invalid) {
        this.formError = 'Complete the required assessment fields.';
        this.cdr.markForCheck();
      }
      return;
    }
    this.saving = true;
    this.formError = '';
    const v = this.assessmentForm.getRawValue();
    this.attendance
      .createAssessment({
        batch_id: v.batch_id,
        title: v.title.trim(),
        assessment_type: v.assessment_type,
        assessment_date: v.assessment_date,
        max_marks: String(v.max_marks),
        pass_marks: String(v.pass_marks || '0'),
        is_released: v.is_released,
      })
      .subscribe({
        next: () => {
          this.saving = false;
          this.showAssessmentForm = false;
          this.notify('Assessment created.', false);
          this.loadAssessments();
        },
        error: (err) => {
          this.saving = false;
          this.formError = extractApiError(err, 'Unable to create assessment.');
          this.cdr.markForCheck();
        },
      });
  }

  openAssessment(id: string): void {
    this.showAssessmentForm = false;
    this.attendance.getAssessment(id).subscribe({
      next: (a) => {
        this.activeAssessment = a;
        const existing = new Map(a.results.map((r) => [r.student_id, r]));
        this.academics.listEnrolments({ batch_id: a.batch_id, status: 'active', page: 1, page_size: 100 }).subscribe({
          next: (res) => {
            this.gradingRows = res.items
              .filter((e) => e.student)
              .map((e) => {
                const prev = existing.get(e.student!.id);
                return {
                  student_id: e.student!.id,
                  admission_number: e.student!.admission_number,
                  student_name: e.student!.full_name,
                  status: prev?.status ?? 'graded',
                  marks_obtained: prev?.marks_obtained ?? '',
                  grade: prev?.grade ?? '',
                  remarks: prev?.remarks ?? '',
                };
              });
            this.cdr.markForCheck();
          },
        });
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to open assessment.'), true),
    });
  }

  saveResults(): void {
    if (!this.activeAssessment || this.saving) return;
    this.saving = true;
    const payload = this.gradingRows
      .filter((r) => r.status !== 'graded' || r.marks_obtained !== '')
      .map((r) => ({
        student_id: r.student_id,
        status: r.status,
        marks_obtained: r.status === 'graded' ? String(r.marks_obtained) : null,
        grade: r.grade.trim() || null,
        remarks: r.remarks.trim() || null,
      }));
    if (payload.length === 0) {
      this.saving = false;
      this.formError = 'Enter marks for at least one student.';
      this.cdr.markForCheck();
      return;
    }
    this.formError = '';
    this.attendance.upsertResults(this.activeAssessment.id, payload).subscribe({
      next: () => {
        this.saving = false;
        this.activeAssessment = null;
        this.notify('Results saved.', false);
        this.loadAssessments();
      },
      error: (err) => {
        this.saving = false;
        this.formError = extractApiError(err, 'Unable to save results.');
        this.cdr.markForCheck();
      },
    });
  }

  toggleRelease(a: Assessment): void {
    this.attendance.updateAssessment(a.id, { is_released: !a.is_released }).subscribe({
      next: () => {
        this.notify(a.is_released ? 'Assessment hidden from students.' : 'Assessment released to students.', false);
        this.loadAssessments();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to update release state.'), true),
    });
  }

  private notify(message: string, isError: boolean): void {
    this.feedback = message;
    this.feedbackError = isError;
    this.cdr.markForCheck();
  }
}
