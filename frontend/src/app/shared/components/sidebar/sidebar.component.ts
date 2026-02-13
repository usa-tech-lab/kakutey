import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { TranslateModule } from '@ngx-translate/core';
import { FiscalYearSelectorComponent } from '../fiscal-year-selector/fiscal-year-selector.component';

@Component({
  selector: 'app-sidebar',
  standalone: true,
  imports: [CommonModule, RouterModule, TranslateModule, FiscalYearSelectorComponent],
  templateUrl: './sidebar.component.html',
  styleUrls: ['./sidebar.component.scss']
})
export class SidebarComponent {
  menuItems = [
    { label: 'SIDEBAR.JOURNALS', icon: 'list', route: '/journals' },
    { label: 'SIDEBAR.JOURNAL_HISTORY', icon: 'history', route: '/journals/history' },
    { label: 'SIDEBAR.CASH_BOOK', icon: 'payments', route: '/ledgers/cash' },
    { label: 'SIDEBAR.DEPOSIT_BOOK', icon: 'account_balance', route: '/ledgers/deposit' },
    { label: 'SIDEBAR.EXPENSE_BOOK', icon: 'receipt_long', route: '/ledgers/expense' },
    { label: 'SIDEBAR.FIXED_ASSETS', icon: 'inventory', route: '/fixed-assets' },
    { label: 'SIDEBAR.GENERAL_LEDGER', icon: 'menu_book', route: '/ledgers/general' },
    { label: 'SIDEBAR.PL', icon: 'trending_up', route: '/pl' },
    { label: 'SIDEBAR.BS', icon: 'account_balance', route: '/bs' },
    { label: 'SIDEBAR.EVIDENCE_SEARCH', icon: 'search', route: '/evidence/search' },
    { label: 'SIDEBAR.ACCOUNT_SETTINGS', icon: 'settings', route: '/settings/accounts' },
    { label: 'SIDEBAR.COMPANY_INFO', icon: 'business', route: '/settings/company' },
    { label: 'SIDEBAR.CLOSING', icon: 'lock_reset', route: '/settings/closing' },
    { label: 'SIDEBAR.EXPORT', icon: 'download', route: '/export' }
  ];
}
