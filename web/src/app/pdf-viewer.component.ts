import {
  AfterViewInit,
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  EventEmitter,
  Input,
  OnChanges,
  OnDestroy,
  Output,
  QueryList,
  SimpleChanges,
  ViewChild,
  ViewChildren,
  signal,
} from '@angular/core';
import type { PDFDocumentLoadingTask, PDFDocumentProxy, PDFPageProxy, RenderTask } from 'pdfjs-dist';

export type PdfLayout = 'single' | 'continuous' | 'two-up' | 'two-up-continuous';
interface PageSize { width: number; height: number; }
interface ViewerLink { url: string; left: number; top: number; width: number; height: number; }
interface ViewerNote { id: string; contents: string; left: number; top: number; }

const MAX_WEB_VIEWER_PAGES = 1000;
const MAX_CANVAS_PIXELS = 32_000_000;
const MAX_CANVAS_SIDE = 16_384;
const MAX_RETAINED_CANVASES = 8;
const MAX_PARALLEL_RENDERS = 2;

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-pdf-viewer',
  styleUrl: './pdf-viewer.component.scss',
  templateUrl: './pdf-viewer.component.html',
})
export class PdfViewerComponent implements AfterViewInit, OnChanges, OnDestroy {
  @Input() source: Blob | null = null;
  @Input() layout: PdfLayout = 'single';
  @Input() currentPage = 1;
  @Input() zoomScale = 1;
  @Input() fitWidth = true;
  @Output() currentPageChange = new EventEmitter<number>();
  @Output() pageCountChange = new EventEmitter<number>();
  @Output() viewerError = new EventEmitter<string>();
  @ViewChild('pagesHost') private pagesHost?: ElementRef<HTMLDivElement>;
  @ViewChildren('pageSlot') private pageSlotsQuery?: QueryList<ElementRef<HTMLDivElement>>;

  protected readonly pageNumbers = signal<number[]>([]);
  protected readonly pageLinks = signal<Record<number, ViewerLink[]>>({});
  protected readonly pageNotes = signal<Record<number, ViewerNote[]>>({});
  protected readonly openNoteId = signal<string | null>(null);
  protected readonly loading = signal(false);
  protected readonly error = signal('');
  private readonly metadataRevision = signal(0);
  private readonly sizes = new Map<number, PageSize>();
  private readonly visible = new Set<number>();
  private readonly queued = new Set<number>();
  private readonly queue: number[] = [];
  private readonly rendering = new Set<number>();
  private readonly renderTasks = new Map<number, RenderTask>();
  private readonly retained = new Map<number, number>();
  private document: PDFDocumentProxy | null = null;
  private loadingTask: PDFDocumentLoadingTask | null = null;
  private observer: IntersectionObserver | null = null;
  private resizeObserver: ResizeObserver | null = null;
  private querySubscription?: { unsubscribe(): void };
  private loadRevision = 0;
  private renderRevision = 0;
  private queueActive = 0;
  private clock = 0;
  private viewReady = false;
  private lastCurrentPage = 1;
  private scrollFrame = 0;
  private readonly hostScrollHandler = (): void => {
    if (this.scrollFrame) return;
    this.scrollFrame = requestAnimationFrame(() => {
      this.scrollFrame = 0;
      this.updateCurrentPageFromViewport();
    });
  };

  ngAfterViewInit(): void {
    this.viewReady = true;
    this.querySubscription = this.pageSlotsQuery?.changes.subscribe(() => this.observeSlots());
    const host = this.pagesHost?.nativeElement;
    if (host && typeof ResizeObserver !== 'undefined') {
      this.resizeObserver = new ResizeObserver(() => this.invalidateRender());
      this.resizeObserver.observe(host);
    }
    host?.addEventListener('scroll', this.hostScrollHandler, { passive: true });
    this.rebuildSlots();
    this.observeSlots();
    if (this.source) void this.loadSource(this.source);
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['source'] && this.viewReady) {
      if (this.source) void this.loadSource(this.source);
      else void this.clearDocument();
      return;
    }
    const pagedLayout = this.layout === 'single' || this.layout === 'two-up';
    if (changes['layout'] || changes['currentPage'] && pagedLayout) {
      this.rebuildSlots();
      if (changes['currentPage'] && this.currentPage !== this.lastCurrentPage) {
        this.lastCurrentPage = this.currentPage;
        requestAnimationFrame(() => this.scrollToCurrentPage());
      }
      this.observeSlots();
    } else if (changes['currentPage'] && this.currentPage !== this.lastCurrentPage) {
      this.lastCurrentPage = this.currentPage;
      requestAnimationFrame(() => this.scrollToCurrentPage());
    }
    if (changes['zoomScale'] || changes['fitWidth']) this.invalidateRender();
  }

  ngOnDestroy(): void {
    this.loadRevision += 1;
    this.querySubscription?.unsubscribe();
    this.observer?.disconnect();
    this.resizeObserver?.disconnect();
    this.pagesHost?.nativeElement.removeEventListener('scroll', this.hostScrollHandler);
    if (this.scrollFrame) cancelAnimationFrame(this.scrollFrame);
    for (const task of this.renderTasks.values()) task.cancel();
    void this.loadingTask?.destroy();
    this.loadingTask = null;
    this.document = null;
  }

  protected aspectRatio(pageNumber: number): string {
    this.metadataRevision();
    const size = this.sizes.get(pageNumber) ?? { width: 612, height: 792 };
    return `${size.width} / ${size.height}`;
  }

  private async loadSource(source: Blob): Promise<void> {
    const revision = ++this.loadRevision;
    this.loading.set(true);
    this.error.set('');
    this.viewerError.emit('');
    this.sizes.clear();
    this.pageLinks.set({});
    this.pageNotes.set({});
    this.openNoteId.set(null);
    this.pageNumbers.set([]);
    this.pageCountChange.emit(0);
    await this.cancelRenders();
    const previous = this.loadingTask;
    this.loadingTask = null;
    this.document = null;
    await previous?.destroy();
    try {
      const data = await source.arrayBuffer();
      if (revision !== this.loadRevision) return;
      const pdfjs = await import('pdfjs-dist');
      pdfjs.GlobalWorkerOptions.workerSrc = 'assets/pdfjs/build/pdf.worker.min.mjs';
      const task = pdfjs.getDocument({
        data,
        cMapUrl: 'assets/pdfjs/cmaps/',
        cMapPacked: true,
        iccUrl: 'assets/pdfjs/iccs/',
        standardFontDataUrl: 'assets/pdfjs/standard_fonts/',
        wasmUrl: 'assets/pdfjs/wasm/',
        maxImageSize: MAX_CANVAS_PIXELS,
        enableXfa: false,
        stopAtErrors: true,
      });
      this.loadingTask = task;
      const pdf = await task.promise;
      if (revision !== this.loadRevision) {
        await task.destroy();
        return;
      }
      if (pdf.numPages > MAX_WEB_VIEWER_PAGES) {
        await task.destroy();
        this.loadingTask = null;
        throw new Error(`This browser viewer is limited to ${MAX_WEB_VIEWER_PAGES} pages. You can still download the PDF.`);
      }
      this.document = pdf;
      await this.loadPageSizes(pdf, revision);
      if (revision !== this.loadRevision) return;
      this.pageCountChange.emit(pdf.numPages);
      this.currentPage = Math.min(Math.max(1, this.currentPage), pdf.numPages);
      this.rebuildSlots();
      this.observeSlots();
      requestAnimationFrame(() => this.scrollToCurrentPage());
    } catch (error) {
      if (revision !== this.loadRevision) return;
      const message = error instanceof Error ? error.message : 'The browser could not render this PDF.';
      this.error.set(message);
      this.viewerError.emit(message);
    } finally {
      if (revision === this.loadRevision) this.loading.set(false);
    }
  }

  private async loadPageSizes(pdf: PDFDocumentProxy, revision: number): Promise<void> {
    for (let start = 1; start <= pdf.numPages; start += 12) {
      const end = Math.min(pdf.numPages, start + 11);
      const pages = await Promise.all(Array.from({ length: end - start + 1 }, (_, i) => pdf.getPage(start + i)));
      if (revision !== this.loadRevision) return;
      pages.forEach((page, index) => {
        const viewport = page.getViewport({ scale: 1 });
        this.sizes.set(start + index, { width: viewport.width, height: viewport.height });
      });
      this.metadataRevision.update((value) => value + 1);
    }
  }

  private async clearDocument(): Promise<void> {
    this.loadRevision += 1;
    await this.cancelRenders();
    const previous = this.loadingTask;
    this.loadingTask = null;
    this.document = null;
    await previous?.destroy();
    this.sizes.clear();
    this.pageLinks.set({});
    this.pageNotes.set({});
    this.openNoteId.set(null);
    this.metadataRevision.update((value) => value + 1);
    this.pageNumbers.set([]);
    this.pageCountChange.emit(0);
    this.loading.set(false);
    this.error.set('');
  }

  private rebuildSlots(): void {
    const count = this.document?.numPages ?? 0;
    if (!count) {
      this.pageNumbers.set([]);
      return;
    }
    if (this.layout === 'single') {
      this.pageNumbers.set([this.currentPage]);
    } else if (this.layout === 'two-up') {
      const first = Math.floor((this.currentPage - 1) / 2) * 2 + 1;
      this.pageNumbers.set(first < count ? [first, first + 1].filter((n) => n <= count) : [count]);
    } else {
      this.pageNumbers.set(Array.from({ length: count }, (_, index) => index + 1));
    }
  }

  private observeSlots(): void {
    this.observer?.disconnect();
    this.visible.clear();
    const host = this.pagesHost?.nativeElement;
    if (!host) return;
    if (typeof IntersectionObserver === 'undefined') {
      for (const pageNumber of this.pageNumbers()) this.enqueue(pageNumber);
      return;
    }
    this.observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        const pageNumber = Number((entry.target as HTMLElement).dataset['pageNumber']);
        if (!Number.isInteger(pageNumber)) continue;
        if (entry.isIntersecting) {
          this.visible.add(pageNumber);
          this.enqueue(pageNumber);
        } else {
          this.visible.delete(pageNumber);
        }
      }
      this.evictCanvases();
    }, { root: host, rootMargin: '750px 0px', threshold: [0, 0.2] });
    this.pageSlotsQuery?.forEach((slot) => this.observer?.observe(slot.nativeElement));
    if (this.layout === 'single') this.enqueue(this.currentPage);
  }

  private enqueue(pageNumber: number): void {
    if (!this.document || this.retained.has(pageNumber) || this.queued.has(pageNumber) || this.rendering.has(pageNumber)) return;
    this.queued.add(pageNumber);
    this.queue.push(pageNumber);
    this.pumpQueue();
  }

  private pumpQueue(): void {
    while (this.queueActive < MAX_PARALLEL_RENDERS && this.queue.length) {
      const pageNumber = this.queue.shift()!;
      this.queued.delete(pageNumber);
      if (!this.visible.has(pageNumber) && this.layout !== 'single') continue;
      this.queueActive += 1;
      void this.renderPage(pageNumber).finally(() => {
        this.queueActive -= 1;
        this.pumpQueue();
      });
    }
  }

  private async renderPage(pageNumber: number): Promise<void> {
    const pdf = this.document;
    const canvas = this.findCanvas(pageNumber);
    const revision = this.renderRevision;
    if (!pdf || !canvas || !this.visible.has(pageNumber) && this.layout !== 'single') return;
    this.rendering.add(pageNumber);
    let page: PDFPageProxy;
    try {
      page = await pdf.getPage(pageNumber);
      if (revision !== this.renderRevision || pdf !== this.document) return;
      const host = this.pagesHost?.nativeElement;
      if (!host) return;
      const size = this.sizes.get(pageNumber) ?? { width: 612, height: 792 };
      const columns = this.layout === 'two-up' || this.layout === 'two-up-continuous' ? 2 : 1;
      const available = Math.max(96, (host.clientWidth - 56 - (columns - 1) * 18) / columns);
      const scale = this.fitWidth ? available / size.width : Math.min(4, Math.max(0.25, this.zoomScale));
      const viewport = page.getViewport({ scale });
      const deviceScale = window.devicePixelRatio || 1;
      const boundedScale = Math.min(deviceScale, MAX_CANVAS_SIDE / Math.max(viewport.width, viewport.height), Math.sqrt(MAX_CANVAS_PIXELS / (viewport.width * viewport.height)));
      const outputScale = Math.max(0.1, boundedScale);
      canvas.width = Math.max(1, Math.floor(viewport.width * outputScale));
      canvas.height = Math.max(1, Math.floor(viewport.height * outputScale));
      canvas.style.width = `${viewport.width}px`;
      canvas.style.height = `${viewport.height}px`;
      if (!canvas.getContext('2d', { alpha: false })) throw new Error('Canvas rendering is unavailable in this browser.');
      const task = page.render({ canvas, viewport, transform: [outputScale, 0, 0, outputScale, 0, 0], background: '#ffffff' });
      this.renderTasks.set(pageNumber, task);
      await task.promise;
      if (revision !== this.renderRevision || pdf !== this.document) return;
      await this.loadPageAnnotations(page, viewport, canvas, pageNumber, revision, pdf);
      if (revision !== this.renderRevision || pdf !== this.document) return;
      this.retained.set(pageNumber, ++this.clock);
      this.evictCanvases();
    } catch (error) {
      if (revision !== this.renderRevision || (error instanceof Error && error.name === 'RenderingCancelledException')) return;
      const message = error instanceof Error ? error.message : 'The page could not be rendered.';
      this.error.set(message);
      this.viewerError.emit(message);
    } finally {
      this.rendering.delete(pageNumber);
      if (this.renderTasks.has(pageNumber)) this.renderTasks.delete(pageNumber);
    }
  }

  private invalidateRender(): void {
    if (!this.viewReady || !this.document) return;
    void this.cancelRenders().then(() => {
      this.retained.clear();
      this.queue.length = 0;
      this.queued.clear();
      this.renderRevision += 1;
      for (const pageNumber of this.visible) this.enqueue(pageNumber);
      if (this.layout === 'single') this.enqueue(this.currentPage);
    });
  }

  private async cancelRenders(): Promise<void> {
    const tasks = [...this.renderTasks.values()];
    for (const task of tasks) task.cancel();
    await Promise.allSettled(tasks.map((task) => task.promise));
    this.renderTasks.clear();
  }

  private evictCanvases(): void {
    if (this.retained.size <= MAX_RETAINED_CANVASES) return;
    const candidates = [...this.retained.entries()]
      .filter(([pageNumber]) => !this.visible.has(pageNumber) && pageNumber !== this.currentPage)
      .sort((a, b) => a[1] - b[1]);
    while (this.retained.size > MAX_RETAINED_CANVASES && candidates.length) {
      const [pageNumber] = candidates.shift()!;
      const canvas = this.findCanvas(pageNumber);
      if (canvas) { canvas.width = 0; canvas.height = 0; }
      this.retained.delete(pageNumber);
    }
  }

  private findCanvas(pageNumber: number): HTMLCanvasElement | null {
    const slot = this.pageSlotsQuery?.find((item) => Number(item.nativeElement.dataset['pageNumber']) === pageNumber);
    return slot?.nativeElement.querySelector('canvas') ?? null;
  }

  protected linksForPage(pageNumber: number): ViewerLink[] {
    return this.pageLinks()[pageNumber] ?? [];
  }

  protected notesForPage(pageNumber: number): ViewerNote[] {
    return this.pageNotes()[pageNumber] ?? [];
  }

  protected toggleNote(noteId: string): void {
    this.openNoteId.update((current) => current === noteId ? null : noteId);
  }

  private async loadPageAnnotations(
    page: PDFPageProxy,
    viewport: ReturnType<PDFPageProxy['getViewport']>,
    canvas: HTMLCanvasElement,
    pageNumber: number,
    revision: number,
    pdf: PDFDocumentProxy,
  ): Promise<void> {
    const slot = canvas.closest<HTMLElement>('.page-slot');
    if (!slot) return;
    const offsetX = Math.max(0, (slot.clientWidth - viewport.width) / 2);
    try {
      const annotations = await page.getAnnotations({ intent: 'display' });
      if (revision !== this.renderRevision || pdf !== this.document) return;
      const links: ViewerLink[] = [];
      const notes: ViewerNote[] = [];
      for (const annotation of annotations.slice(0, 1000)) {
        if (!Array.isArray(annotation.rect) || annotation.rect.length !== 4) continue;
        const [x1, y1, x2, y2] = annotation.rect as [number, number, number, number];
        const first = viewport.convertToViewportPoint(x1, y1);
        const second = viewport.convertToViewportPoint(x2, y2);
        const left = Math.min(first[0], second[0]) + offsetX;
        const top = Math.min(first[1], second[1]);
        const width = Math.abs(second[0] - first[0]);
        const height = Math.abs(second[1] - first[1]);
        if (![left, top, width, height].every(Number.isFinite) || width <= 0 || height <= 0) continue;
        if (annotation.subtype === 'Link' && typeof annotation.url === 'string') {
          const url = this.safeLinkUrl(annotation.url);
          if (url) links.push({ url, left, top, width, height });
        } else if (annotation.subtype === 'Text' && typeof annotation.contents === 'string' && annotation.contents.trim()) {
          const id = typeof annotation.id === 'string' ? annotation.id : `${pageNumber}-${left}-${top}`;
          notes.push({ id: `${pageNumber}-${id}`, contents: annotation.contents.slice(0, 8_000), left, top });
        }
      }
      this.pageLinks.update((current) => ({ ...current, [pageNumber]: links }));
      this.pageNotes.update((current) => ({ ...current, [pageNumber]: notes }));
    } catch {
      this.pageLinks.update((current) => ({ ...current, [pageNumber]: [] }));
      this.pageNotes.update((current) => ({ ...current, [pageNumber]: [] }));
    }
  }

  private safeLinkUrl(value: string): string | null {
    try {
      const parsed = new URL(value);
      if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
        return parsed.hostname && !parsed.username && !parsed.password ? parsed.href : null;
      }
      if (parsed.protocol === 'mailto:' && parsed.pathname.includes('@') && !parsed.host) return parsed.href;
    } catch {
      return null;
    }
    return null;
  }

  private scrollToCurrentPage(): void {
    const host = this.pagesHost?.nativeElement;
    const slot = this.pageSlotsQuery?.find((item) => Number(item.nativeElement.dataset['pageNumber']) === this.currentPage);
    if (!host || !slot) return;
    slot.nativeElement.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }

  private updateCurrentPageFromViewport(): void {
    if (this.layout === 'single' || this.layout === 'two-up') return;
    const hostRect = this.pagesHost?.nativeElement.getBoundingClientRect();
    if (!hostRect) return;
    let bestPage = this.currentPage;
    let bestOverlap = 0;
    this.pageSlotsQuery?.forEach((slot) => {
      const rect = slot.nativeElement.getBoundingClientRect();
      const overlap = Math.max(0, Math.min(rect.bottom, hostRect.bottom) - Math.max(rect.top, hostRect.top));
      if (overlap > bestOverlap) {
        bestOverlap = overlap;
        bestPage = Number(slot.nativeElement.dataset['pageNumber']);
      }
    });
    if (bestPage !== this.currentPage) this.currentPageChange.emit(bestPage);
  }
}
