import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { APP_CONFIG } from '../../../../environments/environment';
import { Observable } from 'rxjs';

export interface FinancialStatementItem {
  account_id: number | null;
  account_name: string;
  amount: number;
  standard_code?: string;
  parent_entity_id?: number;
  is_abstract?: boolean;
  relative_depth: number;
  is_total?: boolean; // 追加
}

export interface PlData {
  year: number;
  items: FinancialStatementItem[];
  net_income: number;
}

export interface BsSection {
  category: string;
  items: FinancialStatementItem[];
}

export interface BsData {
  year: number;
  sections: BsSection[];
  net_income: number; // 追加
  is_balanced: boolean;
}

@Injectable({
  providedIn: 'root'
})
export class FinancialStatementService {
  private http = inject(HttpClient);
  private apiUrl = `${APP_CONFIG.apiUrl}/financial-statements`;

  getPl(year: number): Observable<PlData> {
    return this.http.get<PlData>(`${this.apiUrl}/pl/${year}`);
  }

  getBs(year: number): Observable<BsData> {
    return this.http.get<BsData>(`${this.apiUrl}/bs/${year}`);
  }
}
