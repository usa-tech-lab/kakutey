import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { APP_CONFIG } from '../../../../environments/environment';
import { Observable } from 'rxjs';

export interface JournalLine {
  side: 'debit' | 'credit';
  account_id: number;
  amount: number;
}

export interface JournalCreate {
  date: string;
  description?: string;
  lines: JournalLine[];
  evidence_ids?: number[];
}

export interface JournalUpdate extends JournalCreate {
  expected_revision: number;
}

export interface Journal {
  id: number;
  entity_id: number;
  revision: number;
  journal_date: string;
  description?: string;
  lines: JournalLine[];
  evidence_ids: number[];
  created_at: string;
  deleted_at?: string;
}

@Injectable({
  providedIn: 'root'
})
export class JournalService {
  private http = inject(HttpClient);
  private apiUrl = `${APP_CONFIG.apiUrl}/journals`;
  getJournals(startDate?: string, endDate?: string): Observable<Journal[]> {
    let url = this.apiUrl;
    if (startDate || endDate) {
      const params = new URLSearchParams();
      if (startDate) params.append('start_date', startDate);
      if (endDate) params.append('end_date', endDate);
      url += `?${params.toString()}`;
    }
    return this.http.get<Journal[]>(url);
  }

  getAllHistory(): Observable<Journal[]> {
    return this.http.get<Journal[]>(`${this.apiUrl}/all-history`);
  }

  createJournal(journal: JournalCreate): Observable<Journal> {
    return this.http.post<Journal>(this.apiUrl, journal);
  }

  deleteJournal(entityId: number): Observable<any> {
    return this.http.delete(`${this.apiUrl}/${entityId}`);
  }

  getHistory(entityId: number): Observable<Journal[]> {
    return this.http.get<Journal[]>(`${this.apiUrl}/${entityId}/history`);
  }

  restoreJournal(entity_id: number, revision: number): Observable<Journal> {
    return this.http.post<Journal>(`${this.apiUrl}/${entity_id}/restore`, { revision });
  }

  updateJournal(eid: number, journal: JournalUpdate): Observable<Journal> {
    return this.http.put<Journal>(`${this.apiUrl}/${eid}`, journal);
  }

  getEvidencePreview(entityId: number): Observable<Blob> {
    return this.http.get(`${this.apiUrl}/${entityId}/evidence/preview`, { responseType: 'blob' });
  }
}
