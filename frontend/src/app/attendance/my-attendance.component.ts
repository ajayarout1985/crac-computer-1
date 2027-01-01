import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { extractApiError } from '../academics/academics.service';
import { AttendanceService } from './attendance.service';
import { StudentAssessmentResultEntry, StudentAttendanceSummary } from './attendance.types';

@Component({
  selector: 'cr-my-attendance',
  styleUrl: '../academics/academics.styles.scss',
  template: `
    <section class="page">
      <p class="eyebrow">STUDENT PORTAL</p>
      <h1>My Attendance &amp; Results</h1>
      <p class="subtitle">View your session-wise attendance summary and assessment results released by your institute.</p>

      @if (loading) {
        <p role="status">Loading attendance and results…</p>
      } @else if (loadError) {
        <div class="notice error" role="alert">{{ loadError }}</div>
      } @else {
        @if (summary; as s) {
          <div class="detail-grid" style="margin-top:1.25rem;">
            <div class="panel" style="margin-top:0;">
              <dt style="font-size:.75rem;color:#68778c;font-weight:700;">ATTENDANCE RATE</dt>
              <dd style="margin:.3rem 0 0;font-size:1.5rem;font-weight:750;color:#142d4e;">{{ s.attendance_percentage }}%</dd>
              <small style="color:#68778c;">{{ s.total_sessions }} session(s)</small>
            </div>
            <div class="panel" style="margin-top:0;">
              <dt style="font-size:.75rem;color:#68778c;font-weight:700;">PRESENT / LATE</dt>
              <dd style="margin:.3rem 0 0;font-size:1.5rem;font-weight:750;color:#065f46;">{{ s.present_count }} / {{ s.late_count }}</dd>
            </div>
            <div class="panel" style="margin-top:0;">
              <dt style="font-size:.75rem;color:#68778c;font-weight:700;">ABSENT / EXCUSED</dt>
              <dd style="margin:.3rem 0 0;font-size:1.5rem;font-weight:750;color:#92400e;">{{ s.absent_count }} / {{ s.excused_count }}</dd>
            </div>
          </div>

          <section class="panel">
            <h2>Session Records</h2>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Date</th><th>Batch</th><th>Topic</th><th>Status</th><th>Remarks</th></tr></thead>
                <tbody>
                  @for (e of s.entries; track e.session_id) {
                    <tr>
                      <td>{{ e.session_date }}</td>
                      <td>{{ e.batch_code }}<small>{{ e.course_title }}</small></td>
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
          </section>
        }

        <section class="panel">
          <h2>Released Assessment Results</h2>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Assessment</th><th>Batch</th><th>Date</th><th>Marks</th><th>Grade / Result</th></tr></thead>
              <tbody>
                @for (r of results; track r.assessment_id) {
                  <tr>
                    <td><strong>{{ r.title }}</strong><small>{{ r.assessment_type }}</small></td>
                    <td>{{ r.batch_code }}</td>
                    <td>{{ r.assessment_date }}</td>
                    <td>{{ r.status === 'graded' ? (r.marks_obtained + ' / ' + r.max_marks) : r.status }}</td>
                    <td>{{ r.grade || '—' }} {{ r.passed === true ? '(Pass)' : r.passed === false ? '(Fail)' : '' }}</td>
                  </tr>
                } @empty {
                  <tr><td colspan="5" class="empty-row"><strong>No data found.</strong> No assessment results have been released yet.</td></tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      }
    </section>
  `,
})
export class MyAttendanceComponent implements OnInit {
  private readonly attendance = inject(AttendanceService);
  private readonly cdr = inject(ChangeDetectorRef);

  summary: StudentAttendanceSummary | null = null;
  results: StudentAssessmentResultEntry[] = [];
  loading = true;
  loadError = '';

  ngOnInit(): void {
    this.attendance.getMyAttendance().subscribe({
      next: (s) => {
        this.summary = s;
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.loadError = extractApiError(err, 'Unable to load attendance.');
        this.loading = false;
        this.cdr.markForCheck();
      },
    });
    this.attendance.getMyResults().subscribe({
      next: (r) => {
        this.results = r;
        this.cdr.markForCheck();
      },
    });
  }
}
