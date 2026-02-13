import { Component, OnInit, inject, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule, ReactiveFormsModule, FormBuilder, FormGroup, Validators } from '@angular/forms';
import { TranslateModule, TranslateService } from '@ngx-translate/core';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { AccountService, Account } from '../../../core/services/account/account.service';
import { FiscalYearService } from '../../../core/services/fiscal-year/fiscal-year.service';
import { NotificationService } from '../../../core/services/notification/notification.service';

@Component({
    selector: 'app-account-settings-page',
    standalone: true,
    imports: [CommonModule, TranslateModule, FormsModule, ReactiveFormsModule, MatFormFieldModule, MatInputModule, MatIconModule],
    templateUrl: './account-settings-page.component.html',
    styleUrls: ['./account-settings-page.component.scss']
})
export class AccountSettingsPageComponent implements OnInit {
    private fb = inject(FormBuilder);
    private accountService = inject(AccountService);
    private translate = inject(TranslateService);
    private fiscalYearService = inject(FiscalYearService);
    private notificationService = inject(NotificationService);

    allAccounts = signal<Account[]>([]);
    searchTerm = signal<string>('');

    filteredAccounts = computed(() => {
        const term = this.searchTerm().toLowerCase();
        const accounts = this.allAccounts();
        if (!term) return accounts;

        return accounts.filter(a => 
            a.name.toLowerCase().includes(term) ||
            a.code.toLowerCase().includes(term) ||
            (a.report_category || '').toLowerCase().includes(term) ||
            (a.standard_code || '').toLowerCase().includes(term)
        );
    });

    accountForm!: FormGroup;
    isEditing = false;
    currentEditingEid: number | null = null;
    showForm = false;
    isClosed$ = this.fiscalYearService.isCurrentYearClosed$;

    categories = ['asset', 'liability', 'equity', 'revenue', 'expense'];

    ngOnInit(): void {
        this.initForm();
        this.loadAccounts();
        this.notificationService.on('account_updated').subscribe(() => {
            this.loadAccounts();
        });
        this.isClosed$.subscribe(closed => {
            if (closed) {
                this.accountForm?.disable();
            } else {
                this.accountForm?.enable();
            }
        });
    }

    initForm(): void {
        this.accountForm = this.fb.group({
            code: ['', Validators.required],
            name: ['', Validators.required],
            category: ['asset', Validators.required],
            display_order: [0, Validators.required],
            report_type: ['BS'],
            report_category: [''],
            report_item_name: [''],
            standard_code: [''],
            parent_entity_id: [null],
            is_abstract: [0]
        });
    }

    loadAccounts(): void {
        this.accountService.getAccounts().subscribe((accs: Account[]) => {
            this.allAccounts.set(accs);
        });
    }

    get hasCashAccount(): boolean {
        return this.allAccounts().some(a => a.name === '現金');
    }

    get hasDepositAccount(): boolean {
        return this.allAccounts().some(a => a.name === '普通預金');
    }

    onAdd(): void {
        this.isEditing = false;
        this.currentEditingEid = null;
        this.accountForm.reset({ 
            category: 'asset', 
            display_order: 0,
            report_type: 'BS',
            report_category: '',
            report_item_name: '',
            standard_code: '',
            parent_entity_id: null,
            is_abstract: 0
        });
        this.showForm = true;
    }

    onEdit(acc: Account): void {
        this.isEditing = true;
        this.currentEditingEid = acc.entity_id;
        this.accountForm.patchValue({
            code: acc.code,
            name: acc.name,
            category: acc.category,
            display_order: acc.display_order,
            report_type: acc.report_type || 'BS',
            report_category: acc.report_category || '',
            report_item_name: acc.report_item_name || '',
            standard_code: acc.standard_code || '',
            parent_entity_id: acc.parent_entity_id,
            is_abstract: acc.is_abstract || 0
        });
        this.showForm = true;
    }

    onCancel(): void {
        this.showForm = false;
        this.accountForm.reset();
    }

    onSubmit(): void {
        if (this.accountForm.invalid) return;

        if (this.isEditing && this.currentEditingEid !== null) {
            const acc = this.allAccounts().find(a => a.entity_id === this.currentEditingEid);
            if (!acc) return;

            this.accountService.updateAccount(this.currentEditingEid, {
                ...this.accountForm.value,
                expected_revision: acc.revision
            }).subscribe({
                next: () => {
                    this.showSuccess();
                    this.loadAccounts();
                    this.showForm = false;
                },
                error: (err) => this.showError(err)
            });
        } else {
            this.accountService.createAccount(this.accountForm.value).subscribe({
                next: () => {
                    this.showSuccess();
                    this.loadAccounts();
                    this.showForm = false;
                },
                error: (err) => this.showError(err)
            });
        }
    }

    onDelete(acc: Account): void {
        this.translate.get('SETTINGS.ACCOUNTS.CONFIRM_DELETE').subscribe((msg: string) => {
            if (confirm(msg)) {
                this.accountService.deleteAccount(acc.entity_id).subscribe({
                    next: () => {
                        this.translate.get('SETTINGS.ACCOUNTS.DELETE_SUCCESS').subscribe((m: string) => alert(m));
                        this.loadAccounts();
                    },
                    error: (err: any) => this.showError(err)
                });
            }
        });
    }

    private showSuccess(): void {
        this.translate.get('SETTINGS.ACCOUNTS.SAVE_SUCCESS').subscribe(msg => alert(msg));
    }

    private showError(err: any): void {
        this.translate.get('SETTINGS.ACCOUNTS.SAVE_ERROR').subscribe(msg => {
            alert(msg + ': ' + (err.error?.detail || err.message));
        });
    }
}
