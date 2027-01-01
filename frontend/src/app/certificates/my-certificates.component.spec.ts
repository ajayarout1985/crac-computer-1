import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { CertificatesService } from './certificates.service';
import { MyCertificatesComponent } from './my-certificates.component';

describe('MyCertificatesComponent', () => {
  it('renders issued certificates with PDF download button', () => {
    TestBed.configureTestingModule({
      imports: [MyCertificatesComponent],
      providers: [
        {
          provide: CertificatesService,
          useValue: {
            listMyCertificates: () =>
              of([
                {
                  id: 'c1',
                  certificate_number: 'CERT-2026-000001',
                  student_id: 's1',
                  student_name: 'Meera Nair',
                  course_name: 'Diploma in Computer Applications',
                  issue_date: '2026-12-29',
                  grade: 'A+',
                  status: 'issued',
                  has_pdf: true,
                  issued_at: '2026-12-29T10:00:00Z',
                  revoked_at: null,
                },
              ]),
          },
        },
      ],
    });
    const fixture = TestBed.createComponent(MyCertificatesComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('CERT-2026-000001');
    expect(text).toContain('Diploma in Computer Applications');
    expect(text).toContain('Download PDF');
  });

  it('shows default No data found state when none issued', () => {
    TestBed.configureTestingModule({
      imports: [MyCertificatesComponent],
      providers: [
        {
          provide: CertificatesService,
          useValue: { listMyCertificates: () => of([]) },
        },
      ],
    });
    const fixture = TestBed.createComponent(MyCertificatesComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('No data found.');
  });
});
