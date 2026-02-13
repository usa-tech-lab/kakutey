import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AccountSettingsPageComponent } from './account-settings-page.component';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TranslateModule } from '@ngx-translate/core';

describe('AccountSettingsPageComponent', () => {
    let component: AccountSettingsPageComponent;
    let fixture: ComponentFixture<AccountSettingsPageComponent>;

    beforeEach(async () => {
        await TestBed.configureTestingModule({
            imports: [AccountSettingsPageComponent, TranslateModule.forRoot()],
            providers: [
                provideHttpClient(),
                provideHttpClientTesting()
            ]
        }).compileComponents();

        fixture = TestBed.createComponent(AccountSettingsPageComponent);
        component = fixture.componentInstance;
        fixture.detectChanges();
    });

    it('should create', () => {
        expect(component).toBeTruthy();
    });
});
