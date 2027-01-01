import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { FinanceService } from './finance.service';
import { MyFeesComponent } from './my-fees.component';

describe('MyFeesComponent', () => {
  it('renders server-derived fee totals and receipt button', () => {
    TestBed.configureTestingModule({
      imports: [MyFeesComponent],
      providers: [
        {
          provide: FinanceService,
          useValue: {
            getMyFeeSummary: () =>
              of({
                student_id: 's1',
                admission_number: 'CRAC-2026-001',
                full_name: 'Asha Das',
                currency: 'INR',
                total_gross_fee: '1000.00',
                total_discount: '100.00',
                total_net_payable: '900.00',
                total_paid: '400.00',
                total_adjusted: '0.00',
                total_net_collected: '400.00',
                total_outstanding: '500.00',
                fee_plans: [],
                payments: [],
              }),
          },
        },
      ],
    });
    const fixture = TestBed.createComponent(MyFeesComponent);
    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('INR 900.00');
    expect(text).toContain('INR 500.00');
    expect(text).toContain('No data found.');
  });
});
