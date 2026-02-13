import { Component, OnInit, inject, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute } from '@angular/router';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { LedgerService, LedgerRead } from '../../../core/services/ledger/ledger.service';
import { FiscalYearService } from '../../../core/services/fiscal-year/fiscal-year.service';
import { NotificationService } from '../../../core/services/notification/notification.service';
import { AccountService, Account } from '../../../core/services/account/account.service';
import { ExpenseBookComponent } from '../../components/expense-book/expense-book.component';
import { FixedAssetLedgerComponent } from '../../components/fixed-asset-ledger/fixed-asset-ledger.component';
import { GeneralLedgerComponent } from '../../components/general-ledger/general-ledger.component';
import { switchMap, of } from 'rxjs';
import { FormsModule } from '@angular/forms';

@Component({
  selector: 'app-ledger-page',
  standalone: true,
  imports: [CommonModule, FormsModule, MatFormFieldModule, MatInputModule, MatIconModule, ExpenseBookComponent, FixedAssetLedgerComponent, GeneralLedgerComponent],
  templateUrl: './ledger-page.component.html',
  styleUrls: ['./ledger-page.component.scss']
})
export class LedgerPageComponent implements OnInit {
  private route = inject(ActivatedRoute);
  private ledgerService = inject(LedgerService);
  private fiscalYearService = inject(FiscalYearService);
  private accountService = inject(AccountService);
  private notificationService = inject(NotificationService);

  private allLedger = signal<LedgerRead | null>(null);
  searchTerm = signal<string>('');

  filteredLedger = computed(() => {
    const term = this.searchTerm().toLowerCase();
    const ledger = this.allLedger();
    if (!term || !ledger) return ledger;

    const filteredLines = ledger.lines.filter(line => 
      (line.description || '').toLowerCase().includes(term) ||
      line.debit.toString().includes(term) ||
      line.credit.toString().includes(term)
    );

    return { ...ledger, lines: filteredLines };
  });

  accounts: Account[] = [];
  selectedAccountId: number | null = null;
  ledgerType: string = '';
  isYearClosed: boolean = true;
  currentYearStart: string = '';

  ngOnInit(): void {
    this.route.url.subscribe(url => {
      this.ledgerType = url[url.length - 1].path;
      this.loadInitialAccountAndData();
    });

    this.fiscalYearService.currentYear$.subscribe(() => {
      this.loadLedger();
    });

    this.notificationService.on('journal_updated').subscribe(() => {
      this.loadLedger();
    });
  }

  loadInitialAccountAndData(): void {
    this.accountService.getAccounts().subscribe(accs => {
      this.accounts = accs.filter(a => a.is_abstract !== 1);
      
      if (this.ledgerType === 'cash') {
        const cash = this.accounts.find(a => a.standard_code === '111' || a.name === '現金');
        if (cash) this.selectedAccountId = cash.entity_id;
      } else if (this.ledgerType === 'deposit') {
        const deposit = this.accounts.find(a => a.standard_code === '113' || a.name === '普通預金');
        if (deposit) this.selectedAccountId = deposit.entity_id;
      } else if (this.ledgerType === 'expense') {
        const expenseAccs = this.accounts.filter(a => a.category === 'expense');
        if (expenseAccs.length > 0) this.selectedAccountId = expenseAccs[0].entity_id;
      }
      this.loadLedger();
    });
  }

  loadLedger(): void {
    if (this.ledgerType === 'expense' || this.ledgerType === 'fixed-assets' || this.ledgerType === 'general') return;
    if (!this.selectedAccountId) return;

    this.fiscalYearService.fiscalYearInfo$.pipe(
      switchMap(info => {
        if (!info) return of(null);
        const year = this.fiscalYearService.getCurrentYear();
        const fy = info.available_years.find(y => y.year === year);
        if (!fy) return of(null);

        this.currentYearStart = fy.start_date;
        const prevYear = info.available_years.find(y => y.year === year - 1);
        this.isYearClosed = prevYear ? prevYear.status === 'closed' : true;

        return this.ledgerService.getCashBook(this.selectedAccountId!, fy.start_date, fy.end_date);
      })
    ).subscribe(res => {
      this.allLedger.set(res);
    });
  }

  onAccountChange(id: string): void {
    this.selectedAccountId = parseInt(id, 10);
    this.loadLedger();
  }
}
