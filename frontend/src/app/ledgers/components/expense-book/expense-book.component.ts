import { Component, OnInit, inject, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { LedgerService } from '../../../core/services/ledger/ledger.service';
import { FiscalYearService } from '../../../core/services/fiscal-year/fiscal-year.service';
import { switchMap, of } from 'rxjs';

@Component({
  selector: 'app-expense-book',
  standalone: true,
  imports: [CommonModule, FormsModule, MatFormFieldModule, MatInputModule, MatIconModule],
  templateUrl: './expense-book.component.html',
  styleUrls: ['./expense-book.component.scss']
})
export class ExpenseBookComponent implements OnInit {
  private ledgerService = inject(LedgerService);
  private fiscalYearService = inject(FiscalYearService);

  private allData = signal<any>(null);
  searchTerm = signal<string>('');

  filteredExpenseBook = computed(() => {
    const term = this.searchTerm().toLowerCase();
    const data = this.allData();
    if (!term || !data) return data;

    const filteredGroups = data.groups.filter((group: any) => {
      const accMatch = group.account_name.toLowerCase().includes(term);
      const lineMatch = group.lines.some((line: any) => 
        (line.description || '').toLowerCase().includes(term) ||
        line.debit.toString().includes(term)
      );
      return accMatch || lineMatch;
    });

    return { ...data, groups: filteredGroups };
  });

  ngOnInit(): void {
    this.fiscalYearService.currentYear$.subscribe(() => {
      this.loadExpenseBook();
    });
  }

  loadExpenseBook(): void {
    this.fiscalYearService.fiscalYearInfo$.pipe(
      switchMap(info => {
        if (!info) return of(null);
        const year = this.fiscalYearService.getCurrentYear();
        const fy = info.available_years.find(y => y.year === year);
        if (!fy) return of(null);
        return this.ledgerService.getExpenseBook(fy.start_date, fy.end_date);
      })
    ).subscribe(res => {
      this.allData.set(res);
    });
  }
}
