import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { APP_CONFIG } from '../../../../environments/environment';
import { Observable } from 'rxjs';

@Injectable({
  providedIn: 'root'
})
export class ClosingService {
  private http = inject(HttpClient);
  private apiUrl = `${APP_CONFIG.apiUrl}/closing`;

  executeClosing(year: number): Observable<any> {
    return this.http.post(`${this.apiUrl}/${year}/execute`, {});
  }

  reopenClosing(year: number): Observable<any> {
    return this.http.post(`${this.apiUrl}/${year}/reopen`, {});
  }
}
