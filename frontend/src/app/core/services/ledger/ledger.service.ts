import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { APP_CONFIG } from '../../../../environments/environment';
import { Observable } from 'rxjs';

export interface LedgerLine {
  date: string;
  description?: string;
  debit: number;
  credit: number;
  balance: number;
}

export interface LedgerRead {
  account_name: string;
  lines: LedgerLine[];
  total_debit: number;
  total_credit: number;
  balance: number;
  opening_balance: number;
}

@Injectable({
  providedIn: 'root'
})
export class LedgerService {
  private http = inject(HttpClient);
  private apiUrl = `${APP_CONFIG.apiUrl}/ledgers`;

  getCashBook(accountId: number, startDate?: string, endDate?: string): Observable<LedgerRead> {
    let url = `${this.apiUrl}/cash?account_id=${accountId}`;
    if (startDate) url += `&start_date=${startDate}`;
    if (endDate) url += `&end_date=${endDate}`;
    return this.http.get<LedgerRead>(url);
  }

  getExpenseBook(startDate?: string, endDate?: string): Observable<any> {
    let url = `${this.apiUrl}/expense`;
    const params = new URLSearchParams();
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);
    if (params.toString()) url += `?${params.toString()}`;
    return this.http.get<any>(url);
  }

  getGeneralLedger(startDate?: string, endDate?: string): Observable<any> {
    let url = `${this.apiUrl}/general`;
    const params = new URLSearchParams();
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);
    if (params.toString()) url += `?${params.toString()}`;
    return this.http.get<any>(url);
  }
}
