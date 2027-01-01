import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

export type DashboardPeriod = 'this_month' | 'last_month' | 'last_90_days' | 'this_year';

export interface DashboardMetric {
  key: string;
  label: string;
  value: number;
}

export interface DashboardActivity {
  id: string;
  kind: string;
  summary: string;
  occurred_at: string;
}

export interface DashboardSummary {
  date_from: string;
  date_to: string;
  metrics: DashboardMetric[];
  activity: DashboardActivity[];
}

export interface DashboardKpiCard {
  key: string;
  label: string;
  value: number | string;
  raw_amount: string | number | null;
  gross_value?: string | null;
  delta_percent: number | null;
  tone: 'blue' | 'green' | 'purple' | 'orange';
  sparkline: number[];
}

export interface CategoryBreakdownItem {
  category: string;
  count: number;
  percentage: number;
}

export interface TrendPoint {
  label: string;
  current_amount: string | number;
  previous_amount: string | number;
}

export interface TopCourseItem {
  course_id: string;
  course_code: string;
  course_title: string;
  enrolled_count: number;
  percentage: number;
}

export interface DashboardAnalytics {
  period: DashboardPeriod;
  date_from: string;
  date_to: string;
  previous_from: string;
  previous_to: string;
  institute_name: string;
  institute_address: string;
  currency: string;
  kpis: DashboardKpiCard[];
  total_enrolled_students: number;
  category_breakdown: CategoryBreakdownItem[];
  collection_trend: TrendPoint[] | null;
  trend_max_amount: string | number | null;
  top_courses: TopCourseItem[];
  recent_activities: DashboardActivity[];
  can_view_finance: boolean;
  can_view_audit: boolean;
}

export interface InstituteSettings {
  name: string;
  address: string;
  phone: string | null;
  email: string | null;
  website: string | null;
  updated_at: string | null;
}

export interface AuditLogEntry {
  id: string;
  actor_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  summary: string;
  occurred_at: string;
}

@Injectable({ providedIn: 'root' })
export class ManagementService {
  private readonly http = inject(HttpClient);
  private readonly api = '/api/v1';

  getDashboard(dateFrom: string, dateTo: string): Observable<DashboardSummary> {
    const params = new HttpParams()
      .set('date_from', dateFrom)
      .set('date_to', dateTo);
    return this.http.get<DashboardSummary>(`${this.api}/dashboard/summary`, { params });
  }

  getDashboardAnalytics(
    period: DashboardPeriod = 'this_month',
    dateFrom?: string,
    dateTo?: string,
  ): Observable<DashboardAnalytics> {
    let params = new HttpParams().set('period', period);
    if (dateFrom) {
      params = params.set('date_from', dateFrom);
    }
    if (dateTo) {
      params = params.set('date_to', dateTo);
    }
    return this.http.get<DashboardAnalytics>(`${this.api}/dashboard/analytics`, { params });
  }

  getInstituteSettings(): Observable<InstituteSettings> {
    return this.http.get<InstituteSettings>(`${this.api}/settings/institute`);
  }

  updateInstituteSettings(
    payload: Omit<InstituteSettings, 'updated_at'>,
  ): Observable<InstituteSettings> {
    return this.http.put<InstituteSettings>(
      `${this.api}/settings/institute`,
      payload,
    );
  }

  getAuditLog(): Observable<AuditLogEntry[]> {
    return this.http.get<AuditLogEntry[]>(`${this.api}/audit`, {
      params: new HttpParams().set('limit', 50),
    });
  }
}
