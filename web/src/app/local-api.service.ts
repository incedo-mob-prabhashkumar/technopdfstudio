import { HttpClient, HttpHeaders, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { HOSTED_API_BASE_URL } from './deployment-config';

export interface ApiDocumentSummary {
  document_id: string;
  revision: number;
  page_count: number;
  dirty: boolean;
}

export interface ApiRevisionSummary extends ApiDocumentSummary {
  can_undo: boolean;
  can_redo: boolean;
}

export interface ApiCommandResult extends ApiDocumentSummary {
  result: unknown;
}

export interface ApiPageObject {
  handle: string;
  kind: 'text_run' | 'image' | 'shape' | 'link';
  text: string | null;
  bounds: [number, number, number, number] | null;
  resource_name: string | null;
  font_name: string | null;
  font_size: number | null;
  editable: boolean;
  limitation: string;
}

export interface ApiDocumentMetadata extends ApiDocumentSummary {
  title: string | null;
  author: string | null;
  subject: string | null;
  creator: string | null;
  producer: string | null;
  keywords: string | null;
  creation_date: string | null;
  modification_date: string | null;
  file_size_bytes: number;
  pdf_version: string | null;
  is_encrypted: boolean;
  has_signatures: boolean | null;
  pages: Array<{ page_number: number; width_points: number; height_points: number; rotation_degrees: number }>;
}

interface ApiDocumentList {
  documents: ApiDocumentSummary[];
}

interface ApiSearchResult { hits: Array<{ page_number: number; snippet: string; match_count: number }>; }

interface ApiErrorBody {
  error?: {
    code?: string;
    message?: string;
    request_id?: string;
  };
}

@Injectable({ providedIn: 'root' })
export class LocalApiService {
  private readonly http = inject(HttpClient);

  async listDocuments(baseUrl: string, token: string): Promise<ApiDocumentSummary[]> {
    const result = await firstValueFrom(
      this.http.get<ApiDocumentList>(this.url(baseUrl, '/api/v1/documents'), {
        headers: this.headers(token),
      }),
    );
    return result.documents;
  }

  async createBlank(baseUrl: string, token: string): Promise<ApiDocumentSummary> {
    return firstValueFrom(
      this.http.post<ApiDocumentSummary>(
        this.url(baseUrl, '/api/v1/documents/create'),
        { page_width: 612, page_height: 792, approved: true },
        { headers: this.headers(token) },
      ),
    );
  }

  async createPdfFromImages(
    baseUrl: string,
    token: string,
    files: File[],
    options: { dpi: number; page_size: string; orientation: string; margin: number; scale_to_fit: boolean },
  ): Promise<ApiDocumentSummary> {
    const form = new FormData();
    for (const file of files) form.append('images', file, file.name);
    form.append('approved', 'true');
    form.append('dpi', String(options.dpi));
    form.append('page_size', options.page_size);
    form.append('orientation', options.orientation);
    form.append('margin', String(options.margin));
    form.append('scale_to_fit', String(options.scale_to_fit));
    return firstValueFrom(this.http.post<ApiDocumentSummary>(
      this.url(baseUrl, '/api/v1/documents/from-images'), form, { headers: this.headers(token) },
    ));
  }

  async mergeDocuments(baseUrl: string, token: string, documents: ApiDocumentSummary[]): Promise<ApiDocumentSummary> {
    return firstValueFrom(
      this.http.post<ApiDocumentSummary>(this.url(baseUrl, '/api/v1/documents/merge'), {
        document_ids: documents.map((document) => document.document_id),
        expected_revisions: documents.map((document) => ({ document_id: document.document_id, revision: document.revision })),
        approved: true,
      }, { headers: this.headers(token) }),
    );
  }

  async extractPages(
    baseUrl: string,
    token: string,
    documentId: string,
    expectedRevision: number,
    pageNumbers: number[],
  ): Promise<ApiDocumentSummary> {
    return firstValueFrom(
      this.http.post<ApiDocumentSummary>(this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/extract`), {
        expected_revision: expectedRevision,
        page_numbers: pageNumbers,
        approved: true,
      }, { headers: this.headers(token) }),
    );
  }

  async splitDocument(baseUrl: string, token: string, documentId: string, expectedRevision: number, ranges: Array<{ first_page: number; last_page: number }>): Promise<ApiDocumentSummary[]> {
    const result = await firstValueFrom(this.http.post<{ documents: ApiDocumentSummary[] }>(
      this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/split`),
      { expected_revision: expectedRevision, ranges, approved: true }, { headers: this.headers(token) },
    ));
    return result.documents;
  }

  async searchText(baseUrl: string, token: string, documentId: string, query: string): Promise<ApiSearchResult> {
    const params = new HttpParams().set('query', query);
    return firstValueFrom(this.http.get<ApiSearchResult>(
      this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/search`),
      { headers: this.headers(token), params },
    ));
  }

  async exportText(baseUrl: string, token: string, documentId: string, pageNumbers: number[]): Promise<Blob> {
    return firstValueFrom(this.http.post(this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/export-text`),
      { page_numbers: pageNumbers, approved: true }, { headers: this.headers(token), responseType: 'blob' }));
  }

  async exportImages(
    baseUrl: string,
    token: string,
    documentId: string,
    pageNumbers: number[],
    imageFormat: 'png' | 'jpeg' | 'webp' | 'bmp' | 'tiff',
    dpi: number,
    quality: number,
  ): Promise<Blob> {
    return firstValueFrom(this.http.post(this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/export-images`),
      { page_numbers: pageNumbers, image_format: imageFormat, dpi, quality, approved: true },
      { headers: this.headers(token), responseType: 'blob' }));
  }

  async uploadPdf(baseUrl: string, token: string, file: File): Promise<ApiDocumentSummary> {
    return firstValueFrom(
      this.http.post<ApiDocumentSummary>(this.url(baseUrl, '/api/v1/documents'), file, {
        headers: this.headers(token).set('Content-Type', 'application/pdf'),
      }),
    );
  }

  async uploadImageToPage(
    baseUrl: string,
    token: string,
    documentId: string,
    pageNumber: number,
    expectedRevision: number,
    file: File,
    x: number,
    y: number,
    width: number,
    height?: number,
  ): Promise<ApiCommandResult> {
    let params = new HttpParams()
      .set('expected_revision', expectedRevision)
      .set('x', x)
      .set('y', y)
      .set('width', width)
      .set('approved', true);
    if (height !== undefined) params = params.set('height', height);
    return firstValueFrom(this.http.post<ApiCommandResult>(
      this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/pages/${pageNumber}/images`),
      file,
      { headers: this.headers(token).set('Content-Type', file.type), params },
    ));
  }

  async getRevision(baseUrl: string, token: string, documentId: string): Promise<ApiRevisionSummary> {
    return firstValueFrom(
      this.http.get<ApiRevisionSummary>(
        this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/revision`),
        { headers: this.headers(token) },
      ),
    );
  }

  async getMetadata(baseUrl: string, token: string, documentId: string): Promise<ApiDocumentMetadata> {
    return firstValueFrom(this.http.get<ApiDocumentMetadata>(
      this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/metadata`),
      { headers: this.headers(token) },
    ));
  }

  async getPageObjects(baseUrl: string, token: string, documentId: string, pageNumber: number): Promise<ApiPageObject[]> {
    const result = await firstValueFrom(this.http.get<{ objects: ApiPageObject[] }>(
      this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/pages/${pageNumber}/objects`),
      { headers: this.headers(token) },
    ));
    return result.objects;
  }

  async executeCommand(
    baseUrl: string,
    token: string,
    documentId: string,
    expectedRevision: number,
    name: string,
    arguments_: Record<string, unknown>,
  ): Promise<ApiCommandResult> {
    return firstValueFrom(
      this.http.post<ApiCommandResult>(
        this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/commands/${encodeURIComponent(name)}`),
        { expected_revision: expectedRevision, arguments: arguments_, approved: true },
        { headers: this.headers(token) },
      ),
    );
  }

  async applyHistory(
    baseUrl: string,
    token: string,
    documentId: string,
    expectedRevision: number,
    action: 'undo' | 'redo',
  ): Promise<ApiDocumentSummary> {
    return firstValueFrom(
      this.http.post<ApiDocumentSummary>(
        this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/${action}`),
        { expected_revision: expectedRevision, arguments: {}, approved: true },
        { headers: this.headers(token) },
      ),
    );
  }

  async closeDocument(
    baseUrl: string,
    token: string,
    document: ApiDocumentSummary,
  ): Promise<void> {
    await firstValueFrom(
      this.http.request<void>(
        'DELETE',
        this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(document.document_id)}`),
        {
          headers: this.headers(token),
          body: { expected_revision: document.revision, arguments: {}, approved: true },
        },
      ),
    );
  }

  async downloadPdf(baseUrl: string, token: string, documentId: string): Promise<Blob> {
    return firstValueFrom(
      this.http.get(this.url(baseUrl, `/api/v1/documents/${encodeURIComponent(documentId)}/download`), {
        headers: this.headers(token),
        responseType: 'blob',
      }),
    );
  }

  private headers(token: string): HttpHeaders {
    const value = token.trim();
    return value ? new HttpHeaders({ Authorization: `Bearer ${value}` }) : new HttpHeaders();
  }

  private url(baseUrl: string, path: string): string {
    let parsed: URL;
    try {
      parsed = new URL(baseUrl);
    } catch {
      throw new Error('Enter a valid API URL.');
    }
    const host = parsed.hostname.toLowerCase();
    const isHostedApi = parsed.origin === HOSTED_API_BASE_URL;
    const isLoopbackApi = ['localhost', '127.0.0.1', '[::1]', '::1'].includes(host);
    if (
      (!isLoopbackApi && !isHostedApi) ||
      !['http:', 'https:'].includes(parsed.protocol) ||
      !['', '/'].includes(parsed.pathname) ||
      parsed.search ||
      parsed.hash ||
      parsed.username ||
      parsed.password
    ) {
      throw new Error('The browser edition only connects to the local API or the configured TechnoPDF hosted API.');
    }
    return `${parsed.origin}${path}`;
  }
}

export function apiErrorMessage(error: unknown): string {
  const body = (error as { error?: ApiErrorBody })?.error?.error;
  if (body?.code) {
    return body.message ? `${body.message} (${body.code}).` : `API request failed (${body.code}).`;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return 'The TechnoPDF API request failed. Check the API connection and access token.';
}
