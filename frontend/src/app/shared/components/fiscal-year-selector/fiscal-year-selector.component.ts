import { Component, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { FiscalYearService } from '../../../core/services/fiscal-year/fiscal-year.service';

@Component({
  selector: 'app-fiscal-year-selector',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './fiscal-year-selector.component.html',
  styleUrls: ['./fiscal-year-selector.component.scss']
})
export class FiscalYearSelectorComponent {
  fiscalYearService = inject(FiscalYearService);

  onYearChange(year: string): void {
    this.fiscalYearService.setCurrentYear(parseInt(year, 10));
  }

  addYear(direction: 'forward' | 'backward'): void {
    const label = direction === 'forward' ? '翌年度' : '前年度';
    if (confirm(`${label}を追加しますか？`)) {
      this.fiscalYearService.addFiscalYear(direction).subscribe({
        next: (res) => alert(`${res.year}年度を追加しました`),
        error: (err) => alert('エラー: ' + err.error?.detail || err.message)
      });
    }
  }
}
