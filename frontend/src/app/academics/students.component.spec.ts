import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { AuthService } from '../auth/auth.service';
import { AcademicsService } from './academics.service';
import { StudentsManageComponent } from './students.component';

describe('StudentsManageComponent', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [StudentsManageComponent],
      providers: [
        provideRouter([]),
        {
          provide: AuthService,
          useValue: { currentUser: { id: 'u1', email: 'admin@example.org', role: 'admin', is_active: true } },
        },
        {
          provide: AcademicsService,
          useValue: {
            listBatches: () => of({ items: [], total: 0, page: 1, page_size: 100, total_pages: 1 }),
            listStudents: () =>
              of({
                items: [
                  {
                    id: 's1',
                    user_id: null,
                    admission_number: 'CRAC-2026-001',
                    full_name: 'Asha Das',
                    guardian_name: null,
                    date_of_birth: null,
                    phone: '9876543210',
                    alternate_phone: null,
                    email: null,
                    address: null,
                    photo: null,
                    emergency_contact_name: null,
                    emergency_contact_phone: null,
                    joining_date: '2026-01-10',
                    status: 'active',
                    notes: null,
                    is_archived: false,
                    archived_at: null,
                    archived_reason: null,
                    active_enrolment_count: 1,
                    created_at: '2026-01-10T00:00:00Z',
                    updated_at: '2026-01-10T00:00:00Z',
                    user: null,
                  },
                ],
                total: 1,
                page: 1,
                page_size: 10,
                total_pages: 1,
              }),
            checkDuplicateStudents: () =>
              of({
                has_duplicates: true,
                matches: [
                  {
                    id: 's1',
                    admission_number: 'CRAC-2026-001',
                    full_name: 'Asha Das',
                    phone: '9876543210',
                    status: 'active',
                    is_archived: false,
                  },
                ],
              }),
          },
        },
      ],
    });
  });

  it('renders paginated student list and admission number', () => {
    const fixture = TestBed.createComponent(StudentsManageComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('CRAC-2026-001');
    expect(text).toContain('Asha Das');
    expect(text).toContain('Showing 1–1 of 1');
  });

  it('hides register button for teacher role', () => {
    TestBed.overrideProvider(AuthService, {
      useValue: { currentUser: { id: 't1', email: 't@example.org', role: 'teacher', is_active: true } },
    });
    const fixture = TestBed.createComponent(StudentsManageComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).not.toContain('+ Register student');
  });

  it('opens the registration form in an accessible modal', () => {
    const fixture = TestBed.createComponent(StudentsManageComponent);
    fixture.detectChanges();

    const registerButton = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll('button'),
    ).find((button) => button.textContent?.includes('Register student'));
    registerButton?.click();
    fixture.detectChanges();

    const dialog = (fixture.nativeElement as HTMLElement).querySelector(
      '[role="dialog"][aria-modal="true"]',
    );
    expect(dialog?.textContent).toContain('Register new student');
  });

  it('shows default No data found state when API returns zero students', () => {
    TestBed.overrideProvider(AcademicsService, {
      useValue: {
        listBatches: () => of({ items: [], total: 0, page: 1, page_size: 100, total_pages: 1 }),
        listStudents: () => of({ items: [], total: 0, page: 1, page_size: 10, total_pages: 1 }),
      },
    });
    const fixture = TestBed.createComponent(StudentsManageComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('No data found.');
  });
});
