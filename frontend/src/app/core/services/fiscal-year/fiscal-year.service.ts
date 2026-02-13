import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, Observable, tap, switchMap, combineLatest, map, retry, catchError, of } from 'rxjs';
import { APP_CONFIG } from '../../../../environments/environment';
import { NotificationService } from '../notification/notification.service';

export interface FiscalYear {
  year: number;
  start_date: string;
  end_date: string;
  status: 'open' | 'closed';
  has_data: boolean;
}

export interface FiscalYearInfo {
  start_month: number;
  available_years: FiscalYear[];
  current_year: number;
}

@Injectable({
  providedIn: 'root'
})
export class FiscalYearService {
  private http = inject(HttpClient);
  private notificationService = inject(NotificationService);
  private apiUrl = APP_CONFIG.apiUrl;

  private currentYearSubject = new BehaviorSubject<number>(new Date().getFullYear());
  currentYear$ = this.currentYearSubject.asObservable();

  private fiscalYearInfoSubject = new BehaviorSubject<FiscalYearInfo | null>(null);
  fiscalYearInfo$ = this.fiscalYearInfoSubject.asObservable();

  isCurrentYearClosed$ = combineLatest([this.currentYear$, this.fiscalYearInfo$]).pipe(
    map(([year, info]) => {
      if (!info) return false;
      const fy = info.available_years.find(y => y.year === year);
      return fy ? fy.status === 'closed' : false;
    })
  );

  constructor() {
    this.notificationService.on('fiscal_year_updated').subscribe(() => {
      this.loadFiscalYearInfo().subscribe();
    });
  }

  loadFiscalYearInfo(): Observable<FiscalYearInfo | null> {
    return this.http.get<FiscalYearInfo>(`${this.apiUrl}/fiscal-year`).pipe(
      retry({ count: 10, delay: 1000 }), // Retry for 10 seconds (1s intervals) if backend is still starting
      tap((info) => {
        this.fiscalYearInfoSubject.next(info);
        if (info && info.current_year) {
          this.currentYearSubject.next(info.current_year);
        }
      }),
      catchError(err => {
        console.error('Failed to load fiscal year info after retries', err);
        return of(null);
      })
    );
  }

  setCurrentYear(year: number): void {
    this.currentYearSubject.next(year);
  }

  getCurrentYear(): number {
    return this.currentYearSubject.value;
  }

  getFiscalYearInfo(): FiscalYearInfo | null {
    return this.fiscalYearInfoSubject.value;
  }

  addFiscalYear(direction: 'forward' | 'backward'): Observable<any> {
    return this.http.post(`${this.apiUrl}/fiscal-year/add`, { direction }).pipe(
      switchMap(() => this.loadFiscalYearInfo())
    );
  }
}
