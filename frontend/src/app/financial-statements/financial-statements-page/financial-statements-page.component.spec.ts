import { ComponentFixture, TestBed } from '@angular/core/testing';
import { FinancialStatementsPageComponent } from './financial-statements-page.component';
import { FinancialStatementService } from '../../core/services/financial-statement/financial-statement.service';
import { FiscalYearService } from '../../core/services/fiscal-year/fiscal-year.service';
import { of } from 'rxjs';
import { provideRouter } from '@angular/router';

describe('FinancialStatementsPageComponent', () => {
  let component: FinancialStatementsPageComponent;
  let fixture: ComponentFixture<FinancialStatementsPageComponent>;
  let mockFsService: any;
  let mockFyService: any;

  beforeEach(async () => {
    mockFsService = {
      getPl: vi.fn().mockReturnValue(of({ year: 2024, sections: [], total_revenue: 0, total_expense: 0, net_income: 0 })),
      getBs: vi.fn().mockReturnValue(of({ year: 2024, sections: [], total_assets: 0, total_liabilities: 0, total_equity: 0, is_balanced: true }))
    };
    mockFyService = {
      currentYear$: of(2024),
      getCurrentYear: () => 2024
    };

    await TestBed.configureTestingModule({
      imports: [FinancialStatementsPageComponent],
      providers: [
        { provide: FinancialStatementService, useValue: mockFsService },
        { provide: FiscalYearService, useValue: mockFyService },
        provideRouter([{ path: 'pl', component: FinancialStatementsPageComponent, data: { type: 'PL' } }])
      ]
    })
    .compileComponents();

    fixture = TestBed.createComponent(FinancialStatementsPageComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('should fetch data on init', () => {
    expect(mockFsService.getPl).toHaveBeenCalled();
  });
});