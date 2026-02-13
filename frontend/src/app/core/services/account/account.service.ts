import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { APP_CONFIG } from '../../../../environments/environment';
import { Observable } from 'rxjs';

export interface Account {
  id: number;
  entity_id: number;
  revision: number;
  code: string;
  name: string;
  category: string;
  display_order: number;
  is_system: number;
  report_type?: string;
  report_category?: string;
  report_item_name?: string;
  standard_code?: string;
  parent_entity_id?: number;
  is_abstract?: number;
}

@Injectable({
  providedIn: 'root'
})
export class AccountService {
  private http = inject(HttpClient);
  private apiUrl = `${APP_CONFIG.apiUrl}/accounts`;

  getAccounts(): Observable<Account[]> {
    return this.http.get<Account[]>(this.apiUrl);
  }

  createAccount(account: Partial<Account>): Observable<Account> {
    return this.http.post<Account>(this.apiUrl, account);
  }

  updateAccount(eid: number, account: Partial<Account> & { expected_revision: number }): Observable<Account> {
    return this.http.put<Account>(`${this.apiUrl}/${eid}`, account);
  }

  deleteAccount(eid: number): Observable<any> {
    return this.http.delete(`${this.apiUrl}/${eid}`);
  }
}
