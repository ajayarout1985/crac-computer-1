export type CertificateStatus = 'draft' | 'issued' | 'revoked';

export interface CertificateTemplate {
  id: string;
  name: string;
  title_text: string;
  body_text: string;
  signatory_name: string | null;
  signatory_designation: string | null;
  footer_text: string | null;
  is_default: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface CertificateTemplatePayload {
  name: string;
  title_text: string;
  body_text: string;
  signatory_name?: string | null;
  signatory_designation?: string | null;
  footer_text?: string | null;
  is_default: boolean;
  is_active: boolean;
}

export interface CertificateListItem {
  id: string;
  certificate_number: string;
  student_id: string | null;
  student_name: string;
  course_name: string;
  issue_date: string;
  grade: string | null;
  status: CertificateStatus;
  has_pdf: boolean;
  issued_at: string | null;
  revoked_at: string | null;
}

export interface CertificateRead extends CertificateListItem {
  course_id: string | null;
  enrolment_id: string | null;
  template_id: string | null;
  completion_date: string | null;
  revoke_reason: string | null;
  reissued_from_id: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface CertificateIssuedResponse extends CertificateRead {
  verification_token: string;
  verification_url: string;
}

export interface CertificatePreview {
  certificate_number: string;
  institute_name: string;
  institute_address: string;
  student_name: string;
  course_name: string;
  completion_date: string | null;
  issue_date: string;
  grade: string | null;
  template_name: string | null;
  title_text: string;
  body_text: string;
  signatory_name: string | null;
  signatory_designation: string | null;
  footer_text: string | null;
  verification_url_preview: string;
}

export interface CertificateCreatePayload {
  student_id: string;
  course_id?: string | null;
  enrolment_id?: string | null;
  template_id?: string | null;
  student_name?: string | null;
  course_name?: string | null;
  completion_date?: string | null;
  issue_date?: string | null;
  grade?: string | null;
  issue_immediately?: boolean;
}
