import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { PaginatedResponse } from '../academics/academics.types';
import {
  CertificateCreatePayload,
  CertificateIssuedResponse,
  CertificateListItem,
  CertificatePreview,
  CertificateRead,
  CertificateStatus,
  CertificateTemplate,
  CertificateTemplatePayload,
} from './certificates.types';

@Injectable({ providedIn: 'root' })
export class CertificatesService {
  private readonly http = inject(HttpClient);
  private readonly api = '/api/v1/certificates';

  listTemplates(): Observable<CertificateTemplate[]> {
    return this.http.get<CertificateTemplate[]>(`${this.api}/templates`);
  }

  createTemplate(payload: CertificateTemplatePayload): Observable<CertificateTemplate> {
    return this.http.post<CertificateTemplate>(`${this.api}/templates`, payload);
  }

  updateTemplate(
    id: string,
    payload: Partial<CertificateTemplatePayload>,
  ): Observable<CertificateTemplate> {
    return this.http.patch<CertificateTemplate>(`${this.api}/templates/${id}`, payload);
  }

  deleteTemplate(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/templates/${id}`);
  }

  listCertificates(filters: {
    search?: string;
    status?: CertificateStatus | '';
    student_id?: string;
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<CertificateListItem>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.search?.trim()) params = params.set('search', filters.search.trim());
    if (filters.status) params = params.set('status', filters.status);
    if (filters.student_id) params = params.set('student_id', filters.student_id);
    return this.http.get<PaginatedResponse<CertificateListItem>>(this.api, { params });
  }

  listMyCertificates(): Observable<CertificateListItem[]> {
    return this.http.get<CertificateListItem[]>(`${this.api}/my`);
  }

  previewCertificate(payload: CertificateCreatePayload): Observable<CertificatePreview> {
    return this.http.post<CertificatePreview>(`${this.api}/preview`, payload);
  }

  createCertificate(
    payload: CertificateCreatePayload,
  ): Observable<CertificateIssuedResponse | CertificateRead> {
    return this.http.post<CertificateIssuedResponse | CertificateRead>(this.api, payload);
  }

  issueDraft(id: string): Observable<CertificateIssuedResponse> {
    return this.http.post<CertificateIssuedResponse>(`${this.api}/${id}/issue`, {});
  }

  revokeCertificate(id: string, reason: string): Observable<CertificateRead> {
    return this.http.post<CertificateRead>(`${this.api}/${id}/revoke`, { reason });
  }

  reissueCertificate(
    id: string,
    payload: { reason: string; grade?: string | null },
  ): Observable<CertificateIssuedResponse> {
    return this.http.post<CertificateIssuedResponse>(`${this.api}/${id}/reissue`, payload);
  }

  downloadPdf(id: string): Observable<Blob> {
    return this.http.get(`${this.api}/${id}/download`, { responseType: 'blob' });
  }
}
