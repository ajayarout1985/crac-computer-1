import { DatePipe } from '@angular/common';
import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { AttendanceService } from '../attendance/attendance.service';
import {
  StudentAssessmentResultEntry,
  StudentAttendanceSummary,
} from '../attendance/attendance.types';
import { CertificatesService } from '../certificates/certificates.service';
import { CertificateListItem } from '../certificates/certificates.types';
import { AuthService } from '../auth/auth.service';
import { FinanceService, triggerBlobDownload } from '../finance/finance.service';
import { StudentFeeSummary } from '../finance/finance.types';
import { AcademicsService, extractApiError } from './academics.service';
import {
  Batch,
  BatchCapacityInfo,
  BatchStudent,
  StudentDetail,
  StudentStatus,
} from './academics.types';

type ProfileTab =
  | 'overview'
  | 'enrolments'
  | 'fees'
  | 'payments'
  | 'attendance'
  | 'assessments'
  | 'documents'
  | 'certificates';

@Component({
  selector: 'cr-student-profile',
  imports: [ReactiveFormsModule, RouterLink, DatePipe],
  styleUrl: './academics.styles.scss',
  template: `
    <section class="page">
      <a class="back-link" routerLink="/app/students">← Back to students</a>

      @if (loading) {
        <p role="status">Loading student profile…</p>
      } @else if (loadError) {
        <div class="notice error" role="alert">{{ loadError }}</div>
      } @else if (student; as s) {
        <header class="page-header">
          <div>
            <p class="eyebrow">{{ s.admission_number }}</p>
            <h1>{{ s.full_name }}</h1>
            <p class="subtitle">
              <span [class]="'badge badge-' + s.status">{{ s.status }}</span>
              @if (s.is_archived) {
                <span class="badge badge-archived" style="margin-left:0.4rem;">Archived</span>
              }
              · Joined {{ s.joining_date }}
            </p>
          </div>
          @if (isAdmin) {
            <div class="actions-cell">
              @if (!s.is_archived) {
                <button type="button" class="btn" (click)="archiveStudent()">Archive</button>
              } @else {
                <button type="button" class="btn" (click)="restoreStudent()">Restore</button>
              }
              @if (s.enrolments.length === 0) {
                <button type="button" class="btn btn-danger" (click)="deleteStudent()">Delete</button>
              }
            </div>
          }
        </header>

        @if (feedback) {
          <p class="notice" [class.success]="!feedbackError" [class.error]="feedbackError" role="status">
            {{ feedback }}
          </p>
        }

        <div class="tabs" role="tablist" aria-label="Student profile tabs">
          @for (tab of tabs; track tab.key) {
            <button
              type="button"
              role="tab"
              class="tab-btn"
              [class.active]="activeTab === tab.key"
              [attr.aria-selected]="activeTab === tab.key"
              (click)="activeTab = tab.key"
            >
              {{ tab.label }}
            </button>
          }
        </div>

        @switch (activeTab) {
          @case ('overview') {
            <section
              class="panel"
              [class.entry-modal]="editing"
              [attr.role]="editing ? 'dialog' : 'tabpanel'"
              [attr.aria-modal]="editing ? 'true' : null"
              aria-labelledby="student-overview-heading"
            >
              <div style="display:flex;align-items:center;justify-content:space-between;">
                <h2 id="student-overview-heading">Profile Overview</h2>
                @if (canEditStudent && !editing) {
                  <button type="button" class="btn btn-sm" (click)="startEdit()">Edit profile</button>
                }
              </div>

              @if (!editing) {
                <dl class="detail-grid">
                  <div class="detail-item"><dt>Admission #</dt><dd>{{ s.admission_number }}</dd></div>
                  <div class="detail-item"><dt>Full name</dt><dd>{{ s.full_name }}</dd></div>
                  <div class="detail-item"><dt>Guardian name</dt><dd>{{ s.guardian_name || '—' }}</dd></div>
                  <div class="detail-item"><dt>Date of birth</dt><dd>{{ s.date_of_birth || '—' }}</dd></div>
                  <div class="detail-item"><dt>Phone</dt><dd>{{ s.phone }}</dd></div>
                  <div class="detail-item"><dt>Alternate phone</dt><dd>{{ s.alternate_phone || '—' }}</dd></div>
                  <div class="detail-item"><dt>Email</dt><dd>{{ s.email || '—' }}</dd></div>
                  <div class="detail-item"><dt>Emergency contact</dt><dd>{{ s.emergency_contact_name || '—' }} {{ s.emergency_contact_phone ? '(' + s.emergency_contact_phone + ')' : '' }}</dd></div>
                  <div class="detail-item span-all"><dt>Address</dt><dd>{{ s.address || '—' }}</dd></div>
                  <div class="detail-item span-all"><dt>Notes</dt><dd>{{ s.notes || '—' }}</dd></div>
                  @if (s.is_archived && s.archived_reason) {
                    <div class="detail-item span-all"><dt>Archive reason</dt><dd>{{ s.archived_reason }}</dd></div>
                  }
                </dl>
              } @else {
                @if (feedback && feedbackError) {
                  <p class="notice error" role="alert">{{ feedback }}</p>
                }
                <form [formGroup]="editForm" (ngSubmit)="saveEdit()">
                  <div class="form-grid">
                    <label>Full name *<input formControlName="full_name" /></label>
                    <label>Guardian name<input formControlName="guardian_name" /></label>
                    <label>Date of birth<input type="date" formControlName="date_of_birth" /></label>
                    <label>Phone *<input type="tel" formControlName="phone" /></label>
                    <label>Alternate phone<input type="tel" formControlName="alternate_phone" /></label>
                    <label>Email<input type="email" formControlName="email" /></label>
                    <label>
                      Status
                      <select formControlName="status">
                        <option value="active">Active</option>
                        <option value="completed">Completed</option>
                        <option value="discontinued">Discontinued</option>
                        <option value="suspended">Suspended</option>
                      </select>
                    </label>
                    <label>Emergency contact name<input formControlName="emergency_contact_name" /></label>
                    <label>Emergency contact phone<input type="tel" formControlName="emergency_contact_phone" /></label>
                    <label class="span-all">Address<textarea formControlName="address" rows="2"></textarea></label>
                    <label class="span-all">Notes<textarea formControlName="notes" rows="2"></textarea></label>
                  </div>
                  <div class="form-actions">
                    <button type="submit" class="btn btn-primary" [disabled]="saving">Save changes</button>
                    <button type="button" class="btn" (click)="editing = false">Cancel</button>
                  </div>
                </form>
              }
            </section>
          }

          @case ('enrolments') {
            <section class="panel" role="tabpanel">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;">
                <h2>Course &amp; Batch Enrolments</h2>
                @if (canEnrol && !s.is_archived) {
                  <button type="button" class="btn btn-primary btn-sm" (click)="openEnrolForm()">
                    + Enrol in batch
                  </button>
                }
              </div>

              @if (showEnrolForm) {
                <form class="panel entry-modal" role="dialog" aria-modal="true" aria-label="Enroll student in a batch" [formGroup]="enrolForm" (ngSubmit)="enrol()">
                  @if (feedback && feedbackError) {
                    <p class="notice error" role="alert">{{ feedback }}</p>
                  }
                  <div class="form-grid">
                    <label class="span-all">
                      Batch *
                      <select formControlName="batch_id" (change)="onBatchSelected()">
                        <option value="">Select active batch</option>
                        @for (b of availableBatches; track b.id) {
                          <option [value]="b.id">
                            {{ b.code }} — {{ b.name }} ({{ b.course?.title }}) · {{ b.enrolled_count }}/{{ b.capacity }} seats
                          </option>
                        }
                      </select>
                    </label>
                    @if (selectedCapacity; as cap) {
                      <div class="span-all notice" [class.warning]="cap.at_capacity" [class.success]="!cap.at_capacity">
                        Capacity check for <strong>{{ cap.batch_code }}</strong>:
                        {{ cap.current_enrolled }} / {{ cap.capacity }} active seats
                        @if (cap.at_capacity) {
                          — <strong>Batch is full.</strong>
                          @if (isAdmin) {
                            Authorized override is required below.
                          } @else {
                            Contact an administrator for a capacity override.
                          }
                        } @else {
                          ({{ cap.available_slots }} slot{{ cap.available_slots === 1 ? '' : 's' }} available)
                        }
                      </div>
                    }
                    <label>Agreed fee (INR)<input type="number" min="0" step="0.01" formControlName="agreed_fee" /></label>
                    <label>Discount (INR)<input type="number" min="0" step="0.01" formControlName="discount_amount" /></label>
                    <label>Enrolment date<input type="date" formControlName="enrolment_date" /></label>
                    <label class="span-all">Notes<input formControlName="notes" placeholder="Optional note" /></label>
                    @if (selectedCapacity?.at_capacity && isAdmin) {
                      <label class="checkbox-row span-all">
                        <input type="checkbox" formControlName="capacity_override" />
                        Authorize capacity override
                      </label>
                      <label class="span-all">
                        Override reason *
                        <input formControlName="capacity_override_reason" placeholder="Reason for exceeding batch capacity" />
                      </label>
                    }
                  </div>
                  <div class="form-actions">
                    <button type="submit" class="btn btn-primary" [disabled]="saving">Confirm enrolment</button>
                    <button type="button" class="btn" (click)="showEnrolForm = false">Cancel</button>
                  </div>
                </form>
              }

              <div class="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Course / Batch</th>
                      <th>Schedule</th>
                      <th>Enrolled on</th>
                      <th>Fee / Discount / Net</th>
                      <th>Status</th>
                      @if (isAdmin) {
                        <th>Actions</th>
                      }
                    </tr>
                  </thead>
                  <tbody>
                    @for (e of s.enrolments; track e.id) {
                      <tr>
                        <td>
                          <strong>{{ e.batch?.course?.title ?? '—' }}</strong>
                          <small>{{ e.batch?.code }} — {{ e.batch?.name }}</small>
                        </td>
                        <td>{{ e.batch?.schedule ?? '—' }}</td>
                        <td>{{ e.enrolment_date }}</td>
                        <td>
                          INR {{ e.net_fee }}
                          <small>Agreed {{ e.agreed_fee }} · Discount {{ e.discount_amount }}</small>
                        </td>
                        <td>
                          <span [class]="'badge badge-' + e.status">{{ e.status }}</span>
                          @if (e.capacity_override) {
                            <small>Capacity override</small>
                          }
                        </td>
                        @if (isAdmin) {
                          <td>
                            <div class="actions-cell">
                              @if (e.status === 'active') {
                                <button type="button" class="btn btn-sm btn-danger" (click)="withdraw(e)">Withdraw</button>
                              }
                            </div>
                          </td>
                        }
                      </tr>
                    } @empty {
                      <tr><td [attr.colspan]="isAdmin ? 6 : 5" class="empty-row"><strong>No data found.</strong> No enrolments recorded yet.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            </section>
          }

          @case ('fees') {
            <section class="panel" role="tabpanel">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;">
                <h2>Fee Plans &amp; Balance</h2>
                @if (canViewFinance) {
                  <a class="btn btn-sm btn-primary" routerLink="/app/fees">Manage in Fees &amp; Payments</a>
                }
              </div>
              @if (!canViewFinance) {
                <p class="subtitle">Financial records are not accessible to teacher accounts.</p>
              } @else if (feeSummary; as fs) {
                <dl class="detail-grid" style="margin-bottom:1rem;">
                  <div class="detail-item"><dt>Net Payable</dt><dd><strong>{{ fs.currency }} {{ fs.total_net_payable }}</strong></dd></div>
                  <div class="detail-item"><dt>Net Collected</dt><dd>{{ fs.currency }} {{ fs.total_net_collected }}</dd></div>
                  <div class="detail-item"><dt>Outstanding</dt><dd><strong>{{ fs.currency }} {{ fs.total_outstanding }}</strong></dd></div>
                </dl>
                @for (plan of fs.fee_plans; track plan.id) {
                  <p class="subtitle" style="margin-top:.75rem;">
                    <strong>{{ plan.batch_code }} — {{ plan.course_title }}</strong> · Outstanding {{ plan.currency }} {{ plan.outstanding_balance }}
                  </p>
                  <div class="table-wrap">
                    <table>
                      <thead><tr><th>#</th><th>Due</th><th>Amount</th><th>Paid</th><th>Remaining</th><th>Status</th></tr></thead>
                      <tbody>
                        @for (i of plan.installments; track i.id) {
                          <tr>
                            <td>{{ i.sequence }}</td>
                            <td>{{ i.due_date }}</td>
                            <td>{{ plan.currency }} {{ i.amount }}</td>
                            <td>{{ plan.currency }} {{ i.net_paid_amount }}</td>
                            <td><strong>{{ plan.currency }} {{ i.remaining_amount }}</strong></td>
                            <td><span [class]="'badge badge-' + i.status">{{ i.status }}</span></td>
                          </tr>
                        }
                      </tbody>
                    </table>
                  </div>
                } @empty {
                  <p class="empty-row"><strong>No data found.</strong> No fee plans created for this student yet.</p>
                }
              } @else {
                <p class="subtitle"><strong>No data found.</strong> Fee summary is empty.</p>
              }
            </section>
          }

          @case ('payments') {
            <section class="panel" role="tabpanel">
              <h2>Payments &amp; Receipts</h2>
              @if (!canViewFinance) {
                <p class="subtitle">Financial records are not accessible to teacher accounts.</p>
              } @else if (feeSummary && feeSummary.payments.length > 0) {
                <div class="table-wrap">
                  <table>
                    <thead><tr><th>Payment #</th><th>Batch</th><th>Method</th><th>Amount</th><th>Date</th><th>Receipt</th></tr></thead>
                    <tbody>
                      @for (p of feeSummary.payments; track p.id) {
                        <tr>
                          <td><strong>{{ p.payment_number }}</strong><small>{{ p.receipt?.receipt_number }}</small></td>
                          <td>{{ p.batch_code }}</td>
                          <td>{{ p.payment_method }}<small>{{ p.reference_number || '—' }}</small></td>
                          <td>{{ p.currency }} {{ p.amount }}</td>
                          <td>{{ p.paid_at | date: 'medium' }}</td>
                          <td>
                            @if (p.receipt) {
                              <button type="button" class="btn btn-sm" (click)="downloadReceipt(p.receipt!.id, p.receipt!.receipt_number)">PDF</button>
                            }
                          </td>
                        </tr>
                      }
                    </tbody>
                  </table>
                </div>
              } @else {
                <p class="empty-row"><strong>No data found.</strong> No payments posted yet.</p>
              }
            </section>
          }

          @case ('attendance') {
            <section class="panel" role="tabpanel">
              <h2>Attendance</h2>
              @if (!canViewAttendance) {
                <p class="subtitle">Attendance records are not available to accountant accounts.</p>
              } @else if (attendanceSummary; as att) {
                <dl class="detail-grid" style="margin-bottom:1rem;">
                  <div class="detail-item"><dt>Rate</dt><dd><strong>{{ att.attendance_percentage }}%</strong></dd></div>
                  <div class="detail-item"><dt>Present / Late</dt><dd>{{ att.present_count }} / {{ att.late_count }}</dd></div>
                  <div class="detail-item"><dt>Absent / Excused</dt><dd>{{ att.absent_count }} / {{ att.excused_count }}</dd></div>
                </dl>
                <div class="table-wrap">
                  <table>
                    <thead><tr><th>Date</th><th>Batch</th><th>Topic</th><th>Status</th><th>Remarks</th></tr></thead>
                    <tbody>
                      @for (e of att.entries; track e.session_id) {
                        <tr>
                          <td>{{ e.session_date }}</td>
                          <td>{{ e.batch_code }}</td>
                          <td>{{ e.topic || '—' }}</td>
                          <td><span [class]="'badge badge-' + (e.status === 'present' ? 'active' : e.status === 'excused' ? 'planned' : 'suspended')">{{ e.status }}</span></td>
                          <td>{{ e.remarks || '—' }}</td>
                        </tr>
                      } @empty {
                        <tr><td colspan="5" class="empty-row"><strong>No data found.</strong> No attendance sessions recorded yet.</td></tr>
                      }
                    </tbody>
                  </table>
                </div>
              } @else {
                <p class="empty-row"><strong>No data found.</strong></p>
              }
            </section>
          }

          @case ('assessments') {
            <section class="panel" role="tabpanel">
              <h2>Assessments &amp; Results</h2>
              @if (!canViewAttendance) {
                <p class="subtitle">Assessment records are not available to accountant accounts.</p>
              } @else if (assessmentResults.length > 0) {
                <div class="table-wrap">
                  <table>
                    <thead><tr><th>Assessment</th><th>Batch</th><th>Date</th><th>Marks</th><th>Grade</th></tr></thead>
                    <tbody>
                      @for (r of assessmentResults; track r.assessment_id) {
                        <tr>
                          <td><strong>{{ r.title }}</strong><small>{{ r.assessment_type }}</small></td>
                          <td>{{ r.batch_code }}</td>
                          <td>{{ r.assessment_date }}</td>
                          <td>{{ r.status === 'graded' ? (r.marks_obtained + ' / ' + r.max_marks) : r.status }}</td>
                          <td>{{ r.grade || '—' }}</td>
                        </tr>
                      }
                    </tbody>
                  </table>
                </div>
              } @else {
                <p class="empty-row"><strong>No data found.</strong> No assessment results recorded yet.</p>
              }
            </section>
          }

          @case ('documents') {
            <section class="panel" role="tabpanel">
              <h2>Documents</h2>
              <p class="subtitle">Authorized student document uploads will be enabled in a later phase.</p>
            </section>
          }

          @case ('certificates') {
            <section class="panel" role="tabpanel">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;">
                <h2>Certificates</h2>
                @if (isAdmin) {
                  <a class="btn btn-sm btn-primary" routerLink="/app/certificates">Manage Certificates</a>
                }
              </div>
              @if (!isAdmin) {
                <p class="subtitle">Certificate management is restricted to administrators.</p>
              } @else if (certificates.length > 0) {
                <div class="table-wrap">
                  <table>
                    <thead><tr><th>Certificate #</th><th>Course</th><th>Issue Date</th><th>Status</th><th>PDF</th></tr></thead>
                    <tbody>
                      @for (c of certificates; track c.id) {
                        <tr>
                          <td><strong>{{ c.certificate_number }}</strong></td>
                          <td>{{ c.course_name }}<small>{{ c.grade ? 'Grade: ' + c.grade : '' }}</small></td>
                          <td>{{ c.issue_date }}</td>
                          <td><span class="badge" [class.badge-active]="c.status === 'issued'" [class.badge-planned]="c.status === 'draft'" [class.badge-suspended]="c.status === 'revoked'">{{ c.status }}</span></td>
                          <td>
                            @if (c.has_pdf) {
                              <button type="button" class="btn btn-sm" (click)="downloadCertificate(c)">PDF</button>
                            }
                          </td>
                        </tr>
                      }
                    </tbody>
                  </table>
                </div>
              } @else {
                <p class="empty-row"><strong>No data found.</strong> No certificates created for this student yet.</p>
              }
            </section>
          }
        }
      }
    </section>
  `,
})
export class StudentProfileComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly fb = inject(FormBuilder);
  private readonly academics = inject(AcademicsService);
  private readonly finance = inject(FinanceService);
  private readonly attendance = inject(AttendanceService);
  private readonly certs = inject(CertificatesService);
  private readonly auth = inject(AuthService);
  private readonly cdr = inject(ChangeDetectorRef);

  readonly tabs: { key: ProfileTab; label: string }[] = [
    { key: 'overview', label: 'Overview' },
    { key: 'enrolments', label: 'Enrolments' },
    { key: 'fees', label: 'Fees' },
    { key: 'payments', label: 'Payments' },
    { key: 'attendance', label: 'Attendance' },
    { key: 'assessments', label: 'Assessments' },
    { key: 'documents', label: 'Documents' },
    { key: 'certificates', label: 'Certificates' },
  ];

  studentId = '';
  student: StudentDetail | null = null;
  feeSummary: StudentFeeSummary | null = null;
  attendanceSummary: StudentAttendanceSummary | null = null;
  assessmentResults: StudentAssessmentResultEntry[] = [];
  certificates: CertificateListItem[] = [];
  activeTab: ProfileTab = 'overview';
  loading = true;
  loadError = '';
  feedback = '';
  feedbackError = false;
  editing = false;
  showEnrolForm = false;
  saving = false;
  availableBatches: Batch[] = [];
  selectedCapacity: BatchCapacityInfo | null = null;

  readonly editForm = this.fb.nonNullable.group({
    full_name: ['', Validators.required],
    guardian_name: [''],
    date_of_birth: [''],
    phone: ['', Validators.required],
    alternate_phone: [''],
    email: ['', Validators.email],
    status: ['active' as StudentStatus],
    emergency_contact_name: [''],
    emergency_contact_phone: [''],
    address: [''],
    notes: [''],
  });

  readonly enrolForm = this.fb.nonNullable.group({
    batch_id: ['', Validators.required],
    enrolment_date: [new Date().toISOString().slice(0, 10)],
    agreed_fee: ['0.00'],
    discount_amount: ['0.00'],
    capacity_override: [false],
    capacity_override_reason: [''],
    notes: [''],
  });

  get isAdmin(): boolean {
    const role = this.auth.currentUser?.role;
    return role === 'super_admin' || role === 'admin';
  }

  get canEditStudent(): boolean {
    const role = this.auth.currentUser?.role;
    return role === 'super_admin' || role === 'admin' || role === 'accountant';
  }

  get canEnrol(): boolean {
    return this.canEditStudent;
  }

  get canViewFinance(): boolean {
    return this.canEditStudent;
  }

  get canViewAttendance(): boolean {
    const role = this.auth.currentUser?.role;
    return role === 'super_admin' || role === 'admin' || role === 'teacher';
  }

  ngOnInit(): void {
    this.studentId = this.route.snapshot.paramMap.get('id') ?? '';
    this.load();
  }

  load(): void {
    this.loading = true;
    this.loadError = '';
    this.academics.getStudent(this.studentId).subscribe({
      next: (detail) => {
        this.student = detail;
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.loadError = extractApiError(err, 'Unable to load student profile.');
        this.loading = false;
        this.cdr.markForCheck();
      },
    });
    if (this.canViewFinance) {
      this.finance.getStudentFeeSummary(this.studentId).subscribe({
        next: (summary) => {
          this.feeSummary = summary;
          this.cdr.markForCheck();
        },
      });
    }
    if (this.canViewAttendance) {
      this.attendance.getStudentAttendance(this.studentId).subscribe({
        next: (att) => {
          this.attendanceSummary = att;
          this.cdr.markForCheck();
        },
      });
      this.attendance.getStudentResults(this.studentId).subscribe({
        next: (results) => {
          this.assessmentResults = results;
          this.cdr.markForCheck();
        },
      });
    }
    if (this.isAdmin) {
      this.certs.listCertificates({ student_id: this.studentId, page: 1, page_size: 50 }).subscribe({
        next: (res) => {
          this.certificates = res.items;
          this.cdr.markForCheck();
        },
      });
    }
  }

  startEdit(): void {
    if (!this.student) return;
    this.editForm.reset({
      full_name: this.student.full_name,
      guardian_name: this.student.guardian_name ?? '',
      date_of_birth: this.student.date_of_birth ?? '',
      phone: this.student.phone,
      alternate_phone: this.student.alternate_phone ?? '',
      email: this.student.email ?? '',
      status: this.student.status,
      emergency_contact_name: this.student.emergency_contact_name ?? '',
      emergency_contact_phone: this.student.emergency_contact_phone ?? '',
      address: this.student.address ?? '',
      notes: this.student.notes ?? '',
    });
    this.editing = true;
  }

  saveEdit(): void {
    this.editForm.markAllAsTouched();
    if (this.editForm.invalid || !this.student || this.saving) {
      if (this.editForm.invalid) this.notify('Please correct the highlighted student details.', true);
      return;
    }
    this.saving = true;
    const v = this.editForm.getRawValue();
    this.academics
      .updateStudent(this.student.id, {
        full_name: v.full_name.trim(),
        guardian_name: v.guardian_name.trim() || null,
        date_of_birth: v.date_of_birth || null,
        phone: v.phone.trim(),
        alternate_phone: v.alternate_phone.trim() || null,
        email: v.email.trim() || null,
        status: v.status,
        emergency_contact_name: v.emergency_contact_name.trim() || null,
        emergency_contact_phone: v.emergency_contact_phone.trim() || null,
        address: v.address.trim() || null,
        notes: v.notes.trim() || null,
      })
      .subscribe({
        next: () => {
          this.saving = false;
          this.editing = false;
          this.notify('Student profile updated.', false);
          this.load();
        },
        error: (err) => {
          this.saving = false;
          this.notify(extractApiError(err, 'Unable to update student.'), true);
        },
      });
  }

  openEnrolForm(): void {
    this.selectedCapacity = null;
    this.enrolForm.reset({
      batch_id: '',
      enrolment_date: new Date().toISOString().slice(0, 10),
      agreed_fee: '0.00',
      discount_amount: '0.00',
      capacity_override: false,
      capacity_override_reason: '',
      notes: '',
    });
    this.academics.listBatches({ status: 'active', page: 1, page_size: 100 }).subscribe({
      next: (res) => {
        this.availableBatches = res.items;
        this.showEnrolForm = true;
        this.cdr.markForCheck();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to load batches.'), true),
    });
  }

  onBatchSelected(): void {
    const batchId = this.enrolForm.controls.batch_id.value;
    this.selectedCapacity = null;
    if (!batchId) return;
    const match = this.availableBatches.find((b) => b.id === batchId);
    if (match?.course?.fee_amount) {
      this.enrolForm.controls.agreed_fee.setValue(match.course.fee_amount);
    }
    this.academics.getBatchCapacity(batchId).subscribe({
      next: (cap) => {
        this.selectedCapacity = cap;
        this.cdr.markForCheck();
      },
    });
  }

  enrol(): void {
    this.enrolForm.markAllAsTouched();
    if (this.enrolForm.invalid || !this.student || this.saving) {
      if (this.enrolForm.invalid) this.notify('Please complete the required enrolment fields.', true);
      return;
    }
    const v = this.enrolForm.getRawValue();
    this.saving = true;
    this.academics
      .enrolStudent({
        student_id: this.student.id,
        batch_id: v.batch_id,
        enrolment_date: v.enrolment_date || null,
        agreed_fee: String(v.agreed_fee || '0.00'),
        discount_amount: String(v.discount_amount || '0.00'),
        capacity_override: v.capacity_override,
        capacity_override_reason: v.capacity_override_reason.trim() || null,
        notes: v.notes.trim() || null,
      })
      .subscribe({
        next: () => {
          this.saving = false;
          this.showEnrolForm = false;
          this.notify('Student enrolled successfully.', false);
          this.load();
        },
        error: (err) => {
          this.saving = false;
          this.notify(extractApiError(err, 'Unable to enrol student.'), true);
        },
      });
  }

  withdraw(enrolment: BatchStudent): void {
    if (!confirm(`Withdraw student from batch ${enrolment.batch?.code ?? ''}?`)) return;
    this.academics.withdrawEnrolment(enrolment.id).subscribe({
      next: () => {
        this.notify('Enrolment marked as withdrawn.', false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to withdraw enrolment.'), true),
    });
  }

  archiveStudent(): void {
    if (!this.student) return;
    const reason = prompt('Optional archival reason:') ?? undefined;
    if (!confirm(`Archive ${this.student.full_name}?`)) return;
    this.academics.archiveStudent(this.student.id, reason).subscribe({
      next: () => {
        this.notify('Student archived.', false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to archive student.'), true),
    });
  }

  restoreStudent(): void {
    if (!this.student) return;
    this.academics.restoreStudent(this.student.id).subscribe({
      next: () => {
        this.notify('Student restored.', false);
        this.load();
      },
      error: (err) => this.notify(extractApiError(err, 'Unable to restore student.'), true),
    });
  }

  deleteStudent(): void {
    if (!this.student) return;
    if (!confirm(`Permanently delete unused profile ${this.student.admission_number}?`)) return;
    this.academics.deleteStudent(this.student.id).subscribe({
      next: () => void this.router.navigateByUrl('/app/students'),
      error: (err) => this.notify(extractApiError(err, 'Unable to delete student.'), true),
    });
  }

  downloadReceipt(receiptId: string, receiptNumber: string): void {
    this.finance.downloadReceiptPdf(receiptId).subscribe({
      next: (blob) => triggerBlobDownload(blob, `${receiptNumber}.pdf`),
      error: (err) => this.notify(extractApiError(err, 'Unable to download receipt PDF.'), true),
    });
  }

  downloadCertificate(cert: CertificateListItem): void {
    this.certs.downloadPdf(cert.id).subscribe({
      next: (blob) => triggerBlobDownload(blob, `${cert.certificate_number}.pdf`),
      error: (err) => this.notify(extractApiError(err, 'Unable to download certificate PDF.'), true),
    });
  }

  private notify(message: string, isError: boolean): void {
    this.feedback = message;
    this.feedbackError = isError;
    this.cdr.markForCheck();
  }
}
