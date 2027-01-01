import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import {
  AdjustmentsReport,
  CourseCollectionsReport,
  DailyCollectionsReport,
  DiscountsReport,
  OutstandingReport,
  PaymentMethodSummaryReport,
  ReportTab,
  StudentLedgerReport,
} from './reports.types';

@Injectable({ providedIn: 'root' })
export class ReportsService {
  private readonly http = inject(HttpClient);
  private readonly api = '/api/v1/reports';

  getDailyCollections(dateFrom: string, dateTo: string): Observable<DailyCollectionsReport> {
    const params = new HttpParams().set('date_from', dateFrom).set('date_to', dateTo);
    return this.http.get<DailyCollectionsReport>(`${this.api}/collections/daily`, { params });
  }

  getPaymentMethods(dateFrom: string, dateTo: string): Observable<PaymentMethodSummaryReport> {
    const params = new HttpParams().set('date_from', dateFrom).set('date_to', dateTo);
    return this.http.get<PaymentMethodSummaryReport>(`${this.api}/payment-methods`, { params });
  }

  getCourseCollections(dateFrom: string, dateTo: string): Observable<CourseCollectionsReport> {
    const params = new HttpParams().set('date_from', dateFrom).set('date_to', dateTo);
    return this.http.get<CourseCollectionsReport>(`${this.api}/courses`, { params });
  }

  getOutstanding(asOfDate: string, overdueOnly: boolean): Observable<OutstandingReport> {
    const params = new HttpParams()
      .set('as_of_date', asOfDate)
      .set('overdue_only', overdueOnly);
    return this.http.get<OutstandingReport>(`${this.api}/outstanding`, { params });
  }

  getAdjustments(dateFrom: string, dateTo: string): Observable<AdjustmentsReport> {
    const params = new HttpParams().set('date_from', dateFrom).set('date_to', dateTo);
    return this.http.get<AdjustmentsReport>(`${this.api}/adjustments`, { params });
  }

  getDiscounts(dateFrom: string, dateTo: string): Observable<DiscountsReport> {
    const params = new HttpParams().set('date_from', dateFrom).set('date_to', dateTo);
    return this.http.get<DiscountsReport>(`${this.api}/discounts`, { params });
  }

  getStudentLedger(studentId: string): Observable<StudentLedgerReport> {
    return this.http.get<StudentLedgerReport>(`${this.api}/students/${studentId}/ledger`);
  }

  exportReport(
    kind: ReportTab,
    format: 'csv' | 'pdf',
    options: {
      dateFrom?: string;
      dateTo?: string;
      asOfDate?: string;
      overdueOnly?: boolean;
      studentId?: string;
    },
  ): Observable<Blob> {
    let params = new HttpParams().set('format', format);
    if (options.dateFrom) params = params.set('date_from', options.dateFrom);
    if (options.dateTo) params = params.set('date_to', options.dateTo);
    if (options.asOfDate) params = params.set('as_of_date', options.asOfDate);
    if (options.overdueOnly !== undefined) params = params.set('overdue_only', options.overdueOnly);
    if (options.studentId) params = params.set('student_id', options.studentId);
    return this.http.get(`${this.api}/${kind}/export`, { params, responseType: 'blob' });
  }
}
