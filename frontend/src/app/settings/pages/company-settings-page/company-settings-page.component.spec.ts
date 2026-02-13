import { ComponentFixture, TestBed } from '@angular/core/testing';
import { CompanySettingsPageComponent } from './company-settings-page.component';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TranslateModule } from '@ngx-translate/core';

describe('CompanySettingsPageComponent', () => {
    let component: CompanySettingsPageComponent;
    let fixture: ComponentFixture<CompanySettingsPageComponent>;

    beforeEach(async () => {
        await TestBed.configureTestingModule({
            imports: [CompanySettingsPageComponent, TranslateModule.forRoot()],
            providers: [
                provideHttpClient(),
                provideHttpClientTesting()
            ]
        }).compileComponents();

        fixture = TestBed.createComponent(CompanySettingsPageComponent);
        component = fixture.componentInstance;
        fixture.detectChanges();
    });

    it('should create', () => {
        expect(component).toBeTruthy();
    });
});
