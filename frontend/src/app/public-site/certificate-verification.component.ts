import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { CertificateVerificationResult, PublicApiService } from './public-api.service';
import { PageMetaService } from './page-meta.service';

@Component({
  selector: 'cr-certificate-verification',
  imports: [ReactiveFormsModule],
  templateUrl: './certificate-verification.component.html',
})
export class CertificateVerificationComponent implements OnInit {
  private readonly formBuilder = inject(NonNullableFormBuilder);
  private readonly route = inject(ActivatedRoute);
  private readonly api = inject(PublicApiService);
  private readonly pageMeta = inject(PageMetaService);
  private readonly changeDetector = inject(ChangeDetectorRef);

  readonly form = this.formBuilder.group({
    verification_token: [
      '',
      [Validators.required, Validators.minLength(32), Validators.maxLength(128)],
    ],
  });

  loading = false;
  errorMessage = '';
  result: CertificateVerificationResult | null = null;

  ngOnInit(): void {
    this.pageMeta.update(
      'Certificate verification',
      'Verify an issued CRAC COMPUTER certificate using its private verification token.',
    );
    const token = this.route.snapshot.queryParamMap.get('token')?.trim() ?? '';
    if (token.length >= 32 && token.length <= 128) {
      this.form.controls.verification_token.setValue(token);
      this.submit();
    }
  }

  submit(): void {
    if (this.form.invalid || this.loading) {
      this.form.markAllAsTouched();
      return;
    }

    this.loading = true;
    this.errorMessage = '';
    this.result = null;
    this.api.verifyCertificate(this.form.controls.verification_token.value.trim()).subscribe({
      next: (result) => {
        this.result = result;
        this.loading = false;
        this.changeDetector.markForCheck();
      },
      error: (error: { status?: number }) => {
        this.loading = false;
        this.errorMessage =
          error.status === 429
            ? 'Too many verification requests. Please wait before trying again.'
            : 'Certificate verification is temporarily unavailable. Please try again later.';
        this.changeDetector.markForCheck();
      },
    });
  }
}
