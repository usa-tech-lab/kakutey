import { Component, OnInit, inject, signal, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { ActivatedRoute } from '@angular/router';
import { FinancialStatementService, PlData, BsData } from '../../core/services/financial-statement/financial-statement.service';
import { FiscalYearService } from '../../core/services/fiscal-year/fiscal-year.service';
import { NotificationService } from '../../core/services/notification/notification.service';
import { PlTableComponent } from '../pl-table/pl-table.component';
import { BsTableComponent } from '../bs-table/bs-table.component';
import { Subject, merge, takeUntil } from 'rxjs';

@Component({
  selector: 'app-financial-statements-page',
  standalone: true,
  imports: [CommonModule, MatProgressSpinnerModule, PlTableComponent, BsTableComponent],
  templateUrl: './financial-statements-page.component.html',
  styleUrl: './financial-statements-page.component.scss'
})
export class FinancialStatementsPageComponent implements OnInit, OnDestroy {
  private fsService = inject(FinancialStatementService);
  private fyService = inject(FiscalYearService);
  private notificationService = inject(NotificationService);
  private route = inject(ActivatedRoute);
  private destroy$ = new Subject<void>();

  pageType = signal<'PL' | 'BS'>('PL');
  plData = signal<PlData | null>(null);
  bsData = signal<BsData | null>(null);
  loading = signal<boolean>(false);
  error = signal<string | null>(null);

  ngOnInit(): void {
    // Determine page type from route data
    this.route.data.pipe(takeUntil(this.destroy$)).subscribe(data => {
      this.pageType.set(data['type'] || 'PL');
      this.refreshData();
    });

    // Handle year changes and SSE notifications
    merge(
      this.fyService.currentYear$,
      this.notificationService.on('journal_updated'),
      this.notificationService.on('closing_updated'),
    ).pipe(
      takeUntil(this.destroy$),
    ).subscribe(() => {
      this.refreshData();
    });
  }

  refreshData(): void {
    const year = this.fyService.getCurrentYear();
    this.loading.set(true);
    this.error.set(null);

    if (this.pageType() === 'PL') {
      this.fsService.getPl(year).subscribe({
        next: (pl) => {
          this.plData.set(pl);
          this.loading.set(false);
        },
        error: (err) => {
          this.error.set('損益計算書の取得に失敗しました。');
          this.loading.set(false);
        }
      });
    } else {
      this.fsService.getBs(year).subscribe({
        next: (bs) => {
          this.bsData.set(bs);
          this.loading.set(false);
        },
        error: (err) => {
          this.error.set('貸借対照表の取得に失敗しました。');
          this.loading.set(false);
        }
      });
    }
  }

  ngOnDestroy(): void {
    this.destroy$.next();
    this.destroy$.complete();
  }
}
