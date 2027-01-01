import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { AuthService } from '../auth/auth.service';
import { AcademicsService, extractApiError } from './academics.service';
import { StudentDetail, TeacherDetail } from './academics.types';

@Component({
  selector: 'cr-my-profile',
  imports: [ReactiveFormsModule],
  styleUrl: './academics.styles.scss',
  template: `
    <section class="page">
      <p class="eyebrow">MY ACCOUNT</p>
      <h1>My Profile</h1>

      @if (loading) {
        <p role="status">Loading profile…</p>
      } @else if (loadError) {
        <div class="notice error" role="alert">{{ loadError }}</div>
      } @else if (studentProfile; as s) {
        <p class="subtitle">{{ s.admission_number }} · <span [class]="'badge badge-' + s.status">{{ s.status }}</span></p>
        @if (feedback) {
          <p class="notice" [class.success]="!feedbackError" [class.error]="feedbackError" role="status">{{ feedback }}</p>
        }

        <div class="tabs" role="tablist">
          <button type="button" role="tab" class="tab-btn" [class.active]="tab === 'overview'" (click)="tab = 'overview'">Overview</button>
          <button type="button" role="tab" class="tab-btn" [class.active]="tab === 'enrolments'" (click)="tab = 'enrolments'">Enrolled Courses ({{ s.enrolments.length }})</button>
          <button type="button" role="tab" class="tab-btn" [class.active]="tab === 'contact'" (click)="tab = 'contact'">Update Contact</button>
        </div>

        @switch (tab) {
          @case ('overview') {
            <section class="panel">
              <dl class="detail-grid">
                <div class="detail-item"><dt>Full name</dt><dd>{{ s.full_name }}</dd></div>
                <div class="detail-item"><dt>Admission #</dt><dd>{{ s.admission_number }}</dd></div>
                <div class="detail-item"><dt>Phone</dt><dd>{{ s.phone }}</dd></div>
                <div class="detail-item"><dt>Email</dt><dd>{{ s.email || '—' }}</dd></div>
                <div class="detail-item"><dt>Joining date</dt><dd>{{ s.joining_date }}</dd></div>
                <div class="detail-item span-all"><dt>Address</dt><dd>{{ s.address || '—' }}</dd></div>
              </dl>
            </section>
          }
          @case ('enrolments') {
            <section class="panel">
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Course</th><th>Batch</th><th>Instructor</th><th>Schedule</th><th>Status</th></tr></thead>
                  <tbody>
                    @for (e of s.enrolments; track e.id) {
                      <tr>
                        <td><strong>{{ e.batch?.course?.title ?? '—' }}</strong></td>
                        <td>{{ e.batch?.code }} — {{ e.batch?.name }}</td>
                        <td>{{ e.batch?.teacher?.full_name ?? 'TBA' }}</td>
                        <td>{{ e.batch?.schedule ?? '—' }}</td>
                        <td><span [class]="'badge badge-' + e.status">{{ e.status }}</span></td>
                      </tr>
                    } @empty {
                      <tr><td colspan="5" class="empty-row"><strong>No data found.</strong> No enrolments found.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            </section>
          }
          @case ('contact') {
            <section class="panel entry-modal" role="dialog" aria-modal="true" aria-label="Update contact details">
              <p class="subtitle">You may update your contact details below. Sensitive changes require admin approval.</p>
              @if (feedback && feedbackError) {
                <p class="notice error" role="alert">{{ feedback }}</p>
              }
              <form [formGroup]="contactForm" (ngSubmit)="saveContact()" style="margin-top:0.75rem;">
                <div class="form-grid">
                  <label>Phone<input type="tel" formControlName="phone" /></label>
                  <label>Alternate phone<input type="tel" formControlName="alternate_phone" /></label>
                  <label>Email<input type="email" formControlName="email" /></label>
                  <label>Emergency contact name<input formControlName="emergency_contact_name" /></label>
                  <label>Emergency contact phone<input type="tel" formControlName="emergency_contact_phone" /></label>
                  <label class="span-all">Address<textarea formControlName="address" rows="2"></textarea></label>
                </div>
                <div class="form-actions">
                  <button type="submit" class="btn btn-primary" [disabled]="saving">Save contact details</button>
                  <button type="button" class="btn" (click)="tab = 'overview'">Cancel</button>
                </div>
              </form>
            </section>
          }
        }
      } @else if (teacherProfile; as t) {
        <p class="subtitle">{{ t.designation || 'Teacher' }} · <span [class]="'badge badge-' + t.employment_status">{{ t.employment_status }}</span></p>
        <section class="panel">
          <h2>Assigned Batches</h2>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Batch</th><th>Course</th><th>Schedule</th><th>Enrolled / Capacity</th><th>Status</th></tr></thead>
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
                  <tr><td colspan="5" class="empty-row"><strong>No data found.</strong> No batches assigned yet.</td></tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      }
    </section>
  `,
})
export class MyProfileComponent implements OnInit {
  private readonly auth = inject(AuthService);
  private readonly academics = inject(AcademicsService);
  private readonly fb = inject(FormBuilder);
  private readonly cdr = inject(ChangeDetectorRef);

  studentProfile: StudentDetail | null = null;
  teacherProfile: TeacherDetail | null = null;
  tab: 'overview' | 'enrolments' | 'contact' = 'overview';
  loading = true;
  loadError = '';
  feedback = '';
  feedbackError = false;
  saving = false;

  readonly contactForm = this.fb.nonNullable.group({
    phone: [''],
    alternate_phone: [''],
    email: ['', Validators.email],
    emergency_contact_name: [''],
    emergency_contact_phone: [''],
    address: [''],
  });

  ngOnInit(): void {
    const role = this.auth.currentUser?.role;
    if (role === 'teacher') {
      this.academics.getMyTeacherProfile().subscribe({
        next: (t) => {
          this.teacherProfile = t;
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loadError = extractApiError(err, 'No teacher profile is linked to this account.');
          this.loading = false;
          this.cdr.markForCheck();
        },
      });
    } else {
      this.academics.getMyStudentProfile().subscribe({
        next: (s) => {
          this.studentProfile = s;
          this.contactForm.reset({
            phone: s.phone,
            alternate_phone: s.alternate_phone ?? '',
            email: s.email ?? '',
            emergency_contact_name: s.emergency_contact_name ?? '',
            emergency_contact_phone: s.emergency_contact_phone ?? '',
            address: s.address ?? '',
          });
          this.loading = false;
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.loadError = extractApiError(err, 'No student profile is linked to this account.');
          this.loading = false;
          this.cdr.markForCheck();
        },
      });
    }
  }

  saveContact(): void {
    this.contactForm.markAllAsTouched();
    if (this.contactForm.invalid || this.saving) {
      if (this.contactForm.invalid) {
        this.feedback = 'Please correct the contact details and try again.';
        this.feedbackError = true;
      }
      return;
    }
    this.saving = true;
    this.feedback = '';
    this.feedbackError = false;
    const v = this.contactForm.getRawValue();
    this.academics
      .updateMyStudentContact({
        phone: v.phone.trim() || undefined,
        alternate_phone: v.alternate_phone.trim() || null,
        email: v.email.trim() || null,
        emergency_contact_name: v.emergency_contact_name.trim() || null,
        emergency_contact_phone: v.emergency_contact_phone.trim() || null,
        address: v.address.trim() || null,
      })
      .subscribe({
        next: (s) => {
          this.studentProfile = s;
          this.saving = false;
          this.feedback = 'Contact details updated.';
          this.feedbackError = false;
          this.tab = 'overview';
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.saving = false;
          this.feedback = extractApiError(err, 'Unable to update contact details.');
          this.feedbackError = true;
          this.cdr.markForCheck();
        },
      });
  }
}
