import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';

export interface InstitutePublic {
  name: string;
  address: string;
  phone: string | null;
  email: string | null;
  website?: string | null;
}

export interface CourseModulePublic {
  title: string;
  description: string | null;
  sort_order: number;
}

export interface CoursePublic {
  id: string;
  code: string;
  slug: string;
  title: string;
  category: string;
  short_description: string;
  description: string;
  duration: string;
  eligibility: string;
  learning_outcomes: string[];
  mode: string;
  fee_amount: string | number | null;
  currency: string;
  internship_available: boolean;
  modules: CourseModulePublic[];
}

export interface EnquiryCreate {
  full_name: string;
  phone: string;
  email?: string | null;
  interested_course_id?: string | null;
  preferred_contact_time?: string | null;
  message: string;
  privacy_consent: boolean;
}

export interface EnquiryReceipt {
  reference_id: string;
}

export interface CertificateVerificationResult {
  valid: boolean;
  certificate_number: string | null;
  student_name: string | null;
  course_name: string | null;
  issue_date: string | null;
}

@Injectable({ providedIn: 'root' })
export class PublicApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = '/api/v1/public';

  getInstitute(): Observable<InstitutePublic> {
    return this.http.get<InstitutePublic>(`${this.baseUrl}/institute`);
  }

  getCourses(): Observable<CoursePublic[]> {
    return this.http.get<CoursePublic[]>(`${this.baseUrl}/courses`);
  }

  getCourse(slug: string): Observable<CoursePublic> {
    return this.http.get<CoursePublic>(`${this.baseUrl}/courses/${encodeURIComponent(slug)}`);
  }

  submitEnquiry(body: EnquiryCreate): Observable<EnquiryReceipt> {
    return this.http.post<EnquiryReceipt>(`${this.baseUrl}/enquiries`, body);
  }

  verifyCertificate(verificationToken: string): Observable<CertificateVerificationResult> {
    return this.http.post<CertificateVerificationResult>(
      `${this.baseUrl}/certificate-verification`,
      { verification_token: verificationToken },
    );
  }
}
