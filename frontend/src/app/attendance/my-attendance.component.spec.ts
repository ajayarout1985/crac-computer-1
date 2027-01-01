import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { AttendanceService } from './attendance.service';
import { MyAttendanceComponent } from './my-attendance.component';

describe('MyAttendanceComponent', () => {
  it('renders attendance summary and released results', () => {
    TestBed.configureTestingModule({
      imports: [MyAttendanceComponent],
      providers: [
        {
          provide: AttendanceService,
          useValue: {
            getMyAttendance: () =>
              of({
                student_id: 's1',
                admission_number: 'CRAC-2026-001',
                full_name: 'Asha Das',
                total_sessions: 4,
                present_count: 3,
                absent_count: 1,
                late_count: 0,
                excused_count: 0,
                attendance_percentage: '75.00',
                entries: [],
              }),
            getMyResults: () =>
              of([
                {
                  assessment_id: 'a1',
                  batch_code: 'DCA-M1',
                  course_title: 'DCA',
                  title: 'Midterm Practical',
                  assessment_type: 'practical',
                  assessment_date: '2026-01-15',
                  max_marks: '100.00',
                  pass_marks: '40.00',
                  status: 'graded',
                  marks_obtained: '88.00',
                  grade: 'A',
                  passed: true,
                  remarks: null,
                },
              ]),
          },
        },
      ],
    });
    const fixture = TestBed.createComponent(MyAttendanceComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('75.00%');
    expect(text).toContain('Midterm Practical');
    expect(text).toContain('88.00 / 100.00');
  });

  it('shows default No data found state when empty', () => {
    TestBed.configureTestingModule({
      imports: [MyAttendanceComponent],
      providers: [
        {
          provide: AttendanceService,
          useValue: {
            getMyAttendance: () =>
              of({
                student_id: 's1',
                admission_number: 'CRAC-2026-001',
                full_name: 'Asha Das',
                total_sessions: 0,
                present_count: 0,
                absent_count: 0,
                late_count: 0,
                excused_count: 0,
                attendance_percentage: '0.00',
                entries: [],
              }),
            getMyResults: () => of([]),
          },
        },
      ],
    });
    const fixture = TestBed.createComponent(MyAttendanceComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('No data found.');
  });
});
