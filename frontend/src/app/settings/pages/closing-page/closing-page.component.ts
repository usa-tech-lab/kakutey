import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { combineLatest } from 'rxjs';
import { ClosingService } from '../../../core/services/closing/closing.service';
import { FiscalYearService } from '../../../core/services/fiscal-year/fiscal-year.service';
import { NotificationService } from '../../../core/services/notification/notification.service';

@Component({
  selector: 'app-closing-page',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './closing-page.component.html',
  styleUrls: ['./closing-page.component.scss']
})
export class ClosingPageComponent implements OnInit {
  private closingService = inject(ClosingService);
  fiscalYearService = inject(FiscalYearService);
  private notificationService = inject(NotificationService);

  yearStatus: 'open' | 'closed' | null = null;

  ngOnInit(): void {
    combineLatest([
      this.fiscalYearService.currentYear$,
      this.fiscalYearService.fiscalYearInfo$
    ]).subscribe(([year, info]) => {
      if (info) {
        const fy = info.available_years.find(y => y.year === year);
        this.yearStatus = fy ? fy.status : null;
      }
    });

    this.notificationService.on('closing_updated').subscribe(() => {
      this.fiscalYearService.loadFiscalYearInfo().subscribe();
    });
  }

  execute(): void {
    const year = this.fiscalYearService.getCurrentYear();
    if (confirm(`${year}年度の決算を実行しますか？\n実行すると次年度へ残高が繰り越されます。`)) {
      this.closingService.executeClosing(year).subscribe({
        next: () => {
          alert('決算処理が完了しました');
          this.fiscalYearService.loadFiscalYearInfo().subscribe();
        },
        error: (err) => alert('エラー: ' + err.error.detail)
      });
    }
  }

  reopen(): void {
    const year = this.fiscalYearService.getCurrentYear();
    if (confirm(`${year}年度の決算を取り消しますか？`)) {
      this.closingService.reopenClosing(year).subscribe({
        next: () => {
          alert('決算を取り消しました');
          this.fiscalYearService.loadFiscalYearInfo().subscribe();
        },
        error: (err) => alert('エラー: ' + err.error.detail)
      });
    }
  }
}
