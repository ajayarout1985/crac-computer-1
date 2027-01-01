import { ChangeDetectorRef, Component, inject, OnInit } from '@angular/core';
import {
  FormBuilder,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { AuthService } from './auth.service';
import { InstituteSettings, ManagementService } from './management.service';

@Component({
  selector: 'cr-institute-settings',
  imports: [ReactiveFormsModule],
  template: `
    <section class="page">
      <p class="eyebrow">INSTITUTE CONFIGURATION</p>
      <h1>Institute settings</h1>
      <p class="intro">Manage the institute details used across the public site.</p>

      @if (loading) {
        <p role="status">Loading institute settings…</p>
      } @else if (loadError) {
        <div class="state error" role="alert">
          <strong>Settings could not be loaded.</strong>
          <p>{{ loadError }}</p>
          <button type="button" (click)="load()">Try again</button>
        </div>
      } @else {
        @if (successMessage) {
          <p class="state success" role="status">{{ successMessage }}</p>
        }
        @if (saveError) {
          <p class="state error" role="alert">{{ saveError }}</p>
        }
        <form [formGroup]="form" (ngSubmit)="save()">
          <label>
            Institute name
            <input formControlName="name" [readOnly]="!canEdit" autocomplete="organization" />
          </label>
          @if (form.controls.name.touched && form.controls.name.invalid) {
            <small class="field-error">Enter an institute name.</small>
          }
          <label>
            Address
            <textarea formControlName="address" rows="3" [readOnly]="!canEdit" autocomplete="street-address"></textarea>
          </label>
          @if (form.controls.address.touched && form.controls.address.invalid) {
            <small class="field-error">Enter an institute address.</small>
          }
          <div class="two-col">
            <label>
              Official phone
              <input formControlName="phone" type="tel" [readOnly]="!canEdit" autocomplete="tel" />
            </label>
            <label>
              Official email
              <input formControlName="email" type="email" [readOnly]="!canEdit" autocomplete="email" />
            </label>
          </div>
          @if (form.controls.email.touched && form.controls.email.invalid) {
            <small class="field-error">Enter a valid email address or leave it blank.</small>
          }
          <label>
            Website
            <input formControlName="website" type="url" [readOnly]="!canEdit" placeholder="https://" autocomplete="url" />
          </label>
          @if (form.controls.website.touched && form.controls.website.invalid) {
            <small class="field-error">Enter a valid website URL or leave it blank.</small>
          }

          @if (canEdit) {
            <button type="submit" [disabled]="saving || form.invalid">
              {{ saving ? 'Saving…' : 'Save institute details' }}
            </button>
          } @else {
            <p class="permission-note">Only a super administrator can edit institute settings.</p>
          }
        </form>
      }
    </section>
  `,
  styles: `
    :host { display: block; }
    .page { max-width: 52rem; margin: 0 auto; }
    h1 { margin: .35rem 0; color: #142d4e; font-size: clamp(1.8rem, 3vw, 2.4rem); }
    .eyebrow { color: #1d5b9e; font-size: .75rem; font-weight: 750; letter-spacing: .12em; }
    .intro, .permission-note { color: #526179; line-height: 1.5; }
    form { display: grid; gap: .55rem; margin-top: 1.5rem; padding: clamp(1rem, 3vw, 1.75rem); border: 1px solid #dfe7f0; border-radius: .75rem; background: #fff; }
    label { display: grid; gap: .4rem; margin-top: .55rem; color: #34445c; font-size: .9rem; font-weight: 650; }
    input, textarea { width: 100%; min-height: 2.7rem; padding: .65rem .75rem; border: 1px solid #cbd6e3; border-radius: .45rem; color: #263b56; background: #fff; font: inherit; }
    textarea { resize: vertical; }
    input[readonly], textarea[readonly] { background: #f7f9fc; color: #526179; }
    .two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
    button { justify-self: start; min-height: 2.7rem; margin-top: .65rem; padding: .55rem 1rem; border: 0; border-radius: .45rem; color: #fff; background: #174f87; font-weight: 700; cursor: pointer; }
    button:disabled { opacity: .6; cursor: wait; }
    .state { padding: .9rem 1rem; border-radius: .5rem; }
    .error, .field-error { color: #a32626; }
    .error { background: #fff1f1; }
    .success { color: #17613c; background: #edf8f1; }
    .field-error { font-size: .8rem; }
    @media (max-width: 600px) { .two-col { grid-template-columns: 1fr; gap: .1rem; } }
  `,
})
export class InstituteSettingsComponent implements OnInit {
  private readonly formBuilder = inject(FormBuilder);
  private readonly management = inject(ManagementService);
  private readonly auth = inject(AuthService);
  private readonly cdr = inject(ChangeDetectorRef);

  readonly form = this.formBuilder.nonNullable.group({
    name: ['', [Validators.required, Validators.minLength(2), Validators.maxLength(160)]],
    address: ['', [Validators.required, Validators.minLength(2), Validators.maxLength(320)]],
    phone: [''],
    email: ['', Validators.email],
    website: ['', Validators.pattern(/^https?:\/\/.+/i)],
  });
  loading = true;
  saving = false;
  loadError = '';
  saveError = '';
  successMessage = '';

  get canEdit(): boolean {
    return this.auth.currentUser?.role === 'super_admin';
  }

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.loadError = '';
    this.management.getInstituteSettings().subscribe({
      next: (settings) => {
        this.setForm(settings);
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: () => {
        this.loadError = 'Check your connection and try again.';
        this.loading = false;
        this.cdr.markForCheck();
      },
    });
  }

  save(): void {
    this.form.markAllAsTouched();
    if (!this.canEdit || this.form.invalid || this.saving) {
      return;
    }

    this.saving = true;
    this.saveError = '';
    this.successMessage = '';
    const value = this.form.getRawValue();
    this.management
      .updateInstituteSettings({
        ...value,
        phone: value.phone.trim() || null,
        email: value.email.trim() || null,
        website: value.website.trim() || null,
      })
      .subscribe({
        next: (settings) => {
          this.setForm(settings);
          this.successMessage = 'Institute settings saved.';
          this.saving = false;
          this.cdr.markForCheck();
        },
        error: () => {
          this.saveError = 'Settings were not saved. Check your connection and try again.';
          this.saving = false;
          this.cdr.markForCheck();
        },
      });
  }

  private setForm(settings: InstituteSettings): void {
    this.form.setValue({
      name: settings.name,
      address: settings.address,
      phone: settings.phone ?? '',
      email: settings.email ?? '',
      website: settings.website ?? '',
    });
  }
}
