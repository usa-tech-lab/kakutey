import { describe, beforeEach, afterEach, it, expect } from 'vitest';
import { TestBed } from '@angular/core/testing';
import { HttpClientTestingModule, HttpTestingController } from '@angular/common/http/testing';
import { FinancialStatementService } from './financial-statement.service';
import { APP_CONFIG } from '../../../../environments/environment';

describe('FinancialStatementService', () => {
  let service: FinancialStatementService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [HttpClientTestingModule],
      providers: [FinancialStatementService]
    });
    service = TestBed.inject(FinancialStatementService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });

  it('should fetch PL data', () => {
    const mockPl = {
      year: 2025,
      sections: [],
      total_revenue: 1000,
      total_expense: 400,
      net_income: 600
    };

    service.getPl(2025).subscribe(data => {
      expect(data.net_income).toBe(600);
    });

    const req = httpMock.expectOne(`${APP_CONFIG.apiUrl}/financial-statements/pl/2025`);
    expect(req.request.method).toBe('GET');
    req.flush(mockPl);
  });
});
