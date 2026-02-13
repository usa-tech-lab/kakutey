import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { APP_CONFIG } from '../../../../environments/environment';
import { Observable } from 'rxjs';

export interface Company {
  id: number;
  name: string;
  registration_number?: string;
  fiscal_year_start_month: number;
}

@Injectable({
  providedIn: 'root'
})
export class CompanyService {
  private http = inject(HttpClient);
  private apiUrl = `${APP_CONFIG.apiUrl}/company`;

  getCompany(): Observable<Company> {
    return this.http.get<Company>(this.apiUrl);
  }

  updateCompany(company: Partial<Company>): Observable<Company> {
    return this.http.put<Company>(this.apiUrl, company);
  }
}
