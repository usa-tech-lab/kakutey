import { ComponentFixture, TestBed } from '@angular/core/testing';

import { BsTableComponent } from './bs-table.component';

describe('BsTableComponent', () => {
  let component: BsTableComponent;
  let fixture: ComponentFixture<BsTableComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [BsTableComponent]
    })
    .compileComponents();

    fixture = TestBed.createComponent(BsTableComponent);
    component = fixture.componentInstance;
    component.data = {
      year: 2024,
      sections: [],
      net_income: 0,
      is_balanced: true
    };
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
