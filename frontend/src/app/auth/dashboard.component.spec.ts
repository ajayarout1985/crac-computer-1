import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';
import { AuthService } from './auth.service';
import { DashboardComponent } from './dashboard.component';
import { DashboardAnalytics, ManagementService } from './management.service';

function makeAnalytics(overrides: Partial<DashboardAnalytics> = {}): DashboardAnalytics {
  return {
    period: 'this_month',
    date_from: '2026-12-01',
    date_to: '2026-12-30',
    previous_from: '2026-11-01',
    previous_to: '2026-11-30',
    institute_name: 'CRAC COMPUTER',
    institute_address: 'Agarapada, Bhadrak-756115',
    currency: 'INR',
    kpis: [],
    total_enrolled_students: 0,
    category_breakdown: [],
    collection_trend: [],
    trend_max_amount: '0.00',
    top_courses: [],
    recent_activities: [],
    can_view_finance: true,
    can_view_audit: true,
    ...overrides,
  };
}

describe('DashboardComponent', () => {
  let mockRole = 'admin';
  let getDashboardAnalytics: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    mockRole = 'admin';
    getDashboardAnalytics = vi.fn(() => of(makeAnalytics()));
    TestBed.configureTestingModule({
      imports: [DashboardComponent],
      providers: [
        provideRouter([]),
        {
          provide: AuthService,
          useValue: {
            get currentUser() {
              return { email: `${mockRole}@example.org`, role: mockRole };
            },
          },
        },
        {
          provide: ManagementService,
          useValue: {
            getDashboardAnalytics,
          },
        },
      ],
    });
  });

  it('renders live KPIs, donut breakdown, fee trend, top courses, and activities from API', () => {
    getDashboardAnalytics.mockReturnValue(
      of(
        makeAnalytics({
          kpis: [
            { key: 'total_students', label: 'Total Students', value: 14, raw_amount: null, delta_percent: 25, tone: 'blue', sparkline: [2, 4, 3, 5] },
            { key: 'courses_offered', label: 'Courses Offered', value: 3, raw_amount: null, delta_percent: 0, tone: 'green', sparkline: [1, 1, 0, 1] },
            { key: 'total_collections', label: 'Total Collections', value: '₹12,500', raw_amount: '12500.00', gross_value: '₹15,000', delta_percent: 18.2, tone: 'purple', sparkline: [2000, 3500, 4000, 3000] },
            { key: 'certificates_issued', label: 'Certificates Issued', value: 4, raw_amount: null, delta_percent: null, tone: 'orange', sparkline: [0, 1, 2, 1] },
          ],
          total_enrolled_students: 10,
          category_breakdown: [
            { category: 'Programming', count: 6, percentage: 60 },
            { category: 'Web Development', count: 4, percentage: 40 },
          ],
          collection_trend: [
            { label: 'W1', current_amount: '2000.00', previous_amount: '1000.00' },
            { label: 'W2', current_amount: '3500.00', previous_amount: '2500.00' },
            { label: 'W3', current_amount: '4000.00', previous_amount: '3000.00' },
            { label: 'W4', current_amount: '3000.00', previous_amount: '2000.00' },
          ],
          trend_max_amount: '4000.00',
          top_courses: [
            { course_id: 'c1', course_code: 'PY-101', course_title: 'Python', enrolled_count: 6, percentage: 100 },
            { course_id: 'c2', course_code: 'WD-101', course_title: 'Web Dev', enrolled_count: 4, percentage: 66.7 },
          ],
          recent_activities: [
            { id: 'act-1', kind: 'payment', summary: 'Payment received: ₹5,000 (PAY-2026-000001)', occurred_at: new Date().toISOString() },
          ],
        }),
      ),
    );

    const fixture = TestBed.createComponent(DashboardComponent);
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    const text = root.textContent ?? '';
    const cards = Array.from(root.querySelectorAll<HTMLElement>('.metric-card'));
    expect(cards).toHaveLength(4);
    expect(
      cards.map((card) =>
        card.querySelector('svg.metric-icon-svg')?.getAttribute('viewBox'),
      ),
    ).toEqual(['0 0 24 24', '0 0 24 24', '0 0 24 24', '0 0 24 24']);
    expect(
      cards.map((card) =>
        card.querySelector('svg.kpi-spark-svg')?.getAttribute('preserveAspectRatio'),
      ),
    ).toEqual(Array(4).fill('xMidYMid meet'));
    expect(text).toContain('Total Students');
    expect(text).toContain('14');
    expect(text).toContain('₹12,500');
    expect(text).toContain('Net Collected');
    expect(text).toContain('Gross: ₹15,000');
    expect(text).toContain('Programming');
    expect(text).toContain('60%');
    expect(text).toContain('Fee Collection Trend');
    expect(text).toContain('Python');
    expect(text).toContain('Payment received: ₹5,000 (PAY-2026-000001)');
    expect(text).not.toContain('Priya Sharma');
    expect(text).not.toContain('245');
  });

  it('shows empty states instead of fabricated data when database is empty', () => {
    const fixture = TestBed.createComponent(DashboardComponent);
    fixture.detectChanges();

    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('No data found.');
    expect(text).not.toContain('₹2,85,000');
    expect(text).not.toContain('Priya Sharma');
    expect(text).not.toContain('Rahul Kumar');
  });

  it('hides financial trend and top courses enrolment chart for student role', () => {
    mockRole = 'student';
    getDashboardAnalytics.mockReturnValue(
      of(
        makeAnalytics({
          can_view_finance: false,
          can_view_audit: false,
          collection_trend: null,
          trend_max_amount: null,
          kpis: [
            { key: 'active_enrolments', label: 'My Enrolments', value: 1, raw_amount: null, delta_percent: null, tone: 'blue', sparkline: [] },
            { key: 'published_courses', label: 'Published Courses', value: 3, raw_amount: null, delta_percent: null, tone: 'green', sparkline: [] },
          ],
        }),
      ),
    );

    const fixture = TestBed.createComponent(DashboardComponent);
    fixture.detectChanges();

    const el = fixture.nativeElement as HTMLElement;
    const text = el.textContent ?? '';
    expect(text).toContain('My Overview');
    expect(text).toContain('My Fees');
    expect(text).not.toContain('Fee Collection Trend');
    expect(text).not.toContain('Top Courses');
    expect(text).not.toContain('View All');
  });

  it('re-fetches analytics when period changes and shows error banner on failure', () => {
    const fixture = TestBed.createComponent(DashboardComponent);
    fixture.detectChanges();

    expect(getDashboardAnalytics).toHaveBeenCalledWith('this_month');

    getDashboardAnalytics.mockReturnValueOnce(throwError(() => new Error('boom')));
    const component = fixture.componentInstance;
    component.selectedPeriod = 'last_month';
    component.onPeriodChange();
    fixture.detectChanges();

    expect(getDashboardAnalytics).toHaveBeenCalledWith('last_month');
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Unable to load dashboard data.');
  });
});
