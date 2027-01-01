import { HttpClient, HttpHeaders, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { PaginatedResponse } from '../academics/academics.types';
import {
  FeePlan,
  FeePlanCreatePayload,
  FeePlanStatus,
  FinanceReportSummary,
  Payment,
  PaymentAdjustmentPayload,
  PaymentCreatePayload,
  StudentFeeSummary,
} from './finance.types';

@Injectable({ providedIn: 'root' })
export class FinanceService {
  private readonly http = inject(HttpClient);
  private readonly api = '/api/v1';

  listFeePlans(filters: {
    student_id?: string;
    enrolment_id?: string;
    status?: FeePlanStatus | '';
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<FeePlan>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.student_id) params = params.set('student_id', filters.student_id);
    if (filters.enrolment_id) params = params.set('enrolment_id', filters.enrolment_id);
    if (filters.status) params = params.set('status', filters.status);
    return this.http.get<PaginatedResponse<FeePlan>>(`${this.api}/fees/plans`, { params });
  }

  createFeePlan(payload: FeePlanCreatePayload): Observable<FeePlan> {
    return this.http.post<FeePlan>(`${this.api}/fees/plans`, payload);
  }

  getMyFeeSummary(): Observable<StudentFeeSummary> {
    return this.http.get<StudentFeeSummary>(`${this.api}/fees/my-summary`);
  }

  getStudentFeeSummary(studentId: string): Observable<StudentFeeSummary> {
    return this.http.get<StudentFeeSummary>(`${this.api}/fees/students/${studentId}/summary`);
  }

  listPayments(filters: {
    student_id?: string;
    enrolment_id?: string;
    date_from?: string;
    date_to?: string;
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<Payment>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.student_id) params = params.set('student_id', filters.student_id);
    if (filters.enrolment_id) params = params.set('enrolment_id', filters.enrolment_id);
    if (filters.date_from) params = params.set('date_from', filters.date_from);
    if (filters.date_to) params = params.set('date_to', filters.date_to);
    return this.http.get<PaginatedResponse<Payment>>(`${this.api}/payments`, { params });
  }

  postPayment(payload: PaymentCreatePayload, idempotencyKey: string): Observable<Payment> {
    const headers = new HttpHeaders().set('Idempotency-Key', idempotencyKey);
    return this.http.post<Payment>(`${this.api}/payments`, payload, { headers });
  }

  postAdjustment(
    paymentId: string,
    payload: PaymentAdjustmentPayload,
    idempotencyKey: string,
  ): Observable<Payment> {
    const headers = new HttpHeaders().set('Idempotency-Key', idempotencyKey);
    return this.http.post<Payment>(
      `${this.api}/payments/${paymentId}/adjustments`,
      payload,
      { headers },
    );
  }

  downloadReceiptPdf(receiptId: string): Observable<Blob> {
    return this.http.get(`${this.api}/receipts/${receiptId}/download`, {
      responseType: 'blob',
    });
  }

  getReportSummary(dateFrom: string, dateTo: string): Observable<FinanceReportSummary> {
    const params = new HttpParams().set('date_from', dateFrom).set('date_to', dateTo);
    return this.http.get<FinanceReportSummary>(`${this.api}/finance/reports/summary`, {
      params,
    });
  }
}

export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
