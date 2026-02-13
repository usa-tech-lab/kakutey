import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { APP_CONFIG } from '../../../../environments/environment';
import { Observable } from 'rxjs';

export interface DraftEntryLine {
  side: 'debit' | 'credit';
  account_id: number;
  amount: number;
}

export interface DraftEntryLineRead extends DraftEntryLine {
  id: number;
}

export interface DraftEntry {
  journal_date: string;
  description?: string;
  sort_order: number;
  lines: DraftEntryLine[];
  evidence_ids: number[];
}

export interface DraftEntryRead {
  id: number;
  journal_date: string;
  description?: string;
  sort_order: number;
  lines: DraftEntryLineRead[];
  evidence_ids: number[];
  is_balanced: boolean;
}

export interface DraftCreate {
  title: string;
  description?: string;
  entries: DraftEntry[];
}

export interface Draft {
  id: number;
  title: string;
  description?: string;
  entries: DraftEntryRead[];
  created_at: string;
  updated_at: string;
}

export interface DraftListItem {
  id: number;
  title: string;
  description?: string;
  entry_count: number;
  created_at: string;
  updated_at: string;
}

export interface DraftConfirmResult {
  confirmed_count: number;
  journal_entity_ids: number[];
}

@Injectable({
  providedIn: 'root'
})
export class DraftService {
  private http = inject(HttpClient);
  private apiUrl = `${APP_CONFIG.apiUrl}/drafts`;

  getDrafts(): Observable<DraftListItem[]> {
    return this.http.get<DraftListItem[]>(this.apiUrl);
  }

  getDraft(id: number): Observable<Draft> {
    return this.http.get<Draft>(`${this.apiUrl}/${id}`);
  }

  createDraft(data: DraftCreate): Observable<Draft> {
    return this.http.post<Draft>(this.apiUrl, data);
  }

  updateDraft(id: number, data: DraftCreate): Observable<Draft> {
    return this.http.put<Draft>(`${this.apiUrl}/${id}`, data);
  }

  deleteDraft(id: number): Observable<any> {
    return this.http.delete(`${this.apiUrl}/${id}`);
  }

  confirmDraft(id: number): Observable<DraftConfirmResult> {
    return this.http.post<DraftConfirmResult>(`${this.apiUrl}/${id}/confirm`, {});
  }
}
