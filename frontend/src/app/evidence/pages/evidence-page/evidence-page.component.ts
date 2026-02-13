import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { EvidenceSearchComponent } from '../../components/evidence-search/evidence-search.component';

@Component({
  selector: 'app-evidence-page',
  standalone: true,
  imports: [CommonModule, EvidenceSearchComponent],
  template: `
    <div class="evidence-page">
      <app-evidence-search></app-evidence-search>
    </div>
  `,
  styles: [`
    .evidence-page {
      display: flex;
      flex-direction: column;
      gap: 30px;
    }
  `]
})
export class EvidencePageComponent {}
