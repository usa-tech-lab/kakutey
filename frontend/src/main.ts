import { APP_INITIALIZER, enableProdMode, provideZoneChangeDetection } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideHttpClient, withInterceptorsFromDi } from '@angular/common/http';
import { provideRouter } from '@angular/router';

import { AppComponent } from './app/app.component';
import { APP_CONFIG } from './environments/environment';
import { provideTranslateService, TranslateService } from '@ngx-translate/core';
import { provideTranslateHttpLoader } from '@ngx-translate/http-loader';
import { PageNotFoundComponent } from './app/shared/components';
import { JournalsPageComponent } from './app/journals/pages/journals-page/journals-page.component';
import { JournalHistoryPageComponent } from './app/journals/pages/journal-history-page/journal-history-page.component';
import { EvidencePageComponent } from './app/evidence/pages/evidence-page/evidence-page.component';
import { LedgerPageComponent } from './app/ledgers/pages/ledger-page/ledger-page.component';
import { AccountSettingsPageComponent } from './app/settings/pages/account-settings-page/account-settings-page.component';
import { CompanySettingsPageComponent } from './app/settings/pages/company-settings-page/company-settings-page.component';
import { ClosingPageComponent } from './app/settings/pages/closing-page/closing-page.component';
import { FinancialStatementsPageComponent } from './app/financial-statements/financial-statements-page/financial-statements-page.component';
import { ExportPageComponent } from './app/export/pages/export-page/export-page.component';
import { FiscalYearService } from './app/core/services/fiscal-year/fiscal-year.service';
import { forkJoin } from 'rxjs';

function initializeApp(fiscalYearService: FiscalYearService, translate: TranslateService) {
  return () => {
    translate.setDefaultLang('ja');
    return forkJoin([
      fiscalYearService.loadFiscalYearInfo(),
      translate.use('ja')
    ]);
  };
}

if (APP_CONFIG.production) {
  enableProdMode();
}

bootstrapApplication(AppComponent, {
  providers: [
    provideZoneChangeDetection(), provideHttpClient(withInterceptorsFromDi()),
    provideTranslateService({
      loader: provideTranslateHttpLoader({
        prefix: './assets/i18n/',
        suffix: '.json'
      }),
      fallbackLang: 'ja',
      lang: 'ja'
    }),
    {
      provide: APP_INITIALIZER,
      useFactory: initializeApp,
      deps: [FiscalYearService, TranslateService],
      multi: true
    },
    provideRouter([
      {
        path: '',
        redirectTo: 'journals',
        pathMatch: 'full'
      },
      {
        path: 'journals',
        component: JournalsPageComponent
      },
      {
        path: 'journals/history',
        component: JournalHistoryPageComponent
      },
      {
        path: 'evidence/search',
        component: EvidencePageComponent
      },
      {
        path: 'ledgers/cash',
        component: LedgerPageComponent
      },
      {
        path: 'ledgers/deposit',
        component: LedgerPageComponent
      },
      {
        path: 'ledgers/expense',
        component: LedgerPageComponent
      },
      {
        path: 'fixed-assets',
        component: LedgerPageComponent
      },
      {
        path: 'ledgers/general',
        component: LedgerPageComponent
      },
      {
        path: 'pl',
        component: FinancialStatementsPageComponent,
        data: { type: 'PL' }
      },
      {
        path: 'bs',
        component: FinancialStatementsPageComponent,
        data: { type: 'BS' }
      },
      {
        path: 'settings/accounts',
        component: AccountSettingsPageComponent
      },
      {
        path: 'settings/company',
        component: CompanySettingsPageComponent
      },
      {
        path: 'settings/closing',
        component: ClosingPageComponent
      },
      {
        path: 'export',
        component: ExportPageComponent
      },
      {
        path: '**',
        component: PageNotFoundComponent
      }
    ])
  ]
}).catch(err => console.error(err));
