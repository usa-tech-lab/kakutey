import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { APP_CONFIG } from '../../../../environments/environment';
import { Observable } from 'rxjs';

export interface DepreciationJournalInfo {
  journal_entity_id: number;
  date: string;
  description: string;
  amount: number;
}

export interface FixedAsset {
  entity_id: number;
  revision: number;
  name: string;
  acquisition_date: string;
  acquisition_cost: number;
  useful_life: number;
  depreciation_method: string;
  purchase_journal_entity_id?: number;
  depreciation_journals: DepreciationJournalInfo[];
}

export interface FixedAssetCreate {
  name: string;
  acquisition_date: string;
  acquisition_cost: number;
  useful_life: number;
  depreciation_method: string;
  purchase_journal_entity_id?: number;
}

export interface AssetCandidate {
  journal_entity_id: number;
  journal_revision: number;
  date: string;
  description: string;
  amount: number;
  account_name: string;
}

export interface DepreciationCandidate {
  journal_entity_id: number;
  date: string;
  description: string;
  amount: number;
}

@Injectable({
  providedIn: 'root'
})
export class FixedAssetService {
  private http = inject(HttpClient);
  private apiUrl = `${APP_CONFIG.apiUrl}/fixed-assets`;

  getFixedAssets(): Observable<FixedAsset[]> {
    return this.http.get<FixedAsset[]>(this.apiUrl);
  }

  getCandidates(): Observable<AssetCandidate[]> {
    return this.http.get<AssetCandidate[]>(`${this.apiUrl}/candidates`);
  }

  createFixedAsset(asset: FixedAssetCreate): Observable<FixedAsset> {
    return this.http.post<FixedAsset>(this.apiUrl, asset);
  }

  getDepreciation(entityId: number, targetYear: number): Observable<any> {
    return this.http.get(`${this.apiUrl}/${entityId}/depreciation?target_year=${targetYear}`);
  }

  deleteFixedAsset(eid: number): Observable<any> {
    return this.http.delete(`${this.apiUrl}/${eid}`);
  }

  getDepreciationCandidates(eid: number): Observable<DepreciationCandidate[]> {
    return this.http.get<DepreciationCandidate[]>(`${this.apiUrl}/${eid}/depreciation-candidates`);
  }

  linkDepreciationJournal(eid: number, journalEntityId: number): Observable<any> {
    return this.http.post(`${this.apiUrl}/${eid}/depreciation-links`, { journal_entity_id: journalEntityId });
  }

  unlinkDepreciationJournal(eid: number, journalEntityId: number): Observable<any> {
    return this.http.delete(`${this.apiUrl}/${eid}/depreciation-links/${journalEntityId}`);
  }
}
