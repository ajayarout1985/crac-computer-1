import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { TitleCasePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { CoursePublic, InstitutePublic, PublicApiService } from './public-api.service';
import { PageMetaService } from './page-meta.service';

@Component({
  selector: 'cr-home',
  imports: [RouterLink, TitleCasePipe],
  templateUrl: './home.component.html',
  styleUrl: './home.component.css',
})
export class HomeComponent implements OnInit {
  private readonly api = inject(PublicApiService);
  private readonly pageMeta = inject(PageMetaService);
  private readonly changeDetector = inject(ChangeDetectorRef);

  institute: InstitutePublic | null = null;
  courses: CoursePublic[] = [];
  coursesLoading = true;
  coursesUnavailable = false;

  ngOnInit(): void {
    this.pageMeta.update(
      'Build your digital skills',
      'Explore computer education and practical training at CRAC COMPUTER in Agarapada, Bhadrak.',
    );
    this.api.getInstitute().subscribe({
      next: (institute) => {
        this.institute = institute;
        this.changeDetector.markForCheck();
      },
    });
    this.api.getCourses().subscribe({
      next: (courses) => {
        this.courses = courses.slice(0, 3);
        this.coursesLoading = false;
        this.changeDetector.markForCheck();
      },
      error: () => {
        this.coursesUnavailable = true;
        this.coursesLoading = false;
        this.changeDetector.markForCheck();
      },
    });
  }
}
