import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { InstitutePublic, PublicApiService } from './public-api.service';
import { PageMetaService } from './page-meta.service';

@Component({
  selector: 'cr-contact',
  imports: [RouterLink],
  templateUrl: './contact.component.html',
})
export class ContactComponent implements OnInit {
  private readonly api = inject(PublicApiService);
  private readonly pageMeta = inject(PageMetaService);
  private readonly changeDetector = inject(ChangeDetectorRef);

  institute: InstitutePublic | null = null;
  unavailable = false;

  get mapUrl(): string | null {
    return this.institute
      ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(this.institute.address)}`
      : null;
  }

  ngOnInit(): void {
    this.pageMeta.update(
      'Contact',
      'Contact CRAC COMPUTER in Agarapada, Bhadrak, or send an enquiry online.',
    );
    this.api.getInstitute().subscribe({
      next: (institute) => {
        this.institute = institute;
        this.changeDetector.markForCheck();
      },
      error: () => {
        this.unavailable = true;
        this.changeDetector.markForCheck();
      },
    });
  }
}
