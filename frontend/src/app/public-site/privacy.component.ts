import { Component, OnInit, inject } from '@angular/core';
import { PageMetaService } from './page-meta.service';

@Component({
  selector: 'cr-privacy',
  templateUrl: './privacy.component.html',
})
export class PrivacyComponent implements OnInit {
  private readonly pageMeta = inject(PageMetaService);

  ngOnInit(): void {
    this.pageMeta.update(
      'Privacy policy',
      'Read how CRAC COMPUTER uses information submitted through public website enquiries.',
    );
  }
}
