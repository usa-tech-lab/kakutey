import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { APP_CONFIG } from '../../../../environments/environment';

@Injectable({
  providedIn: 'root'
})
export class ExportService {
  private apiUrl = `${APP_CONFIG.apiUrl}/export`;

  constructor(private http: HttpClient) { }

  executeExport(targetYears?: number[]): Observable<{ ok: boolean, path: string }> {
    const body = targetYears ? { target_years: targetYears } : {};
    return this.http.post<{ ok: boolean, path: string }>(`${this.apiUrl}/execute`, body);
  }
}
