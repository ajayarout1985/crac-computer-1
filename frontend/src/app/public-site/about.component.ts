import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { InstitutePublic, PublicApiService } from './public-api.service';
import { PageMetaService } from './page-meta.service';

@Component({
  selector: 'cr-about',
  imports: [RouterLink],
  templateUrl: './about.component.html',
})
export class AboutComponent implements OnInit {
  private readonly api = inject(PublicApiService);
  private readonly pageMeta = inject(PageMetaService);
  private readonly changeDetector = inject(ChangeDetectorRef);

  institute: InstitutePublic | null = null;
  unavailable = false;

  ngOnInit(): void {
    this.pageMeta.update(
      'About the institute',
      'Learn about CRAC COMPUTER, located in Agarapada, Bhadrak, Odisha.',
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
