import { Component, OnInit, inject } from '@angular/core';
import { PageMetaService } from './page-meta.service';

@Component({
  selector: 'cr-terms',
  templateUrl: './terms.component.html',
})
export class TermsComponent implements OnInit {
  private readonly pageMeta = inject(PageMetaService);

  ngOnInit(): void {
    this.pageMeta.update(
      'Terms of use',
      'Review the terms for using CRAC COMPUTER public website information and certificate verification.',
    );
  }
}
