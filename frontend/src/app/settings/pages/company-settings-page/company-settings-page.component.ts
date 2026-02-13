import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule, ReactiveFormsModule, FormBuilder, FormGroup, Validators } from '@angular/forms';
import { TranslateModule, TranslateService } from '@ngx-translate/core';
import { CompanyService } from '../../../core/services/company/company.service';
import { NotificationService } from '../../../core/services/notification/notification.service';

@Component({
    selector: 'app-company-settings-page',
    standalone: true,
    imports: [CommonModule, FormsModule, ReactiveFormsModule, TranslateModule],
    templateUrl: './company-settings-page.component.html',
    styleUrls: ['./company-settings-page.component.scss']
})
export class CompanySettingsPageComponent implements OnInit {
    private fb = inject(FormBuilder);
    private companyService = inject(CompanyService);
    private translate = inject(TranslateService);
    private notificationService = inject(NotificationService);

    companyForm!: FormGroup;

    ngOnInit(): void {
        this.initCompanyForm();
        this.loadCompany();
        this.notificationService.on('company_updated').subscribe(() => {
            this.loadCompany();
        });
    }

    initCompanyForm(): void {
        this.companyForm = this.fb.group({
            name: ['', Validators.required],
            registration_number: [''],
            fiscal_year_start_month: [1, [Validators.required, Validators.min(1), Validators.max(12)]]
        });
    }

    loadCompany(): void {
        this.companyService.getCompany().subscribe(comp => {
            this.companyForm.patchValue(comp);
        });
    }

    saveCompany(): void {
        if (this.companyForm.valid) {
            this.companyService.updateCompany(this.companyForm.value).subscribe({
                next: () => {
                    this.translate.get('SETTINGS.COMPANY.SAVE_SUCCESS').subscribe(msg => alert(msg));
                },
                error: (err) => {
                    this.translate.get('SETTINGS.COMPANY.SAVE_ERROR').subscribe(msg => alert(msg + ': ' + err.error.detail));
                }
            });
        }
    }
}
