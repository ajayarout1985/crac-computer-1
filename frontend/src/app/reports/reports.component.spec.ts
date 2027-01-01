import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { AcademicsService } from '../academics/academics.service';
import { ReportsComponent } from './reports.component';
import { ReportsService } from './reports.service';

describe('ReportsComponent', () => {
  it('renders reconciled daily collection totals and rows', () => {
    TestBed.configureTestingModule({
      imports: [ReportsComponent],
      providers: [
        {
          provide: AcademicsService,
          useValue: {
            listStudents: () => of({ items: [], total: 0, page: 1, page_size: 100, total_pages: 1 }),
          },
        },
        {
          provide: ReportsService,
          useValue: {
            getDailyCollections: () =>
              of({
                totals: {
                  date_from: '2026-12-01',
                  date_to: '2026-12-29',
                  currency: 'INR',
                  gross_collections: '900.00',
                  total_adjustments: '100.00',
                  net_collections: '800.00',
                  payment_count: 2,
                  adjustment_count: 1,
                  ledger_gross_sum: '900.00',
                  ledger_adjustment_sum: '100.00',
                  ledger_net_sum: '800.00',
                  is_reconciled: true,
                },
                rows: [
                  {
                    date: '2026-12-10',
                    payment_count: 2,
                    gross_amount: '900.00',
                    adjustment_count: 1,
                    adjustment_amount: '100.00',
                    net_amount: '800.00',
                  },
                ],
              }),
          },
        },
      ],
    });
    const fixture = TestBed.createComponent(ReportsComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('INR 800.00');
    expect(text).toContain('Yes');
    expect(text).toContain('2026-12-10');
  });
});
