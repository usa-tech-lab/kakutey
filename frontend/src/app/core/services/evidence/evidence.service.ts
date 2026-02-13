import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { APP_CONFIG } from '../../../../environments/environment';
import { Observable } from 'rxjs';

export interface Evidence {
  entity_id: number;
  revision: number;
  file_id: string;
  display_name: string;
  file_type: string;
  tags?: { name: string }[];
  linked_journals?: { entity_id: number; revision: number; journal_date: string }[];
}

@Injectable({
  providedIn: 'root'
})
export class EvidenceService {
  private http = inject(HttpClient);
  private apiUrl = `${APP_CONFIG.apiUrl}/evidence`;

  uploadEvidence(file: File, displayName: string): Observable<Evidence> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('display_name', displayName);
    return this.http.post<Evidence>(this.apiUrl, formData);
  }

  getEvidence(entityId: number): Observable<Evidence> {
    return this.http.get<Evidence>(`${this.apiUrl}/${entityId}`);
  }

  searchEvidence(tag?: string, displayName?: string): Observable<Evidence[]> {
    const params: any = {};
    if (tag) params.tag = tag;
    if (displayName) params.display_name = displayName;
    return this.http.get<Evidence[]>(`${this.apiUrl}/search`, { params });
  }

  getThumbnailUrl(entityId: number): string {
    return `${this.apiUrl}/${entityId}/thumbnail`;
  }

  getEvidencePreview(entityId: number): Observable<Blob> {
    return this.http.get(`${this.apiUrl}/${entityId}/preview`, { responseType: 'blob' });
  }

  addTag(evidenceId: number, tagName: string): Observable<Evidence> {
    return this.http.post<Evidence>(`${this.apiUrl}/${evidenceId}/tags`, { tag_name: tagName });
  }

  getTags(): Observable<string[]> {
    return this.http.get<string[]>(`${APP_CONFIG.apiUrl}/tags`);
  }
}
