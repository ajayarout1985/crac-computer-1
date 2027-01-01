import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import {
  AbstractControl,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  ValidatorFn,
  Validators,
} from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { CoursePublic, EnquiryCreate, PublicApiService } from './public-api.service';
import { PageMetaService } from './page-meta.service';

const phoneDigitsValidator: ValidatorFn = (control: AbstractControl): ValidationErrors | null => {
  const digits = String(control.value ?? '').replace(/\D/g, '').length;
  return digits >= 7 && digits <= 15 ? null : { phoneDigits: true };
};

@Component({
  selector: 'cr-admissions',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './admissions.component.html',
})
export class AdmissionsComponent implements OnInit {
  private readonly formBuilder = inject(NonNullableFormBuilder);
  private readonly api = inject(PublicApiService);
  private readonly route = inject(ActivatedRoute);
  private readonly pageMeta = inject(PageMetaService);
  private readonly changeDetector = inject(ChangeDetectorRef);

  readonly form = this.formBuilder.group({
    full_name: ['', [Validators.required, Validators.minLength(2), Validators.maxLength(120)]],
    phone: [
      '',
      [
        Validators.required,
        Validators.minLength(7),
        Validators.maxLength(32),
        Validators.pattern(/^[0-9+().\-\s]+$/),
        phoneDigitsValidator,
      ],
    ],
    email: ['', [Validators.email, Validators.maxLength(254)]],
    interested_course_id: [''],
    preferred_contact_time: ['', Validators.maxLength(100)],
    message: ['', [Validators.required, Validators.minLength(10), Validators.maxLength(2000)]],
    privacy_consent: [false, Validators.requiredTrue],
  });

  courses: CoursePublic[] = [];
  coursesUnavailable = false;
  submitting = false;
  errorMessage = '';
  referenceId = '';

  ngOnInit(): void {
    this.pageMeta.update(
      'Admissions enquiry',
      'Send an enquiry to CRAC COMPUTER about courses and admissions.',
    );
    const requestedCourseId = this.route.snapshot.queryParamMap.get('course');
    this.api.getCourses().subscribe({
      next: (courses) => {
        this.courses = courses;
        if (requestedCourseId && courses.some((course) => course.id === requestedCourseId)) {
          this.form.controls.interested_course_id.setValue(requestedCourseId);
        }
        this.changeDetector.markForCheck();
      },
      error: () => {
        this.coursesUnavailable = true;
        this.changeDetector.markForCheck();
      },
    });
  }

  submit(): void {
    if (this.form.invalid || this.submitting) {
      this.form.markAllAsTouched();
      return;
    }

    const values = this.form.getRawValue();
    const body: EnquiryCreate = {
      ...values,
      email: values.email.trim() || null,
      interested_course_id: values.interested_course_id || null,
      preferred_contact_time: values.preferred_contact_time.trim() || null,
    };
    this.submitting = true;
    this.errorMessage = '';
    this.referenceId = '';
    this.api.submitEnquiry(body).subscribe({
      next: (receipt) => {
        this.referenceId = receipt.reference_id;
        this.submitting = false;
        this.form.reset({
          full_name: '',
          phone: '',
          email: '',
          interested_course_id: '',
          preferred_contact_time: '',
          message: '',
          privacy_consent: false,
        });
        this.changeDetector.markForCheck();
      },
      error: (error: { status?: number }) => {
        this.submitting = false;
        this.errorMessage =
          error.status === 429
            ? 'Too many enquiries were sent from this connection. Please try again later.'
            : 'Your enquiry could not be sent. Please check the form and try again.';
        this.changeDetector.markForCheck();
      },
    });
  }
}
